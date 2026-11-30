from datetime import timedelta

from app.scenario_data import (
    DEMO_START_DATE,
    employees,
    sites,
    visits,
    work_shifts,
    travel_times,
    get_daily_employees,
    get_daily_visits
)

from app.optimizer import (
    is_eligible,
    fits_working_hours,
    can_combine_visits,
    build_travel_lookup,
    time_to_minutes,
    get_travel_minutes
)

from app.scheduling_service import (
    create_schedule_proposal
)


def test_employee_count():
    assert len(employees) == 10


def test_work_shift_count():
    assert len(work_shifts) == 45


def test_part_time_employees():
    part_time_employees = [
        employee
        for employee in employees
        if (
            time_to_minutes(employee.shift_end)
            - time_to_minutes(employee.shift_start)
        ) == 240
    ]

    assert len(part_time_employees) == 2


def test_days_off():
    tuesday = DEMO_START_DATE + timedelta(days=1)

    daily_employees = get_daily_employees(tuesday)

    assert 6 not in [
        employee.id
        for employee in daily_employees
    ]


def test_original_assignments_are_valid():

    sites_by_id = {
        site.id: site
        for site in sites
    }

    for visit in visits:

        daily_employees = {
            employee.id: employee
            for employee in get_daily_employees(visit.date)
        }

        employee = daily_employees[
            visit.assigned_employee_id
        ]

        site = sites_by_id[visit.site_id]

        assert is_eligible(employee, site)
        assert fits_working_hours(employee, visit)


def test_original_schedule_has_no_conflicts():

    travel_lookup = build_travel_lookup(
        travel_times
    )

    for day_index in range(5):

        selected_date = DEMO_START_DATE + timedelta(
            days=day_index
        )

        daily_visits = get_daily_visits(selected_date)

        for employee in get_daily_employees(selected_date):

            assigned_visits = sorted(
                [
                    visit
                    for visit in daily_visits
                    if visit.assigned_employee_id == employee.id
                ],
                key=lambda visit: visit.start_time
            )

            for first, second in zip(
                assigned_visits,
                assigned_visits[1:]
            ):

                assert can_combine_visits(
                    employee,
                    first,
                    second,
                    travel_lookup
                )


def test_original_schedule_has_lunch_breaks():

    travel_lookup = build_travel_lookup(
        travel_times
    )

    for day_index in range(5):

        selected_date = DEMO_START_DATE + timedelta(
            days=day_index
        )

        daily_visits = get_daily_visits(selected_date)

        for employee in get_daily_employees(selected_date):

            assigned_visits = sorted(
                [
                    visit
                    for visit in daily_visits
                    if visit.assigned_employee_id == employee.id
                ],
                key=lambda visit: visit.start_time
            )

            if len(assigned_visits) < 2:
                continue

            available_breaks = []

            for first, second in zip(
                assigned_visits,
                assigned_visits[1:]
            ):

                gap = (
                    time_to_minutes(second.start_time)
                    - time_to_minutes(first.start_time)
                    - first.duration_minutes
                )

                travel = get_travel_minutes(
                    first.site_id,
                    second.site_id,
                    employee.transport_mode,
                    travel_lookup
                )

                available_breaks.append(gap - travel)

            assert max(available_breaks) >= 30


def test_travel_data_is_complete():

    expected_count = (
        len(sites) * (len(sites) - 1) // 2
    )

    assert len(travel_times) == expected_count


def test_customer_frequency():

    for site in sites:

        assert site.cleanings_per_month in [
            None, 1, 2, 4
        ]

        if site.cleanings_per_month is None:
            assert site.regular_employee_id is None
        else:
            assert site.regular_employee_id is not None


def test_demo_absence_proposal():

    daily_employees = get_daily_employees(
        DEMO_START_DATE
    )

    daily_visits = get_daily_visits(
        DEMO_START_DATE
    )

    proposal = create_schedule_proposal(
        daily_employees,
        sites,
        daily_visits,
        travel_times,
        absent_employee_ids=[1]
    )

    assert proposal.total_visits == len(daily_visits)

    assert 1 not in proposal.assignments.values()

    assert proposal.changed_visits > 0

    available_ids = {
        employee.id
        for employee in daily_employees
    }

    assert all(
        employee_id is None
        or employee_id in available_ids
        for employee_id in proposal.assignments.values()
    )