from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, require_admin
from app.db.session import get_db
from app.models import CleaningTask, RestaurantTable, TableStatus, TaskStatus, User, UserRole
from app.schemas.history import CleaningHistory, HistoryTask, StaffSummary
from app.schemas.task import TaskRead, TaskUpdate
from app.services.realtime import manager
from app.services.table_state import OPEN_TASK_STATES, serialize_table, serialize_task

router = APIRouter(prefix="/tasks", tags=["tasks"])


def _to_read(task: CleaningTask) -> TaskRead:
    return TaskRead.model_validate(task).model_copy(
        update={"table_number": task.table.table_number if task.table else None}
    )


def _duration_seconds(task: CleaningTask) -> int | None:
    """Time from when the task was picked up (or created) until it was closed."""
    if task.completed_at is None:
        return None
    started = task.started_at or task.created_at
    if started is None:
        return None
    return max(0, int((task.completed_at - started).total_seconds()))


@router.get("", response_model=list[TaskRead])
def list_tasks(
    only_open: bool = Query(default=True),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[TaskRead]:
    stmt = select(CleaningTask).options(joinedload(CleaningTask.table))
    if only_open:
        stmt = stmt.where(CleaningTask.status.in_(OPEN_TASK_STATES))
    if user.role == UserRole.STAFF:
        # Staff see unassigned work plus anything assigned to them.
        stmt = stmt.where(
            or_(CleaningTask.assigned_to_id.is_(None), CleaningTask.assigned_to_id == user.id)
        )
    tasks = db.scalars(stmt.order_by(CleaningTask.created_at)).all()
    return [_to_read(task) for task in tasks]


@router.get("/history", response_model=CleaningHistory)
def cleaning_history(
    days: int = Query(default=7, ge=1, le=90),
    staff_id: int | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> CleaningHistory:
    """Completed/cancelled cleaning tasks per staff member for the last `days` days."""
    since = datetime.now(timezone.utc) - timedelta(days=days)
    stmt = (
        select(CleaningTask)
        .options(joinedload(CleaningTask.table), joinedload(CleaningTask.assigned_to))
        .where(
            CleaningTask.status.in_((TaskStatus.COMPLETED, TaskStatus.CANCELLED)),
            CleaningTask.completed_at.is_not(None),
            CleaningTask.completed_at >= since,
        )
        .order_by(CleaningTask.completed_at.desc())
    )
    if staff_id is not None:
        stmt = stmt.where(CleaningTask.assigned_to_id == staff_id)
    tasks = list(db.scalars(stmt).all())

    names: dict[int | None, str] = {}
    completed_by: dict[int | None, int] = {}
    cancelled_by: dict[int | None, int] = {}
    durations_by: dict[int | None, list[int]] = {}
    completed = 0
    cancelled = 0
    durations: list[int] = []

    for task in tasks:
        owner = task.assigned_to_id
        names[owner] = task.assigned_to.full_name if task.assigned_to else "Unassigned"
        if task.status == TaskStatus.COMPLETED:
            completed += 1
            completed_by[owner] = completed_by.get(owner, 0) + 1
            duration = _duration_seconds(task)
            if duration is not None:
                durations.append(duration)
                durations_by.setdefault(owner, []).append(duration)
        else:
            cancelled += 1
            cancelled_by[owner] = cancelled_by.get(owner, 0) + 1

    staff = [
        StaffSummary(
            user_id=user_id,
            full_name=full_name,
            completed=completed_by.get(user_id, 0),
            cancelled=cancelled_by.get(user_id, 0),
            avg_duration_seconds=(
                sum(durations_by[user_id]) / len(durations_by[user_id])
                if durations_by.get(user_id)
                else None
            ),
        )
        for user_id, full_name in names.items()
    ]
    staff.sort(key=lambda item: (-item.completed, item.full_name))

    return CleaningHistory(
        days=days,
        completed=completed,
        cancelled=cancelled,
        avg_duration_seconds=(sum(durations) / len(durations)) if durations else None,
        staff=staff,
        tasks=[
            HistoryTask(
                id=task.id,
                table_number=task.table.table_number if task.table else None,
                status=task.status,
                assigned_to_id=task.assigned_to_id,
                assigned_to_name=task.assigned_to.full_name if task.assigned_to else None,
                notes=task.notes,
                created_at=task.created_at,
                completed_at=task.completed_at,
                duration_seconds=_duration_seconds(task),
            )
            for task in tasks[:limit]
        ],
    )


@router.patch("/{task_id}", response_model=TaskRead)
async def update_task(
    task_id: int,
    payload: TaskUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> TaskRead:
    task = db.get(CleaningTask, task_id)
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")

    if (
        user.role == UserRole.STAFF
        and task.assigned_to_id is not None
        and task.assigned_to_id != user.id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Task is assigned to someone else"
        )

    now = datetime.now(timezone.utc)
    task.status = payload.status
    if payload.notes is not None:
        task.notes = payload.notes

    if payload.status == TaskStatus.IN_PROGRESS:
        task.assigned_to_id = task.assigned_to_id or user.id
        task.started_at = task.started_at or now
    elif payload.status in (TaskStatus.COMPLETED, TaskStatus.CANCELLED):
        task.assigned_to_id = task.assigned_to_id or user.id
        task.completed_at = now

    table: RestaurantTable | None = None
    if payload.status == TaskStatus.COMPLETED:
        table = db.get(RestaurantTable, task.table_id)
        if table is not None:
            table.status = TableStatus.CLEAN
            table.people_count = 0
            table.plate_count = 0
            table.food_present = False
            table.occupied_since = None
            table.last_status_change = now

    db.commit()
    db.refresh(task)

    await manager.broadcast({"type": "task_update", "task": serialize_task(task)})
    if table is not None:
        await manager.broadcast({"type": "table_update", "table": serialize_table(table)})

    return _to_read(task)
