import logging
from datetime import datetime, timezone

import requests

from .status import TableDetection

logger = logging.getLogger(__name__)


class BackendClient:
    def __init__(self, base_url: str, api_key: str, timeout: float = 5.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.endpoint = f"{self.base_url}/api/v1/detections/batch"
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({"X-API-Key": api_key})

    def send(self, camera_id: int, tables: list[TableDetection]) -> bool:
        payload = {
            "camera_id": camera_id,
            # UTC ISO-8601; pydantic parses it on the backend.
            "captured_at": datetime.now(timezone.utc).isoformat(),
            "tables": [table.as_payload() for table in tables],
        }
        try:
            response = self.session.post(
                self.endpoint, json=payload, timeout=self.timeout
            )
            response.raise_for_status()
            return True
        except requests.RequestException as exc:
            logger.warning(
                "Detection upload failed (camera %s): %s", camera_id, exc
            )
            return False

    def send_frame(self, camera_id: int, frame: bytes, content_type: str) -> bool:
        """Upload the newest annotated frame for the live view."""
        url = f"{self.base_url}/api/v1/cameras/{camera_id}/frame"
        try:
            response = self.session.post(
                url,
                data=frame,
                headers={"Content-Type": content_type},
                timeout=self.timeout,
            )
            response.raise_for_status()
            return True
        except requests.RequestException as exc:
            logger.warning("Frame upload failed (camera %s): %s", camera_id, exc)
            return False

    def send_feed_status(
        self, camera_id: int, available: bool, message: str | None = None
    ) -> bool:
        """Tell the backend whether this camera can currently be read."""
        url = f"{self.base_url}/api/v1/cameras/{camera_id}/feed-status"
        payload = {"available": available, "message": message}
        try:
            response = self.session.post(url, json=payload, timeout=self.timeout)
            response.raise_for_status()
            return True
        except requests.RequestException as exc:
            logger.warning(
                "Feed status update failed (camera %s): %s", camera_id, exc
            )
            return False
