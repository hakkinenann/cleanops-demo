from datetime import date, time
from app.models import Employee, Site, CleaningVisit
from app.models import TravelTime, TransportMode
from datetime import timedelta
from ortools.sat.python import cp_model
from itertools import combinations


def time_to_minutes(clock_time: time) -> int:
    return clock_time.hour * 60 + clock_time.minute


def is_eligible(employee: Employee, site: Site) -> bool:
    if employee.is_absent:
        return False

    if not site.is_complex:
        return True

    return (
        employee.id in site.familiar_employee_ids
        or employee.qualified_for_complex_sites
    )


def fits_working_hours(
    employee: Employee,
    visit: CleaningVisit
) -> bool:
    visit_start = time_to_minutes(visit.start_time)
    visit_end = visit_start + visit.duration_minutes

    return (
        visit_start >= time_to_minutes(employee.shift_start)
        and visit_end <= time_to_minutes(employee.shift_end)
    )

def get_travel_minutes(
    from_site_id: int,
    to_site_id: int,
    transport_mode: TransportMode,
    travel_lookup: dict[tuple[int, int], TravelTime]
) -> int:

    if from_site_id == to_site_id:
        return 0

    key = tuple(sorted([from_site_id, to_site_id]))
    travel = travel_lookup.get(key)

    if travel is None:
        raise ValueError(
            f"Missing travel time between "
            f"{from_site_id} and {to_site_id}"
        )

    if transport_mode == TransportMode.CAR:
        return travel.car_minutes

    if transport_mode == TransportMode.PUBLIC_TRANSPORT:
        return travel.public_transport_minutes

    raise ValueError(
        f"Unsupported transport mode: {transport_mode}"
    )

def build_travel_lookup(
    travel_times: list[TravelTime]
) -> dict[tuple[int, int], TravelTime]:

    lookup = {}

    for travel in travel_times:
        key = tuple(sorted([
            travel.from_site_id,
            travel.to_site_id
        ]))

        if key in lookup:
            raise ValueError(f"Duplicate travel time for {key}")

        lookup[key] = travel

    return lookup

def can_combine_visits(
    employee: Employee,
    visit_a: CleaningVisit,
    visit_b: CleaningVisit,
    travel_lookup: dict[tuple[int, int], TravelTime]
) -> bool:

    if visit_a.date != visit_b.date:
        raise ValueError("Visits must belong to the same date")

    first, second = sorted(
        [visit_a, visit_b],
        key=lambda visit: visit.start_time
    )

    first_end = (
        time_to_minutes(first.start_time)
        + first.duration_minutes
    )

    second_start = time_to_minutes(second.start_time)

    if first_end > second_start:
        return False

    travel_minutes = get_travel_minutes(
        first.site_id,
        second.site_id,
        employee.transport_mode,
        travel_lookup
    )

    return first_end + travel_minutes <= second_start

def count_recent_reschedules(
    site: Site,
    reference_date: date,
    days: int = 30
) -> int:
    if days < 0:
        raise ValueError("Days must be non-negative")

    cutoff_date = reference_date - timedelta(days=days)

    return sum(
        1
        for reschedule_date in site.reschedule_history
        if cutoff_date <= reschedule_date < reference_date
    )

def optimize_schedule(
    employees: list[Employee],
    sites: list[Site],
    visits: list[CleaningVisit],
    travel_times: list[TravelTime]
) -> dict[int, int | None]:
    visit_dates = {visit.date for visit in visits}
    if len(visit_dates) > 1:
        raise ValueError("All visits must belong to the same date")

    travel_lookup = build_travel_lookup(travel_times)
    
    model = cp_model.CpModel()

    sites_by_id = {
        site.id: site for site in sites
    }

    assignments = {}

    for employee in employees:
        for visit in visits:
            assignments[employee.id, visit.id] = (
                model.new_bool_var(
                    f"employee_{employee.id}_visit_{visit.id}"
                )
            )

    for employee in employees:
        for visit in visits:
            site = sites_by_id[visit.site_id]

            if (
                not is_eligible(employee, site)
                or not fits_working_hours(employee, visit)
            ):
                model.add(
                    assignments[employee.id, visit.id] == 0
                )

    for visit in visits:
        model.add(
            sum(
                assignments[employee.id, visit.id]
                for employee in employees
            ) <= 1
        )
    for employee in employees:
        for visit_a, visit_b in combinations(visits, 2):

            if not can_combine_visits(
                employee,
                visit_a,
                visit_b,
                travel_lookup
            ):
                model.add(
                    assignments[employee.id, visit_a.id]
                    + assignments[employee.id, visit_b.id]
                    <= 1
                )

    model.maximize(
    sum(assignments.values())
    )
    
    solver = cp_model.CpSolver()
    status = solver.solve(model)

    if status not in (
        cp_model.OPTIMAL,
        cp_model.FEASIBLE
    ):
        raise RuntimeError("No feasible solution found")

    result = {
        visit.id: None for visit in visits
    }

    for visit in visits:
        for employee in employees:
            if solver.value(
                assignments[employee.id, visit.id]
            ):
                result[visit.id] = employee.id
                break

    return result