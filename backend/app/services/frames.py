"""Latest annotated frame per camera, kept in memory for the live view.

The detector uploads frames through the backend; the browser reads them from the
backend. The store is per-process, like the WebSocket hub: for multiple replicas
this would move to shared storage.
"""

import threading
import time
from dataclasses import dataclass

FEED_STALE_SECONDS = 10.0
MAX_FRAME_BYTES = 2_000_000
ALLOWED_CONTENT_TYPES = ("image/jpeg", "image/png", "image/svg+xml")


@dataclass(frozen=True)
class CameraFeed:
    frame: bytes | None = None
    content_type: str = "image/jpeg"
    updated_at: float | None = None
    available: bool = True
    message: str | None = None


_lock = threading.Lock()
_feeds: dict[int, CameraFeed] = {}


def store_frame(camera_id: int, frame: bytes, content_type: str) -> None:
    """Save the newest frame and clear any previous camera error."""
    with _lock:
        _feeds[camera_id] = CameraFeed(
            frame=frame,
            content_type=content_type,
            updated_at=time.monotonic(),
            available=True,
            message=None,
        )


def set_feed_status(camera_id: int, available: bool, message: str | None) -> None:
    """Record whether the detector can currently read this camera."""
    with _lock:
        current = _feeds.get(camera_id, CameraFeed())
        _feeds[camera_id] = CameraFeed(
            frame=current.frame,
            content_type=current.content_type,
            updated_at=current.updated_at,
            available=available,
            message=message,
        )


def get_feed(camera_id: int) -> CameraFeed | None:
    with _lock:
        return _feeds.get(camera_id)


def is_stale(feed: CameraFeed, now: float | None = None) -> bool:
    if feed.updated_at is None:
        return True
    current = time.monotonic() if now is None else now
    return current - feed.updated_at > FEED_STALE_SECONDS


def reset_feeds() -> None:
    """Drop all stored frames (used by tests)."""
    with _lock:
        _feeds.clear()
