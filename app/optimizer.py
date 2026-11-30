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

def add_lunch_break_constraints(
    model: cp_model.CpModel,
    employees: list[Employee],
    visits: list[CleaningVisit],
    assignments: dict,
    travel_lookup: dict[tuple[int, int], TravelTime],
    lunch_minutes: int = 30
) -> None:

    sorted_visits = sorted(
        visits,
        key=lambda visit: visit.start_time
    )

    for employee in employees:

        employee_assignments = [
            assignments[employee.id, visit.id]
            for visit in sorted_visits
        ]

        lunch_options = []

        for i, first in enumerate(sorted_visits):
            for j in range(i + 1, len(sorted_visits)):

                second = sorted_visits[j]

                first_end = (
                    time_to_minutes(first.start_time)
                    + first.duration_minutes
                )

                second_start = time_to_minutes(
                    second.start_time
                )

                gap = second_start - first_end

                if gap < lunch_minutes:
                    continue

                travel_minutes = get_travel_minutes(
                    first.site_id,
                    second.site_id,
                    employee.transport_mode,
                    travel_lookup
                )

                if gap < travel_minutes + lunch_minutes:
                    continue

                lunch = model.new_bool_var(
                    f"lunch_{employee.id}_"
                    f"{first.id}_{second.id}"
                )

                model.add(
                    lunch <= assignments[employee.id, first.id]
                )

                model.add(
                    lunch <= assignments[employee.id, second.id]
                )

                for intermediate in sorted_visits[i + 1:j]:
                    model.add(
                        lunch
                        + assignments[employee.id, intermediate.id]
                        <= 1
                    )

                lunch_options.append(lunch)

        needs_lunch = model.new_bool_var(
            f"needs_lunch_{employee.id}"
        )

        model.add(
            sum(employee_assignments) >= 2
        ).only_enforce_if(needs_lunch)

        model.add(
            sum(employee_assignments) <= 1
        ).only_enforce_if(needs_lunch.Not())

        model.add(
            sum(lunch_options) >= 1
        ).only_enforce_if(needs_lunch)

def maximize_and_lock(
    model: cp_model.CpModel,
    solver: cp_model.CpSolver,
    objective: cp_model.LinearExpr | int
) -> int:

    model.maximize(objective)

    status = solver.solve(model)

    if status != cp_model.OPTIMAL:
        raise RuntimeError(
            "Could not find an optimal solution"
        )

    best_value = solver.value(objective)

    model.add(objective == best_value)

    return best_value

def minimize_and_lock(
    model: cp_model.CpModel,
    solver: cp_model.CpSolver,
    objective: cp_model.LinearExpr | int
) -> int:
    model.minimize(objective)

    status = solver.solve(model)

    if status != cp_model.OPTIMAL:
        raise RuntimeError("Could not find an optimal solution")

    best_value = solver.value(objective)
    model.add(objective == best_value)

    return best_value

def build_travel_objective(
    model: cp_model.CpModel,
    employees: list[Employee],
    visits: list[CleaningVisit],
    assignments: dict,
    travel_lookup: dict[tuple[int, int], TravelTime]
) -> cp_model.LinearExpr | int:

    sorted_visits = sorted(
        visits,
        key=lambda visit: visit.start_time
    )

    travel_terms = []

    for employee in employees:
        for i, first_visit in enumerate(sorted_visits):
            for j in range(i + 1, len(sorted_visits)):
                second_visit = sorted_visits[j]

                if not can_combine_visits(
                    employee,
                    first_visit,
                    second_visit,
                    travel_lookup
                ):
                    continue

                first_assignment = assignments[
                    employee.id, first_visit.id
                ]

                second_assignment = assignments[
                    employee.id, second_visit.id
                ]

                intermediate_assignments = [
                    assignments[employee.id, visit.id]
                    for visit in sorted_visits[i + 1:j]
                ]

                consecutive = model.new_bool_var(
                    f"travel_{employee.id}_"
                    f"{first_visit.id}_{second_visit.id}"
                )

                model.add(
                    consecutive <= first_assignment
                )

                model.add(
                    consecutive <= second_assignment
                )

                for intermediate in intermediate_assignments:
                    model.add(
                        consecutive + intermediate <= 1
                    )

                model.add(
                    consecutive >=
                    first_assignment
                    + second_assignment
                    - 1
                    - sum(intermediate_assignments)
                )

                travel_minutes = get_travel_minutes(
                    first_visit.site_id,
                    second_visit.site_id,
                    employee.transport_mode,
                    travel_lookup
                )

                travel_terms.append(
                    consecutive * travel_minutes
                )

    return sum(travel_terms)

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

    # Ensure a lunch break between consecutive visits
    add_lunch_break_constraints(
        model,
        employees,
        visits,
        assignments,
        travel_lookup
    )

    solver = cp_model.CpSolver()

    # Priority 1: Maximize the number of covered visits
    covered_visits = sum(assignments.values())

    maximize_and_lock(
        model,
        solver,
        covered_visits
    )

    # Priority 2: Protect previously rescheduled visits
    reschedule_counts = {
        visit.id: count_recent_reschedules(
            sites_by_id[visit.site_id],
            visit.date
        )
        for visit in visits
    }

    reschedule_score = sum(
        assignments[employee.id, visit.id]
        * reschedule_counts[visit.id]
        for employee in employees
        for visit in visits
    )

    maximize_and_lock(
        model,
        solver,
        reschedule_score
    )

    # Priority 3: Preserve original assignments
    preserved_assignments = sum(
        assignments[employee.id, visit.id]
        for employee in employees
        for visit in visits
        if visit.assigned_employee_id == employee.id
    )
    
    maximize_and_lock(
        model,
        solver,
        preserved_assignments
    )

    # Priority 4: Prefer employees familiar with the site
    familiar_assignments = sum(
        assignments[employee.id, visit.id]
        for employee in employees
        for visit in visits
        if employee.id in sites_by_id[visit.site_id].familiar_employee_ids
    )

    maximize_and_lock(model, solver, familiar_assignments)
    
    # Priority 5: Preserve floater capacity
    floater_minutes = sum(
        assignments[employee.id, visit.id]
        * visit.duration_minutes
        for employee in employees
        for visit in visits
        if employee.is_floater
    )

    minimize_and_lock(model, solver, floater_minutes)

# Priority 6: Minimize total travel time
    total_travel_minutes = build_travel_objective(
        model,
        employees,
        visits,
        assignments,
        travel_lookup
    )

    minimize_and_lock(
        model,
        solver,
        total_travel_minutes
    )


    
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

