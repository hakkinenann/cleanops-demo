"""Constraint-based optimization for daily cleaning schedules.

Uses OR-Tools CP-SAT to reassign cleaning visits while respecting
employee availability, working hours, site eligibility, travel
times and lunch breaks.

Optimization priorities are applied lexicographically.
"""

from datetime import date, time, timedelta
from itertools import combinations

from ortools.sat.python import cp_model

from app.models import (
    Employee,
    Site,
    CleaningVisit,
    TravelTime,
    TransportMode,
)


def time_to_minutes(clock_time: time) -> int:
    return clock_time.hour * 60 + clock_time.minute


def is_eligible(employee: Employee, site: Site) -> bool:
    """Check employee availability and suitability for a site.

    Complex sites require previous experience at the site
    or qualification for complex cleaning assignments.
    """
        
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
    """Build a symmetric lookup table for travel times.

    Travel times are assumed to be identical in both directions.
    Duplicate site pairs are rejected to prevent ambiguous data.
    """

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
    """Check whether two visits can fit into the same schedule.

    Visits must not overlap, and sufficient travel time must
    be available between them. Lunch breaks, eligibility and
    working hours are handled by separate constraints.
    """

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
    """Count previous reschedules within the specified lookback period.

    Defaults to 30 days and excludes the reference date itself.
    """
        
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
    """Require a lunch break for employees with multiple visits.

    At least one gap between consecutive assigned visits must
    accommodate both travel and the required lunch break.

    The default lunch break is 30 minutes. Employees with fewer
    than two assigned visits are not subject to this constraint.
    """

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

                # A potential lunch break is valid only if both
                # visits are assigned to the employee and no other
                # assigned visit occurs between them.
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

        # A lunch break becomes mandatory when the employee
        # has at least two assigned visits.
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
    """Maximize an objective and lock its optimal value."""

    model.maximize(objective)

    status = solver.solve(model)

    if status != cp_model.OPTIMAL:
        raise RuntimeError(
            "Could not find an optimal solution"
        )

    best_value = solver.value(objective)

    # Preserve the optimal value of this objective so that
    # lower-priority objectives cannot weaken the result.
    model.add(objective == best_value)

    return best_value


def minimize_and_lock(
    model: cp_model.CpModel,
    solver: cp_model.CpSolver,
    objective: cp_model.LinearExpr | int
) -> int:
    """Minimize an objective and lock its optimal value."""

    model.minimize(objective)

    status = solver.solve(model)

    if status != cp_model.OPTIMAL:
        raise RuntimeError("Could not find an optimal solution")

    best_value = solver.value(objective)

    # Preserve the optimal value of this objective so that
    # lower-priority objectives cannot weaken the result.
    model.add(objective == best_value)

    return best_value


def build_travel_objective(
    model: cp_model.CpModel,
    employees: list[Employee],
    visits: list[CleaningVisit],
    assignments: dict,
    travel_lookup: dict[tuple[int, int], TravelTime]
) -> cp_model.LinearExpr | int:
    """Build an objective representing total travel time between sites.
    
    Only travel between consecutive assigned visits is counted.
    Travel to the first site and from the last site is excluded.
    """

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

                # This variable is true only when both visits are
                # assigned to the employee and no intermediate
                # visit is assigned to the same employee.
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
    """Find an optimal assignment of employees to cleaning visits.

    Higher-priority objectives are optimized and locked before
    lower-priority objectives are considered.

    Returns a mapping of visit IDs to employee IDs.
    Uncovered visits are represented by None.
    """
    
    visit_dates = {visit.date for visit in visits}
    if len(visit_dates) > 1:
        raise ValueError("All visits must belong to the same date")

    travel_lookup = build_travel_lookup(travel_times)
    
    model = cp_model.CpModel()

    sites_by_id = {
        site.id: site for site in sites
    }

    assignments = {}

    # Create one binary decision variable per employee-visit pair.
    for employee in employees:
        for visit in visits:
            assignments[employee.id, visit.id] = (
                model.new_bool_var(
                    f"employee_{employee.id}_visit_{visit.id}"
                )
            )

    # Exclude assignments that violate eligibility or working hours.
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

    # Each visit may have at most one assigned employee.
    # Leaving a visit uncovered is allowed.
    for visit in visits:
        model.add(
            sum(
                assignments[employee.id, visit.id]
                for employee in employees
            ) <= 1
        )
    
    # Prevent overlapping visits and assignments with
    # insufficient travel time between sites.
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

    # Require at least one lunch break for employees
    # with two or more assigned visits.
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

