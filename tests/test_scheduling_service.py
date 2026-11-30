import pytest

from app.demo_data import (
    employees,
    sites,
    visits,
    travel_times
)

from app.scheduling_service import (
    create_schedule_proposal,
    apply_schedule_proposal
)


def test_proposal_does_not_modify_original_data():

    original_absences = [
        employee.is_absent
        for employee in employees
    ]

    original_assignments = [
        visit.assigned_employee_id
        for visit in visits
    ]

    create_schedule_proposal(
        employees,
        sites,
        visits,
        travel_times,
        [1]
    )

    assert [
        employee.is_absent
        for employee in employees
    ] == original_absences

    assert [
        visit.assigned_employee_id
        for visit in visits
    ] == original_assignments


def test_proposal_excludes_absent_employee():

    proposal = create_schedule_proposal(
        employees,
        sites,
        visits,
        travel_times,
        [1]
    )

    assert 1 not in proposal.assignments.values()
    assert proposal.absent_employee_ids == [1]


def test_proposal_summary():

    proposal = create_schedule_proposal(
        employees,
        sites,
        visits,
        travel_times,
        [1]
    )

    assert proposal.total_visits == len(visits)

    assert (
        proposal.covered_visits
        + proposal.uncovered_visits
        == proposal.total_visits
    )

    assert proposal.changed_visits >= 2


def test_all_employees_absent():

    proposal = create_schedule_proposal(
        employees,
        sites,
        visits,
        travel_times,
        [employee.id for employee in employees]
    )

    assert proposal.covered_visits == 0
    assert proposal.uncovered_visits == len(visits)

    assert all(
        employee_id is None
        for employee_id in proposal.assignments.values()
    )


def test_unknown_absent_employee():

    with pytest.raises(ValueError):

        create_schedule_proposal(
            employees,
            sites,
            visits,
            travel_times,
            [999]
        )


def test_apply_schedule_proposal():

    proposal = create_schedule_proposal(
        employees,
        sites,
        visits,
        travel_times,
        [1]
    )

    updated_visits = apply_schedule_proposal(
        visits,
        proposal
    )

    assert {
        visit.id: visit.assigned_employee_id
        for visit in updated_visits
    } == proposal.assignments

    assert updated_visits is not visits


def test_proposal_includes_change_reasons():

    proposal = create_schedule_proposal(
        employees,
        sites,
        visits,
        travel_times,
        [1]
    )

    assert len(proposal.changes) > 0

    assert all(
        change.reasons
        for change in proposal.changes
    )