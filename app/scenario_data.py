"""Generate fictional data for a five-day cleaning operations demo.

Includes employees, work shifts, customer sites, cleaning visits
and estimated travel times.

The generated schedule is reproducible and designed to demonstrate
different employee absence and rescheduling scenarios.

All customer and employee records are fictional.
"""

from dataclasses import replace
from datetime import date, time, timedelta
from itertools import combinations
from random import Random

from app.models import (
    Employee,
    Site,
    CleaningVisit,
    TravelTime,
    TransportMode,
    WorkShift,
)


DEMO_START_DATE = date(2026, 11, 30)


def create_employees() -> list[Employee]:
    """Create fictional employees with varying working hours,
    transport modes, qualifications and floater roles.
    """
    return [
        Employee(
            1, "Emma", time(8), time(16),
            TransportMode.CAR,
            qualified_for_complex_sites=True
        ),
        Employee(
            2, "Laura", time(8), time(16),
            TransportMode.PUBLIC_TRANSPORT,
            is_floater=True
        ),
        Employee(
            3, "Mikko", time(8), time(16),
            TransportMode.CAR
        ),
        Employee(
            4, "Sofia", time(9), time(17),
            TransportMode.CAR,
            qualified_for_complex_sites=True
        ),
        Employee(
            5, "Anna", time(8), time(12),
            TransportMode.CAR
        ),
        Employee(
            6, "Elias", time(8), time(16),
            TransportMode.PUBLIC_TRANSPORT
        ),
        Employee(
            7, "Maria", time(8), time(16),
            TransportMode.CAR,
            qualified_for_complex_sites=True
        ),
        Employee(
            8, "Aino", time(13), time(17),
            TransportMode.PUBLIC_TRANSPORT
        ),
        Employee(
            9, "Oskari", time(8), time(16),
            TransportMode.CAR
        ),
        Employee(
            10, "Julia", time(8), time(16),
            TransportMode.CAR,
            is_floater=True
        )
    ]


def create_work_shifts(
    employees: list[Employee]
) -> list[WorkShift]:
    """Generate employee work shifts for the five-day demo period.

    Selected employees have days off to demonstrate varying
    daily staff availability.
    """

    working_days = {
        6: [0, 2, 4],
        8: [0, 1, 3, 4],
        10: [1, 2, 3]
    }

    shifts = []

    for employee in employees:
        days = working_days.get(
            employee.id,
            range(5)
        )

        for day_index in days:
            shifts.append(
                WorkShift(
                    employee_id=employee.id,
                    date=DEMO_START_DATE + timedelta(
                        days=day_index
                    ),
                    start_time=employee.shift_start,
                    end_time=employee.shift_end
                )
            )

    return shifts


def create_demo_schedule(
    employees: list[Employee],
    work_shifts: list[WorkShift]
) -> tuple[list[Site], list[CleaningVisit]]:
    """Generate customer sites and their initial cleaning visits.

    The schedule includes recurring and one-time cleaning assignments,
    varying visit durations, customer feedback, site familiarity
    and rescheduling history.

    A fixed random seed ensures reproducible demo data.
    """

    # Keep demo scenarios reproducible across application restarts.
    rng = Random(42)

    sites = []
    visits = []

    employees_by_id = {
        employee.id: employee
        for employee in employees
    }

    districts = [
        "Herttoniemi",
        "Kulosaari",
        "Kalasatama",
        "Kallio",
        "Pasila",
        "Arabianranta",
        "Munkkiniemi",
        "Lauttasaari"
    ]

    first_names = [
        "Helena", "Kari", "Leena", "Juhani",
        "Marja", "Pekka", "Sari", "Antti",
        "Riitta", "Ville", "Tiina", "Jari",
        "Elina", "Markus", "Kaisa", "Matti"
    ]

    last_names = [
        "Virtanen", "Korhonen", "Laine",
        "Nieminen", "Salminen", "Heikkinen"
    ]

    instructions = [
        "Clean shower walls carefully.",
        "Remove dust from skirting boards.",
        "Pay special attention to kitchen surfaces.",
        "Clean mirrors without leaving streaks.",
        "Vacuum underneath the sofa.",
        "Use customer-provided cleaning products.",
        "Remove limescale from bathroom fixtures.",
        "Do not move fragile decorative items."
    ]

    feedback = [
        "Customer was very happy with the previous visit.",
        "Customer requested more thorough vacuuming.",
        "Pay additional attention to bathroom surfaces.",
        "Customer appreciated the careful kitchen cleaning."
    ]

    notes = [
        "There is a dog in the apartment.",
        "Sensitive wooden floor.",
        "Cleaning equipment is stored in the utility room.",
        "Customer may be working from home.",
        "Use a separate cloth for delicate surfaces."
    ]

    visit_id = 1

    for day_index in range(5):

        visit_date = DEMO_START_DATE + timedelta(
            days=day_index
        )

        daily_shifts = [
            shift
            for shift in work_shifts
            if shift.date == visit_date
        ]

        for shift in daily_shifts:

            employee = employees_by_id[shift.employee_id]

            shift_start = (
                shift.start_time.hour * 60
                + shift.start_time.minute
            )

            shift_end = (
                shift.end_time.hour * 60
                + shift.end_time.minute
            )

            shift_duration = shift_end - shift_start

            daily_slots = []

            # Floaters have occasional planned visits.
            if employee.is_floater:

                if (day_index + employee.id) % 2 == 0:
                    daily_slots.append(
                        (shift_start + 240, 150)
                    )

            # Part-time employees have one visit.
            elif shift_duration <= 240:

                duration = rng.choice(
                    [120, 150, 180, 240]
                )

                daily_slots.append(
                    (shift_start, duration)
                )

            # Full-time employees usually have two visits.
            else:

                morning_duration = rng.choice(
                    [120, 150, 180, 240]
                )

                # Reserve 75 minutes for travel and a lunch break.
                # This accommodates the longest demo travel time
                # of 45 minutes and a 30-minute lunch.
                afternoon_start = (
                    shift_start
                    + morning_duration
                    + 75
                )

                possible_durations = [
                    duration
                    for duration in [120, 150, 180, 240]
                    if afternoon_start + duration <= shift_end
                ]

                daily_slots.append(
                    (shift_start, morning_duration)
                )

                if possible_durations:
                    afternoon_duration = rng.choice(
                        possible_durations
                    )

                    daily_slots.append(
                        (afternoon_start, afternoon_duration)
                    )

            for slot_index, (start, duration) in enumerate(daily_slots):

                # Group most visits geographically while introducing
                # occasional travel between different districts.
                district_index = (employee.id - 1) % len(districts)

                if slot_index == 1 and (employee.id + day_index) % 3 == 0:
                    district_index = (district_index + 1) % len(districts)

                site_id = 100 + visit_id

                # Floaters handle one-time cleaning assignments.
                # Other employees primarily serve recurring customers.
                is_one_time = (
                    employee.is_floater
                    or rng.random() < 0.15
                )

                is_complex = rng.random() < 0.15

                familiar_ids = []

                if not is_one_time:

                    familiar_ids.append(employee.id)

                    if rng.random() < 0.5:

                        familiar_ids.append(
                            rng.choice([
                                candidate.id
                                for candidate in employees
                                if candidate.id != employee.id
                            ])
                        )

                # Ensure that the original employee is eligible
                # to perform the generated cleaning visit.
                if (
                    is_complex
                    and employee.id not in familiar_ids
                    and not employee.qualified_for_complex_sites
                ):
                    is_complex = False

                reschedule_history = []

                if not is_one_time:

                    reschedule_history = [
                        visit_date - timedelta(days=offset)
                        for offset in rng.sample(
                            range(7, 45),
                            rng.choice([0, 0, 0, 1, 2])
                        )
                    ]

                customer_name = (
                    f"{first_names[(visit_id - 1) % 16]} "
                    f"{last_names[((visit_id - 1) // 16) % len(last_names)]}"
                )

                site = Site(
                    id=site_id,
                    name=f"Home {site_id}",
                    regular_employee_id=(
                        None if is_one_time else employee.id
                    ),
                    is_complex=is_complex,
                    familiar_employee_ids=familiar_ids,
                    special_instructions=rng.sample(
                        instructions,
                        rng.choice([0, 1, 2])
                    ),
                    access_instructions=rng.choice([
                        "Key available at the office.",
                        "Customer opens the door.",
                        "Key available in the key cabinet."
                    ]),
                    reschedule_history=reschedule_history,
                    customer_name=customer_name,
                    district=districts[district_index],
                    area_sqm=rng.randint(40, 140),
                    cleanings_per_month=(
                        None if is_one_time
                        else rng.choice([1, 2, 2, 4])
                    ),
                    customer_feedback=(
                        [] if is_one_time
                        else rng.sample(
                            feedback,
                            rng.choice([0, 1])
                        )
                    ),
                    employee_notes=(
                        [] if is_one_time
                        else rng.sample(
                            notes,
                            rng.choice([0, 1, 2])
                        )
                    )
                )

                visit = CleaningVisit(
                    id=visit_id,
                    site_id=site_id,
                    date=visit_date,
                    start_time=time(
                        start // 60,
                        start % 60
                    ),
                    duration_minutes=duration,
                    assigned_employee_id=employee.id
                )

                sites.append(site)
                visits.append(visit)

                visit_id += 1

    return sites, visits


def create_travel_times(
    sites: list[Site]
) -> list[TravelTime]:
    """Generate simplified travel time estimates between customer sites.

    Travel times depend on the transport mode and whether the
    sites are located in the same district.

    Estimates are symmetric and do not use real routing data.
    """

    travel_times = []

    for site_a, site_b in combinations(sites, 2):

        if site_a.district == site_b.district:
            car_minutes = 10
            public_transport_minutes = 20
        else:
            car_minutes = 25
            public_transport_minutes = 45

        travel_times.append(
            TravelTime(
                from_site_id=site_a.id,
                to_site_id=site_b.id,
                car_minutes=car_minutes,
                public_transport_minutes=public_transport_minutes
            )
        )

    return travel_times


# Initialize the shared baseline demo data when the module is imported.
employees = create_employees()
work_shifts = create_work_shifts(employees)

sites, visits = create_demo_schedule(
    employees,
    work_shifts
)

travel_times = create_travel_times(sites)


def get_daily_employees(
    selected_date: date
) -> list[Employee]:
    """Return employee copies with working hours for the selected date.

    Employees without a scheduled shift are excluded.
    """

    shifts_by_employee = {
        shift.employee_id: shift
        for shift in work_shifts
        if shift.date == selected_date
    }

    return [
        replace(
            employee,
            shift_start=shifts_by_employee[
                employee.id
            ].start_time,
            shift_end=shifts_by_employee[
                employee.id
            ].end_time
        )
        for employee in employees
        if employee.id in shifts_by_employee
    ]


def get_daily_visits(
    selected_date: date
) -> list[CleaningVisit]:

    return [
        visit
        for visit in visits
        if visit.date == selected_date
    ]