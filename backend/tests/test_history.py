from tests.conftest import API


def _complete_cleaning(client, detector_headers, staff_headers, table_number: str) -> None:
    client.post(
        f"{API}/detections/batch",
        headers=detector_headers,
        json={
            "camera_id": 1,
            "tables": [{"table_number": table_number, "people": 0, "plates": 2, "food": True}],
        },
    )
    tasks = client.get(f"{API}/tasks", headers=staff_headers).json()
    task = next(t for t in tasks if t["table_number"] == table_number)
    response = client.patch(
        f"{API}/tasks/{task['id']}", headers=staff_headers, json={"status": "completed"}
    )
    assert response.status_code == 200


def test_history_is_admin_only(client, staff_headers):
    response = client.get(f"{API}/tasks/history", headers=staff_headers)
    assert response.status_code == 403


def test_history_groups_completed_tasks_by_staff(
    client, detector_headers, staff_headers, admin_headers
):
    _complete_cleaning(client, detector_headers, staff_headers, "T-08")

    response = client.get(f"{API}/tasks/history", headers=admin_headers)
    assert response.status_code == 200
    history = response.json()

    assert history["days"] == 7
    entry = next(t for t in history["tasks"] if t["table_number"] == "T-08")
    assert entry["status"] == "completed"
    assert entry["assigned_to_name"] == "Floor Staff"
    assert entry["duration_seconds"] is not None
    assert entry["duration_seconds"] >= 0

    staff_row = next(s for s in history["staff"] if s["full_name"] == "Floor Staff")
    assert staff_row["completed"] >= 1
    assert staff_row["avg_duration_seconds"] is not None
    assert history["completed"] >= 1


def test_history_filters_by_staff(client, admin_headers, staff_headers):
    staff_id = client.get(f"{API}/auth/me", headers=staff_headers).json()["id"]
    history = client.get(
        f"{API}/tasks/history?staff_id={staff_id}", headers=admin_headers
    ).json()

    assert history["staff"]
    assert all(task["assigned_to_id"] == staff_id for task in history["tasks"])


def test_history_rejects_bad_window(client, admin_headers):
    assert client.get(f"{API}/tasks/history?days=0", headers=admin_headers).status_code == 422
    assert client.get(f"{API}/tasks/history?days=365", headers=admin_headers).status_code == 422
