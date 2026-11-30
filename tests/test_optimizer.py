import pytest
from dataclasses import replace
from app.demo_data import employees, sites, visits
from app.optimizer import is_eligible, fits_working_hours
from datetime import date, time
from ortools.sat.python import cp_model
from app.models import TransportMode, CleaningVisit, Site, TravelTime
from app.demo_data import travel_times
from app.optimizer import (
    get_travel_minutes,
    can_combine_visits,
    count_recent_reschedules,
    optimize_schedule,
    build_travel_lookup,
    build_travel_objective
)

travel_lookup = build_travel_lookup(travel_times)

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
        101, 102, TransportMode.CAR, travel_lookup
    ) == 15


def test_public_transport_travel_time():
    assert get_travel_minutes(
        101, 102,
        TransportMode.PUBLIC_TRANSPORT,
        travel_lookup
    ) == 30


def test_reverse_travel_time():
    assert get_travel_minutes(
        102, 101, TransportMode.CAR, travel_lookup
    ) == 15

def test_travel_lookup_rejects_reversed_duplicate():
    travel_times = [
        TravelTime(101, 102, 15, 30),
        TravelTime(102, 101, 20, 35)
    ]

    with pytest.raises(ValueError, match="Duplicate travel time"):
        build_travel_lookup(travel_times)


def test_visits_with_enough_travel_time():
    assert can_combine_visits(
        employees[0], visits[0], visits[1], travel_lookup
    )

@pytest.mark.parametrize("duration", [-60, 0])
def test_invalid_visit_duration(duration):
    with pytest.raises(ValueError):
        CleaningVisit(
            id=1,
            site_id=101,
            date=date(2026, 11, 30),
            start_time=time(8, 0),
            duration_minutes=duration,
            assigned_employee_id=1
        )


def test_overlapping_visits():
    assert not can_combine_visits(
        employees[0], visits[0], visits[2], travel_lookup
    )


def test_insufficient_travel_time():
    second_visit = replace(
        visits[1],
        start_time=time(11, 20)
    )

    assert not can_combine_visits(
        employees[1], visits[0], second_visit, travel_lookup
    )

def test_missing_travel_time():
    with pytest.raises(ValueError, match="Missing travel time"):
        get_travel_minutes(
            101, 102, TransportMode.CAR, {}
        )

def test_unsupported_transport_mode():
    with pytest.raises(ValueError, match="Unsupported transport mode"):
        get_travel_minutes(
            101, 102, "bicycle", travel_lookup
        )

@pytest.mark.parametrize(
    "car_minutes, public_transport_minutes",
    [
        (-10, 20),
        (10, -20),
        (-10, -20)
    ]
)
def test_negative_travel_time(
    car_minutes,
    public_transport_minutes
):
    with pytest.raises(ValueError, match="Travel time must be non-negative"):
        TravelTime(
            101, 102,
            car_minutes,
            public_transport_minutes
        )

def test_zero_travel_time():
    lookup = build_travel_lookup([
        TravelTime(101, 102, 0, 0)
    ])

    assert get_travel_minutes(
        101, 102, TransportMode.CAR, lookup
    ) == 0


def test_recent_reschedule():
    assert count_recent_reschedules(
        sites[1], date(2026, 11, 30)
    ) == 1


def test_old_reschedule():
    assert count_recent_reschedules(
        sites[1], date(2026, 12, 31)
    ) == 0

def test_negative_reschedule_period():
    site = Site(
        id=101,
        name="Site A",
        regular_employee_id=1
    )

    with pytest.raises(ValueError):
        count_recent_reschedules(
            site,
            date(2026, 11, 30),
            days=-1
        )

def test_optimize_schedule_rejects_multiple_dates():
    visits = [
        CleaningVisit(
            id=1,
            site_id=101,
            date=date(2026, 11, 30),
            start_time=time(8, 0),
            duration_minutes=180,
            assigned_employee_id=1
        ),
        CleaningVisit(
            id=2,
            site_id=102,
            date=date(2026, 12, 1),
            start_time=time(12, 0),
            duration_minutes=180,
            assigned_employee_id=1
        )
    ]

    with pytest.raises(ValueError):
        optimize_schedule([], [], visits, [])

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

def test_prioritizes_frequently_rescheduled_visits():
    test_employees = [employees[0]]
    test_sites = [
        replace(
            sites[0],
            is_complex=False,
            reschedule_history=[]
            ),
        replace(
            sites[1],
            is_complex=False,
            reschedule_history=[
            date(2026, 11, 16)]
        ),
        replace(
            sites[2],
            is_complex=False,
            reschedule_history=[
            date(2026, 11, 5),
            date(2026, 11, 12),
            date(2026, 11, 20)
            ]
        )
    ]

    test_visits =[
        replace(
            visits[0],
            start_time=time(8, 0),
            duration_minutes = 180
        ),
        replace(
            visits[1],
            start_time=time(8, 0),
            duration_minutes=180
        ),
        replace(
            visits[2],
            start_time=time(8, 0),
            duration_minutes = 180
        )
    ]

    test_travel_times = []

    result = optimize_schedule(
        test_employees,
        test_sites,
        test_visits,
        test_travel_times
    )

    assert result == {
        1: None,
        2: None,
        3: 1
    }

def test_preserves_original_assignments():
    test_employees = [employees[0], employees[1]]
    test_sites = [
    replace(
        sites[0],
        is_complex=False,
        reschedule_history=[]
    ),
    replace(
        sites[1],
        is_complex=False,
        reschedule_history=[]
    )
]   
    test_visits = [
            visits[0],
            replace(
                visits[1],
                start_time=time(8, 0),
                duration_minutes = 180,
                assigned_employee_id=2
            )
            ]

    test_travel_times = []

    result = optimize_schedule(
           test_employees,
           test_sites,
           test_visits,
           test_travel_times
    )
   

    assert result == {
    1: 1,
    2: 2
    }

def test_prefers_familiar_employees():
    test_employees = [
        employees[0],
        employees[1]
    ]

    test_sites = [
        replace(
            sites[0],
            is_complex=False,
            familiar_employee_ids=[2],
            reschedule_history=[]
        )
    ]

    test_visits = [
        replace(
            visits[0],
            assigned_employee_id=None
        )
    ]

    result = optimize_schedule(
        test_employees,
        test_sites,
        test_visits,
        []
    )

    assert result == {1: 2}

def test_preserves_floater_capacity():
    test_employees = [
        employees[0],
        employees[1]
    ]

    test_sites = [
        replace(
            sites[0],
            is_complex=False,
            familiar_employee_ids=[1, 2],
            reschedule_history=[]
        )
    ]

    test_visits = [
        replace(
            visits[0],
            assigned_employee_id=None
        )
    ]

    result = optimize_schedule(
        test_employees,
        test_sites,
        test_visits,
        []
    )

    assert result == {1: 1}

def test_minimizes_travel_time():
    test_employees = [
        replace(
            employees[0],
            transport_mode=TransportMode.CAR
        ),
        replace(
            employees[1],
            is_floater=False,
            transport_mode=TransportMode.PUBLIC_TRANSPORT
        )
    ]

    test_sites = [
        replace(
            sites[0],
            is_complex=False,
            familiar_employee_ids=[1, 2],
            reschedule_history=[]
        ),
        replace(
            sites[1],
            is_complex=False,
            familiar_employee_ids=[1, 2],
            reschedule_history=[]
        )
    ]

    test_visits = [
        replace(
            visits[0],
            assigned_employee_id=1
        ),
        replace(
            visits[1],
            assigned_employee_id=None
        )
    ]

    test_travel_times = [
        TravelTime(
            from_site_id=101,
            to_site_id=102,
            car_minutes=15,
            public_transport_minutes=30
        )
    ]

    result = optimize_schedule(
        test_employees,
        test_sites,
        test_visits,
        test_travel_times
    )

    assert result == {1: 1, 2: 2}

def test_travel_objective_counts_only_consecutive_visits():
    test_employees = [employees[0]]

    test_visits = [
        replace(
            visits[0],
            start_time=time(8, 0),
            duration_minutes=60
        ),
        replace(
            visits[1],
            start_time=time(10, 0),
            duration_minutes=60
        ),
        replace(
            visits[2],
            start_time=time(12, 0),
            duration_minutes=60
        )
    ]

    test_travel_times = [
        TravelTime(101, 102, 15, 30),
        TravelTime(102, 103, 20, 35),
        TravelTime(101, 103, 40, 50)
    ]

    model = cp_model.CpModel()

    assignments = {
        (1, visit.id): model.new_bool_var(
            f"visit_{visit.id}"
        )
        for visit in test_visits
    }

    for assignment in assignments.values():
        model.add(assignment == 1)

    travel_objective = build_travel_objective(
        model,
        test_employees,
        test_visits,
        assignments,
        build_travel_lookup(test_travel_times)
    )

    solver = cp_model.CpSolver()
    status = solver.solve(model)

    assert status == cp_model.OPTIMAL
    assert solver.value(travel_objective) == 35   


def test_rejects_schedule_without_lunch_break():
    test_employees = [employees[0]]

    test_sites = [
        replace(sites[0], is_complex=False),
        replace(sites[1], is_complex=False)
    ]

    test_visits = [
        replace(
            visits[0],
            start_time=time(8, 0),
            duration_minutes=180
        ),
        replace(
            visits[1],
            start_time=time(11, 30),
            duration_minutes=180
        )
    ]

    test_travel_times = [
        TravelTime(101, 102, 15, 30)
    ]

    result = optimize_schedule(
        test_employees,
        test_sites,
        test_visits,
        test_travel_times
    )

    assert sum(
        employee_id is not None
        for employee_id in result.values()
    ) == 1

def test_accepts_exact_lunch_break():
    test_employees = [employees[0]]

    test_sites = [
        replace(sites[0], is_complex=False),
        replace(sites[1], is_complex=False)
    ]

    test_visits = [
        replace(
            visits[0],
            start_time=time(8, 0),
            duration_minutes=180
        ),
        replace(
            visits[1],
            start_time=time(11, 45),
            duration_minutes=180
        )
    ]

    test_travel_times = [
        TravelTime(101, 102, 15, 30)
    ]

    result = optimize_schedule(
        test_employees,
        test_sites,
        test_visits,
        test_travel_times
    )

    assert result == {1: 1, 2: 1}


def test_single_visit_does_not_require_lunch_break():
    test_employees = [employees[0]]
    test_sites = [sites[0]]
    test_visits = [visits[0]]

    result = optimize_schedule(
        test_employees,
        test_sites,
        test_visits,
        []
    )

    assert result == {1: 1}

def test_three_visits_require_only_one_lunch_break():
    test_employees = [employees[0]]

    test_sites = [
        replace(site, is_complex=False)
        for site in sites[:3]
    ]

    test_visits = [
        replace(
            visits[0],
            start_time=time(8, 0),
            duration_minutes=120
        ),
        replace(
            visits[1],
            start_time=time(10, 15),
            duration_minutes=120
        ),
        replace(
            visits[2],
            start_time=time(13, 0),
            duration_minutes=120
        )
    ]

    test_travel_times = [
        TravelTime(101, 102, 15, 30),
        TravelTime(102, 103, 15, 30),
        TravelTime(101, 103, 25, 45)
    ]

    result = optimize_schedule(
        test_employees,
        test_sites,
        test_visits,
        test_travel_times
    )

    assert result == {1: 1, 2: 1, 3: 1}

    
