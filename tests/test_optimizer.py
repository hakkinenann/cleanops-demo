from app.optimizer import optimize_schedule
from dataclasses import replace
from app.demo_data import employees, sites, visits
from app.optimizer import is_eligible, fits_working_hours
from datetime import date, time
from app.models import TransportMode
from app.demo_data import travel_times
from app.optimizer import (
    get_travel_minutes,
    can_combine_visits,
    count_recent_reschedules
)


def test_regular_site_accepts_unfamiliar_employee():
    assert is_eligible(employees[2], sites[0])


def test_complex_site_accepts_familiar_employee():
    assert is_eligible(employees[2], sites[1])


def test_complex_site_rejects_unqualified_employee():
    assert not is_eligible(employees[1], sites[1])


def test_complex_site_accepts_qualified_employee():
    assert is_eligible(employees[3], sites[1])


def test_absent_employee_is_rejected():
    absent_employee = replace(
        employees[0],
        is_absent=True
    )

    assert not is_eligible(absent_employee, sites[0])


def test_visit_fits_working_hours():
    assert fits_working_hours(employees[0], visits[0])


def test_visit_starts_too_early():
    assert not fits_working_hours(employees[3], visits[0])

def test_car_travel_time():
    assert get_travel_minutes(
        101, 102, TransportMode.CAR, travel_times
    ) == 15


def test_public_transport_travel_time():
    assert get_travel_minutes(
        101, 102,
        TransportMode.PUBLIC_TRANSPORT,
        travel_times
    ) == 30


def test_reverse_travel_time():
    assert get_travel_minutes(
        102, 101, TransportMode.CAR, travel_times
    ) == 15


def test_visits_with_enough_travel_time():
    assert can_combine_visits(
        employees[0], visits[0], visits[1], travel_times
    )


def test_overlapping_visits():
    assert not can_combine_visits(
        employees[0], visits[0], visits[2], travel_times
    )


def test_insufficient_travel_time():
    second_visit = replace(
        visits[1],
        start_time=time(11, 20)
    )

    assert not can_combine_visits(
        employees[1], visits[0], second_visit, travel_times
    )


def test_recent_reschedule():
    assert count_recent_reschedules(
        sites[1], date(2026, 11, 30)
    ) == 1


def test_old_reschedule():
    assert count_recent_reschedules(
        sites[1], date(2026, 12, 31)
    ) == 0

def test_all_visits_covered_when_employee_absent():
    updated_employees = [
        replace(employee, is_absent=True)
        if employee.id == 1
        else employee
        for employee in employees
    ]

    result = optimize_schedule(
        updated_employees, sites, visits, travel_times
    )

    assert len(result) == len(visits)
    assert all(
        employee_id is not None
        for employee_id in result.values()
    )


def test_absent_employee_gets_no_visits():
    updated_employees = [
        replace(employee, is_absent=True)
        if employee.id == 1
        else employee
        for employee in employees
    ]

    result = optimize_schedule(
        updated_employees, sites, visits, travel_times
    )

    assert 1 not in result.values()


def test_no_available_employees():
    updated_employees = [
        replace(employee, is_absent=True)
        for employee in employees
    ]

    result = optimize_schedule(
        updated_employees, sites, visits, travel_times
    )

    assert len(result) == len(visits)
    assert all(
        employee_id is None
        for employee_id in result.values()
    )