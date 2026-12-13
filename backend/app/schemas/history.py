from datetime import datetime

from pydantic import BaseModel

from app.models.enums import TaskStatus


class HistoryTask(BaseModel):
    id: int
    table_number: str | None
    status: TaskStatus
    assigned_to_id: int | None
    assigned_to_name: str | None
    notes: str | None
    created_at: datetime
    completed_at: datetime | None
    duration_seconds: int | None


class StaffSummary(BaseModel):
    user_id: int | None
    full_name: str
    completed: int
    cancelled: int
    avg_duration_seconds: float | None


class CleaningHistory(BaseModel):
    days: int
    completed: int
    cancelled: int
    avg_duration_seconds: float | None
    staff: list[StaffSummary]
    tasks: list[HistoryTask]
