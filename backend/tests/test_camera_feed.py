from app.services import frames
from tests.conftest import API

FAKE_FRAME = b"\xff\xd8\xff\xe0fake-jpeg\xff\xd9"


def _upload(client, headers, body=FAKE_FRAME, content_type="image/jpeg", camera_id=1):
    return client.post(
        f"{API}/cameras/{camera_id}/frame",
        content=body,
        headers={**headers, "Content-Type": content_type},
    )


def _status(client, headers, available, message=None, camera_id=1):
    return client.post(
        f"{API}/cameras/{camera_id}/feed-status",
        headers=headers,
        json={"available": available, "message": message},
    )


def test_frame_upload_requires_detector_key(client):
    frames.reset_feeds()
    response = _upload(client, {"X-API-Key": "wrong"})
    assert response.status_code == 401


def test_frame_fetch_requires_login(client):
    response = client.get(f"{API}/cameras/1/frame")
    assert response.status_code == 401


def test_frame_upload_and_fetch(client, detector_headers, admin_headers):
    frames.reset_feeds()
    upload = _upload(client, detector_headers)
    assert upload.status_code == 204

    response = client.get(f"{API}/cameras/1/frame", headers=admin_headers)
    assert response.status_code == 200
    assert response.content == FAKE_FRAME
    assert response.headers["content-type"] == "image/jpeg"


def test_frame_upload_rejects_bad_content_type(client, detector_headers):
    frames.reset_feeds()
    response = _upload(client, detector_headers, content_type="text/plain")
    assert response.status_code == 415


def test_frame_upload_rejects_empty_body(client, detector_headers):
    frames.reset_feeds()
    response = _upload(client, detector_headers, body=b"")
    assert response.status_code == 400


def test_frame_upload_unknown_camera_returns_404(client, detector_headers):
    response = _upload(client, detector_headers, camera_id=9999)
    assert response.status_code == 404


def test_missing_frame_returns_clear_404(client, admin_headers):
    frames.reset_feeds()
    response = client.get(f"{API}/cameras/1/frame", headers=admin_headers)
    assert response.status_code == 404
    assert "detector" in response.json()["detail"].lower()


def test_frame_status_requires_detector_key(client):
    response = client.post(
        f"{API}/cameras/1/feed-status",
        headers={"X-API-Key": "wrong"},
        json={"available": False},
    )
    assert response.status_code == 401


def test_unavailable_camera_reports_message_and_new_frame_recovers(
    client, detector_headers, admin_headers
):
    frames.reset_feeds()
    message = "Camera Main Hall CCTV is unavailable — retrying"
    status_response = _status(client, detector_headers, False, message)
    assert status_response.status_code == 204

    unavailable = client.get(f"{API}/cameras/1/frame", headers=admin_headers)
    assert unavailable.status_code == 503
    assert unavailable.json()["detail"] == message

    _upload(client, detector_headers)
    recovered = client.get(f"{API}/cameras/1/frame", headers=admin_headers)
    assert recovered.status_code == 200
    assert recovered.content == FAKE_FRAME


def test_stale_frame_returns_503(client, detector_headers, admin_headers, monkeypatch):
    frames.reset_feeds()
    _upload(client, detector_headers)
    monkeypatch.setattr("app.api.routes.cameras.is_stale", lambda feed: True)

    response = client.get(f"{API}/cameras/1/frame", headers=admin_headers)
    assert response.status_code == 503
    assert "stale" in response.json()["detail"].lower()


def test_staleness_check_uses_threshold():
    feed = frames.CameraFeed(frame=b"x", updated_at=100.0)
    assert frames.is_stale(feed, now=100.0 + frames.FEED_STALE_SECONDS) is False
    assert frames.is_stale(feed, now=100.0 + frames.FEED_STALE_SECONDS + 1) is True
    assert frames.is_stale(frames.CameraFeed()) is True
