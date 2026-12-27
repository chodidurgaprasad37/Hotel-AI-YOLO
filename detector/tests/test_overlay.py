from detector.config import TableZone
from detector.overlay import render_mock_svg
from detector.status import TableDetection

ZONES = [
    TableZone("T-01", [(0.0, 0.4), (0.5, 0.4), (0.5, 0.9), (0.0, 0.9)]),
    TableZone("T-02", [(0.5, 0.4), (1.0, 0.4), (1.0, 0.9), (0.5, 0.9)]),
]


def test_mock_svg_contains_table_labels_and_counts():
    tables = [
        TableDetection("T-01", people=2, plates=1, food=True, confidence=0.9),
        TableDetection("T-02", people=0, plates=0, food=False, confidence=0.9),
    ]

    svg = render_mock_svg("Main Hall CCTV", ZONES, tables)

    assert svg.startswith("<svg")
    assert svg.endswith("</svg>")
    assert "T-01" in svg
    assert "T-02" in svg
    assert "2 people" in svg
    assert "1 plate" in svg
    assert "food" in svg
    assert "empty" in svg


def test_mock_svg_escapes_camera_name_and_handles_missing_counts():
    svg = render_mock_svg("<Hall & Bar>", ZONES, [])

    assert "&lt;Hall &amp; Bar&gt;" in svg
    assert "T-01" in svg
    assert "empty" in svg
