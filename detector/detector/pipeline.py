import logging
import threading
import time

import cv2

from .api_client import BackendClient
from .config import CameraConfig
from .inference import YoloDetector
from .overlay import draw_live_frame
from .status import aggregate

logger = logging.getLogger(__name__)


class CameraWorker:
    """Reads one camera, runs YOLO at a throttled rate, posts per-table counts."""

    def __init__(
        self,
        camera: CameraConfig,
        detector: YoloDetector,
        client: BackendClient,
        interval: float = 1.0,
    ) -> None:
        self.camera = camera
        self.detector = detector
        self.client = client
        self.interval = max(interval, 0.1)

    def _open(self) -> cv2.VideoCapture | None:
        source = self.camera.source
        capture = cv2.VideoCapture(source)
        if source is not None and not isinstance(source, int):
            # Keep only the newest frame for network streams.
            capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        if not capture.isOpened():
            capture.release()
            return None
        return capture

    def run(self, stop_event: threading.Event) -> None:
        backoff = 1.0
        while not stop_event.is_set():
            capture = self._open()
            if capture is None:
                message = f"Camera {self.camera.name} is unavailable — retrying"
                logger.warning(
                    "Camera %s (%s) unavailable — retrying in %.0fs",
                    self.camera.id,
                    self.camera.name,
                    backoff,
                )
                self.client.send_feed_status(self.camera.id, False, message)
                stop_event.wait(backoff)
                backoff = min(backoff * 2, 30.0)
                continue

            backoff = 1.0
            logger.info("Camera %s (%s) opened", self.camera.id, self.camera.name)
            self.client.send_feed_status(self.camera.id, True, None)
            try:
                self._loop(capture, stop_event)
            finally:
                capture.release()

            if not stop_event.is_set():
                # Video file reached the end or the stream dropped: reopen shortly.
                logger.info("Re-opening camera %s", self.camera.id)
                self.client.send_feed_status(
                    self.camera.id,
                    False,
                    f"Camera {self.camera.name} connection lost — reconnecting",
                )
                stop_event.wait(1.0)

    def _loop(self, capture: cv2.VideoCapture, stop_event: threading.Event) -> None:
        last_run = 0.0
        while not stop_event.is_set():
            ok, frame = capture.read()
            if not ok:
                return

            now = time.monotonic()
            if now - last_run < self.interval:
                # Avoid a hot loop when reading a video file faster than real time.
                time.sleep(0.01)
                continue
            last_run = now

            detections = self.detector.detect(frame)
            tables = aggregate(detections, self.camera.tables)
            self.client.send(self.camera.id, tables)

            annotated = draw_live_frame(frame, detections, self.camera.tables)
            ok, buffer = cv2.imencode(
                ".jpg", annotated, [int(cv2.IMWRITE_JPEG_QUALITY), 75]
            )
            if ok:
                self.client.send_frame(self.camera.id, buffer.tobytes(), "image/jpeg")
