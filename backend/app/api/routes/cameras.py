from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_admin, require_detector
from app.db.session import get_db
from app.models import Camera, User
from app.schemas.camera import CameraCreate, CameraRead, CameraUpdate, FeedStatusUpdate
from app.services.frames import (
    ALLOWED_CONTENT_TYPES,
    MAX_FRAME_BYTES,
    get_feed,
    is_stale,
    set_feed_status,
    store_frame,
)

router = APIRouter(prefix="/cameras", tags=["cameras"])


@router.get("", response_model=list[CameraRead])
def list_cameras(
    db: Session = Depends(get_db), _: User = Depends(get_current_user)
) -> list[Camera]:
    return list(db.scalars(select(Camera).order_by(Camera.id)).all())


@router.post("", response_model=CameraRead, status_code=status.HTTP_201_CREATED)
def create_camera(
    payload: CameraCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> Camera:
    camera = Camera(**payload.model_dump())
    db.add(camera)
    db.commit()
    db.refresh(camera)
    return camera


@router.patch("/{camera_id}", response_model=CameraRead)
def update_camera(
    camera_id: int,
    payload: CameraUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> Camera:
    camera = db.get(Camera, camera_id)
    if camera is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(camera, field, value)
    db.commit()
    db.refresh(camera)
    return camera


@router.delete("/{camera_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_camera(
    camera_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> None:
    camera = db.get(Camera, camera_id)
    if camera is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found")
    db.delete(camera)
    db.commit()


@router.post("/{camera_id}/frame", status_code=status.HTTP_204_NO_CONTENT)
async def upload_frame(
    camera_id: int,
    request: Request,
    db: Session = Depends(get_db),
    _: None = Depends(require_detector),
) -> Response:
    """Store the newest annotated frame for a camera (detector service only)."""
    if db.get(Camera, camera_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found")

    content_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Frame must be image/jpeg, image/png or image/svg+xml",
        )

    body = await request.body()
    if not body:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Empty frame")
    if len(body) > MAX_FRAME_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Frame is too large",
        )

    store_frame(camera_id, body, content_type)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{camera_id}/feed-status", status_code=status.HTTP_204_NO_CONTENT)
def update_feed_status(
    camera_id: int,
    payload: FeedStatusUpdate,
    db: Session = Depends(get_db),
    _: None = Depends(require_detector),
) -> Response:
    """Report camera reachability so the UI can show a clear error message."""
    if db.get(Camera, camera_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found")
    set_feed_status(camera_id, payload.available, payload.message)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{camera_id}/frame")
def get_frame(
    camera_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> Response:
    """Return the newest annotated frame, or a clear error when none is available."""
    if db.get(Camera, camera_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found")

    feed = get_feed(camera_id)
    if feed is not None and not feed.available:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=feed.message or "Camera is unavailable",
        )
    if feed is None or feed.frame is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No live frame yet. Start the detector to see this camera.",
        )
    if is_stale(feed):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Camera feed is stale — the detector stopped sending frames.",
        )

    return Response(
        content=feed.frame,
        media_type=feed.content_type,
        headers={"Cache-Control": "no-store"},
    )
