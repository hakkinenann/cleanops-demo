import pytest

from fastapi.testclient import TestClient

from app.main import (
    app,
    sessions
)


client = TestClient(app)

TEST_DATE = "2026-12-01"


@pytest.fixture(autouse=True)
def reset_test_state():

    sessions.clear()
    client.cookies.clear()

    yield

    sessions.clear()
    client.cookies.clear()


def get_schedule(selected_date=TEST_DATE):

    response = client.get(
        "/api/schedule",
        params={"selected_date": selected_date}
    )

    assert response.status_code == 200

    return response.json()


def generate_proposal(
    absent_employee_ids,
    selected_date=TEST_DATE
):

    response = client.post(
        "/api/proposals",
        json={
            "date": selected_date,
            "absent_employee_ids": absent_employee_ids
        }
    )

    assert response.status_code == 200

    return response.json()


def test_get_dates():

    response = client.get("/api/dates")

    assert response.status_code == 200

    dates = response.json()["dates"]

    assert len(dates) == 5
    assert dates[0] == "2026-11-30"
    assert dates[-1] == "2026-12-04"


def test_get_initial_schedule():

    schedule = get_schedule()

    assert schedule["revision"] == 0
    assert schedule["total_visits"] == 12
    assert schedule["uncovered_visits"] == 0
    assert schedule["absent_employee_ids"] == []
    assert len(schedule["employees"]) == 10


def test_invalid_date():

    response = client.get(
        "/api/schedule",
        params={"selected_date": "2027-01-01"}
    )

    assert response.status_code == 404


def test_employee_day_off():

    schedule = get_schedule()

    elias = next(
        employee
        for employee in schedule["employees"]
        if employee["id"] == 6
    )

    assert elias["status"] == "day_off"
    assert elias["shift_start"] is None
    assert elias["shift_end"] is None


def test_generate_proposal():

    result = generate_proposal([7])

    proposal = result["proposal"]

    assert result["proposal_id"]
    assert proposal["total_visits"] == 12
    assert proposal["covered_visits"] == 12
    assert proposal["uncovered_visits"] == 0
    assert proposal["changed_visits"] == 3
    assert proposal["absent_employee_ids"] == [7]
    assert 7 not in proposal["assignments"].values()


def test_proposal_does_not_modify_schedule():

    original_schedule = get_schedule()

    generate_proposal([7])

    current_schedule = get_schedule()

    assert current_schedule == original_schedule


def test_accept_proposal():

    result = generate_proposal([7])

    proposal_id = result["proposal_id"]

    response = client.post(
        f"/api/proposals/{proposal_id}/accept"
    )

    assert response.status_code == 200
    assert response.json()["revision"] == 1

    schedule = get_schedule()

    assert schedule["revision"] == 1
    assert schedule["absent_employee_ids"] == [7]

    maria = next(
        employee
        for employee in schedule["employees"]
        if employee["id"] == 7
    )

    assert maria["status"] == "absent"

    assert all(
        item["visit"]["assigned_employee_id"] != 7
        for item in schedule["visits"]
    )

    actual_assignments = {
        str(item["visit"]["id"]):
            item["visit"]["assigned_employee_id"]
        for item in schedule["visits"]
    }

    assert actual_assignments == (
        result["proposal"]["assignments"]
    )


def test_reset_schedule():

    original_schedule = get_schedule()

    result = generate_proposal([7])

    proposal_id = result["proposal_id"]

    client.post(
        f"/api/proposals/{proposal_id}/accept"
    )

    response = client.post(
        "/api/reset",
        json={"date": TEST_DATE}
    )

    assert response.status_code == 200

    restored_schedule = get_schedule()

    assert restored_schedule["revision"] == 2

    assert restored_schedule["visits"] == (
        original_schedule["visits"]
    )

    assert restored_schedule["employees"] == (
        original_schedule["employees"]
    )

    assert restored_schedule["absent_employee_ids"] == []


def test_unknown_employee():

    response = client.post(
        "/api/proposals",
        json={
            "date": TEST_DATE,
            "absent_employee_ids": [999]
        }
    )

    assert response.status_code == 400


def test_employee_without_shift_cannot_be_marked_absent():

    response = client.post(
        "/api/proposals",
        json={
            "date": TEST_DATE,
            "absent_employee_ids": [6]
        }
    )

    assert response.status_code == 400


def test_empty_absence_request():

    response = client.post(
        "/api/proposals",
        json={
            "date": TEST_DATE,
            "absent_employee_ids": []
        }
    )

    assert response.status_code == 400


def test_proposal_cannot_be_accepted_twice():

    result = generate_proposal([7])

    proposal_id = result["proposal_id"]

    first_response = client.post(
        f"/api/proposals/{proposal_id}/accept"
    )

    second_response = client.post(
        f"/api/proposals/{proposal_id}/accept"
    )

    assert first_response.status_code == 200
    assert second_response.status_code == 404


def test_reset_invalidates_pending_proposal():

    result = generate_proposal([7])

    proposal_id = result["proposal_id"]

    client.post(
        "/api/reset",
        json={"date": TEST_DATE}
    )

    response = client.post(
        f"/api/proposals/{proposal_id}/accept"
    )

    assert response.status_code == 404


def test_new_proposal_invalidates_previous_proposal():

    first = generate_proposal([7])

    second = generate_proposal([1])

    assert first["proposal_id"] != second["proposal_id"]

    response = client.post(
        f"/api/proposals/{first['proposal_id']}/accept"
    )

    assert response.status_code == 404


def test_absence_does_not_affect_other_days():

    monday_before = get_schedule("2026-11-30")

    result = generate_proposal([7])

    client.post(
        f"/api/proposals/{result['proposal_id']}/accept"
    )

    monday_after = get_schedule("2026-11-30")

    assert monday_before == monday_after


def test_multiple_absences():

    result = generate_proposal([1, 7])

    proposal = result["proposal"]

    assert proposal["absent_employee_ids"] == [1, 7]

    assert all(
        employee_id not in [1, 7]
        for employee_id in proposal["assignments"].values()
    )


def test_additional_absence_after_acceptance():

    first = generate_proposal([7])

    client.post(
        f"/api/proposals/{first['proposal_id']}/accept"
    )

    second = generate_proposal([1])

    proposal = second["proposal"]

    assert proposal["absent_employee_ids"] == [1, 7]

    assert all(
        employee_id not in [1, 7]
        for employee_id in proposal["assignments"].values()
    )


def test_uncovered_visit():

    result = generate_proposal(
        [1],
        selected_date="2026-12-04"
    )

    proposal = result["proposal"]

    assert proposal["total_visits"] == 15
    assert proposal["covered_visits"] == 14
    assert proposal["uncovered_visits"] == 1

    assert sum(
        employee_id is None
        for employee_id in proposal["assignments"].values()
    ) == 1

def test_session_cookie_is_created():

    response = client.get("/api/dates")

    assert response.status_code == 200
    assert client.cookies.get("cleanops_session")
    assert len(sessions) == 1

def test_session_is_preserved():

    get_schedule()

    first_session_id = client.cookies.get(
        "cleanops_session"
    )

    get_schedule()

    second_session_id = client.cookies.get(
        "cleanops_session"
    )

    assert first_session_id == second_session_id
    assert len(sessions) == 1

def test_sessions_have_separate_schedules():

    with TestClient(app) as second_client:

        result = generate_proposal([7])

        response = client.post(
            f"/api/proposals/{result['proposal_id']}/accept"
        )

        assert response.status_code == 200

        first_schedule = get_schedule()

        response = second_client.get(
            "/api/schedule",
            params={"selected_date": TEST_DATE}
        )

        assert response.status_code == 200

        second_schedule = response.json()

        assert first_schedule["absent_employee_ids"] == [7]
        assert first_schedule["revision"] == 1

        assert second_schedule["absent_employee_ids"] == []
        assert second_schedule["revision"] == 0

def test_cannot_accept_another_sessions_proposal():

    result = generate_proposal([7])

    proposal_id = result["proposal_id"]

    with TestClient(app) as second_client:

        response = second_client.post(
            f"/api/proposals/{proposal_id}/accept"
        )

        assert response.status_code == 404

    response = client.post(
        f"/api/proposals/{proposal_id}/accept"
    )

    assert response.status_code == 200

def test_reset_does_not_affect_another_session():

    result = generate_proposal([7])

    response = client.post(
        f"/api/proposals/{result['proposal_id']}/accept"
    )

    assert response.status_code == 200

    with TestClient(app) as second_client:

        response = second_client.post(
            "/api/reset",
            json={"date": TEST_DATE}
        )

        assert response.status_code == 200

    schedule = get_schedule()

    assert schedule["absent_employee_ids"] == [7]
    assert schedule["revision"] == 1

def test_rejected_proposal_cannot_be_accepted():

    original_schedule = get_schedule()

    result = generate_proposal([7])

    proposal_id = result["proposal_id"]

    response = client.delete(
        f"/api/proposals/{proposal_id}"
    )

    assert response.status_code == 200
    assert response.json()["status"] == "rejected"

    response = client.post(
        f"/api/proposals/{proposal_id}/accept"
    )

    assert response.status_code == 404

    assert get_schedule() == original_schedule


def test_expired_session_is_replaced():

    from app.main import SESSION_LIFETIME

    get_schedule()

    old_session_id = client.cookies.get(
        "cleanops_session"
    )

    sessions[old_session_id]["last_access"] -= (
        SESSION_LIFETIME + 1
    )

    get_schedule()

    new_session_id = client.cookies.get(
        "cleanops_session"
    )

    assert old_session_id != new_session_id
    assert old_session_id not in sessions
    assert new_session_id in sessions