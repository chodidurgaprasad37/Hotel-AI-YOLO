import logging
import threading

from .api_client import BackendClient
from .config import CameraConfig
from .overlay import render_mock_svg
from .status import TableDetection

logger = logging.getLogger(__name__)

# 0-18 guests seated | 18-26 dirty | 26-40 clean/empty
CYCLE = 40


def generate_tables(table_numbers: list[str], tick: int) -> list[TableDetection]:
    tables: list[TableDetection] = []
    for index, number in enumerate(table_numbers):
        phase = (tick + index * 7) % CYCLE
        if phase < 18:
            people = 1 + (index % 3)
            plates = 1 + phase // 6
            food = plates > 2
        elif phase < 26:
            people = 0
            plates = 3
            food = True
        else:
            people = 0
            plates = 0
            food = False

        tables.append(
            TableDetection(
                table_number=number,
                people=people,
                plates=plates,
                food=food,
                confidence=0.9,
            )
        )
    return tables


class MockWorker:
    """Emits a rotating Occupied → Dirty → Empty scenario, no model required."""

    def __init__(
        self,
        camera: CameraConfig,
        client: BackendClient,
        interval: float = 2.0,
    ) -> None:
        self.camera = camera
        self.client = client
        self.interval = max(interval, 0.5)

    def run(self, stop_event: threading.Event) -> None:
        logger.info(
            "Mock mode for camera %s with tables: %s",
            self.camera.id,
            ", ".join(zone.table_number for zone in self.camera.tables),
        )
        self.client.send_feed_status(self.camera.id, True, None)
        tick = 0
        while not stop_event.is_set():
            tables = generate_tables(
                [zone.table_number for zone in self.camera.tables], tick
            )
            self.client.send(self.camera.id, tables)
            svg = render_mock_svg(self.camera.name, self.camera.tables, tables)
            self.client.send_frame(self.camera.id, svg.encode("utf-8"), "image/svg+xml")
            tick += 1
            stop_event.wait(self.interval)
