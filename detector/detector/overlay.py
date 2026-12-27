"""Draw detection boxes and table labels on camera frames.

Live mode uses OpenCV (imported lazily so mock mode and unit tests run without
it). Mock mode renders a small SVG with the same table labels.
"""

import html

from .config import TableZone
from .inference import Detection
from .status import TableDetection

# BGR colours for OpenCV in live mode.
BOX_COLORS: dict[str, tuple[int, int, int]] = {
    "person": (80, 200, 120),
    "table": (255, 190, 60),
    "plate": (0, 200, 255),
    "food": (90, 90, 245),
}
ZONE_COLOR = (255, 200, 0)

# Hex colours for the mock SVG.
MOCK_COLORS = {
    "occupied": "#f59e0b",
    "dirty": "#f43f5e",
    "empty": "#34d399",
}


def _put_label(cv2, frame, text: str, x: int, y: int, scale: float, thickness: int,
               color=(255, 255, 255)) -> None:
    (text_w, text_h), baseline = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, scale, thickness)
    top = max(0, y - text_h - baseline - 4)
    left = max(0, min(x, frame.shape[1] - text_w - 6))
    cv2.rectangle(frame, (left, top), (left + text_w + 6, top + text_h + baseline + 4), (15, 23, 42), -1)
    cv2.putText(
        frame,
        text,
        (left + 3, top + text_h + 2),
        cv2.FONT_HERSHEY_SIMPLEX,
        scale,
        color,
        thickness,
        cv2.LINE_AA,
    )


def draw_live_frame(
    frame,
    detections: list[Detection],
    zones: list[TableZone],
):
    """Draw table ROIs, table labels and detection boxes on a frame in place."""
    import cv2
    import numpy as np

    height, width = frame.shape[:2]
    if not width or not height:
        return frame

    thickness = max(1, round(min(width, height) / 360))
    scale = max(0.4, min(width, height) / 900)
    text_thickness = max(1, thickness)

    # Table ROIs with a clear identifier label at the top-left corner.
    for zone in zones:
        points = [(int(x * width), int(y * height)) for x, y in zone.polygon]
        if len(points) < 3:
            continue
        cv2.polylines(
            frame,
            [np.array(points, dtype=np.int32)],
            True,
            ZONE_COLOR,
            thickness,
            cv2.LINE_AA,
        )
        min_x = min(point[0] for point in points)
        min_y = min(point[1] for point in points)
        _put_label(cv2, frame, zone.table_number, min_x + 4, min_y + int(28 * scale) + 8,
                   scale, text_thickness, ZONE_COLOR)

    # Detection boxes with class label and confidence score.
    for detection in detections:
        x1, y1, x2, y2 = detection.bbox
        left, top = int(x1 * width), int(y1 * height)
        right, bottom = int(x2 * width), int(y2 * height)
        color = BOX_COLORS.get(detection.label, (255, 255, 255))
        cv2.rectangle(frame, (left, top), (right, bottom), color, thickness, cv2.LINE_AA)
        _put_label(
            cv2,
            frame,
            f"{detection.label} {detection.confidence:.2f}",
            left,
            max(top, int(32 * scale) + 8),
            scale,
            text_thickness,
            color,
        )
    return frame


def _plural(count: int, singular: str, plural: str) -> str:
    return f"{count} {singular if count == 1 else plural}"


def _mock_state(table: TableDetection) -> str:
    if table.people > 0:
        return "occupied"
    if table.plates > 0 or table.food:
        return "dirty"
    return "empty"


def _mock_summary(table: TableDetection) -> str:
    parts: list[str] = []
    if table.people:
        parts.append(_plural(table.people, "person", "people"))
    if table.plates:
        parts.append(_plural(table.plates, "plate", "plates"))
    if table.food:
        parts.append("food")
    return " · ".join(parts) if parts else "empty"


def render_mock_svg(
    camera_name: str,
    zones: list[TableZone],
    tables: list[TableDetection],
    width: int = 640,
    height: int = 360,
) -> str:
    """Render a dependency-free placeholder frame for --mock mode."""
    header_height = 34
    scale = width / 640.0
    font = "Arial, Helvetica, sans-serif"
    by_number = {table.table_number: table for table in tables}

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">',
        f'<rect width="{width}" height="{height}" fill="#0f172a"/>',
        f'<text x="{16 * scale:.0f}" y="{23 * scale:.0f}" fill="#94a3b8" '
        f'font-family="{font}" font-size="{14 * scale:.0f}">'
        f"MOCK FEED · {html.escape(camera_name)}</text>",
    ]

    for zone in zones:
        if len(zone.polygon) < 3:
            continue
        points = [
            (x * width, header_height + y * (height - header_height))
            for x, y in zone.polygon
        ]
        point_text = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
        table = by_number.get(zone.table_number) or TableDetection(
            table_number=zone.table_number, people=0, plates=0, food=False, confidence=None
        )
        color = MOCK_COLORS[_mock_state(table)]
        min_x = min(point[0] for point in points)
        min_y = min(point[1] for point in points)

        parts.append(
            f'<polygon points="{point_text}" fill="{color}" fill-opacity="0.12" '
            f'stroke="{color}" stroke-width="{2 * scale:.1f}"/>'
        )
        parts.append(
            f'<rect x="{min_x + 6 * scale:.1f}" y="{min_y + 6 * scale:.1f}" '
            f'width="{128 * scale:.1f}" height="{44 * scale:.1f}" rx="4" '
            f'fill="#020617" fill-opacity="0.78" stroke="{color}" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{min_x + 12 * scale:.1f}" y="{min_y + 24 * scale:.1f}" '
            f'fill="{color}" font-family="{font}" font-size="{14 * scale:.0f}" '
            f'font-weight="bold">{html.escape(zone.table_number)}</text>'
        )
        parts.append(
            f'<text x="{min_x + 12 * scale:.1f}" y="{min_y + 42 * scale:.1f}" '
            f'fill="#e2e8f0" font-family="{font}" font-size="{11 * scale:.0f}">'
            f"{html.escape(_mock_summary(table))}</text>"
        )

    parts.append("</svg>")
    return "".join(parts)
