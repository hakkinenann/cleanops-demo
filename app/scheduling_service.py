"""Service layer for handling employee absences and schedule proposals.

Connects the scheduling optimizer with the application by creating
proposals, explaining assignment changes and applying approved schedules.

The original schedule remains unchanged until a proposal is applied.
"""

from dataclasses import dataclass, replace

from app.models import (
    Employee,
    Site,
    CleaningVisit,
    TravelTime,
)
from app.optimizer import (
    optimize_schedule,
    count_recent_reschedules,
)


@dataclass
class VisitChange:
    """Describe a changed or uncovered visit in a schedule proposal."""
    visit_id: int
    site_id: int
    site_name: str
    original_employee_id: int | None
    original_employee_name: str | None
    proposed_employee_id: int | None
    proposed_employee_name: str | None
    reasons: list[str]
    special_instructions: list[str]
    access_instructions: str


@dataclass
class ScheduleProposal:
    """Represent a proposed schedule with assignments, changes and summary statistics."""
    absent_employee_ids: list[int]
    total_visits: int
    covered_visits: int
    uncovered_visits: int
    changed_visits: int
    assignments: dict[int, int | None]
    changes: list[VisitChange]


def get_employee_name(
    employee_id: int | None,
    employees_by_id: dict[int, Employee]
) -> str | None:

    if employee_id is None:
        return None

    employee = employees_by_id.get(employee_id)

    if employee is None:
        return None

    return employee.name


def build_change_reasons(
    visit: CleaningVisit,
    site: Site,
    proposed_employee: Employee | None,
    absent_employee_ids: set[int]
) -> list[str]:
    """Generate readable explanations for a proposed assignment for user.

    Uncovered visits include instructions to contact the customer
    and arrange a new appointment.
    """

    reasons = []

    if visit.assigned_employee_id in absent_employee_ids:
        reasons.append(
            "Original employee is absent."
        )

    if proposed_employee is None:
        reasons.append(
            "Visit could not be covered in the optimized schedule. "
            "Contact the customer to arrange a new appointment."
        )
        return reasons

    if proposed_employee.id in site.familiar_employee_ids:
        reasons.append(
            "Employee is familiar with the site."
        )

    if (
        site.is_complex
        and proposed_employee.qualified_for_complex_sites
    ):
        reasons.append(
            "Employee is qualified for complex sites."
        )

    recent_reschedules = count_recent_reschedules(
        site,
        visit.date
    )

    if recent_reschedules > 0:
        reasons.append(
            f"Visit has been rescheduled "
            f"{recent_reschedules} time(s) "
            f"within the last 30 days."
        )

    if proposed_employee.is_floater:
        reasons.append(
            "A floater is assigned to cover the visit."
        )

    reasons.append(
        "Assignment satisfies working hours, "
        "eligibility and travel constraints."
    )

    return reasons


def create_schedule_proposal(
    employees: list[Employee],
    sites: list[Site],
    visits: list[CleaningVisit],
    travel_times: list[TravelTime],
    absent_employee_ids: list[int]
) -> ScheduleProposal:
    """Create an optimized schedule proposal for employee absences.

    Existing and newly reported absences are taken into account.
    The proposal includes updated assignments, explanations for
    changed or uncovered visits and summary statistics.

    Original employees and visits are not modified.
    """

    employee_ids = {
        employee.id
        for employee in employees
    }

    requested_absences = set(absent_employee_ids)

    if not requested_absences.issubset(employee_ids):
        raise ValueError("Unknown absent employee ID")

    # Create updated employee copies while preserving existing absences.
    updated_employees = [
        replace(
            employee,
            is_absent=(
                employee.is_absent
                or employee.id in requested_absences
            )
        )
        for employee in employees
    ]

    all_absent_ids = {
        employee.id
        for employee in updated_employees
        if employee.is_absent
    }

    employees_by_id = {
        employee.id: employee
        for employee in updated_employees
    }

    sites_by_id = {
        site.id: site
        for site in sites
    }

    # Optimize the schedule without modifying the original visits.
    assignments = optimize_schedule(
        updated_employees,
        sites,
        visits,
        travel_times
    )

    changes = []

    # Include changed assignments and all uncovered visits
    # in the proposal details.
    for visit in visits:

        proposed_employee_id = assignments[visit.id]

        if (
            visit.assigned_employee_id == proposed_employee_id
            and proposed_employee_id is not None
        ):
            continue

        site = sites_by_id[visit.site_id]

        proposed_employee = employees_by_id.get(
            proposed_employee_id
        )

        reasons = build_change_reasons(
            visit,
            site,
            proposed_employee,
            all_absent_ids
        )

        changes.append(
            VisitChange(
                visit_id=visit.id,
                site_id=site.id,
                site_name=site.name,
                original_employee_id=visit.assigned_employee_id,
                original_employee_name=get_employee_name(
                    visit.assigned_employee_id,
                    employees_by_id
                ),
                proposed_employee_id=proposed_employee_id,
                proposed_employee_name=get_employee_name(
                    proposed_employee_id,
                    employees_by_id
                ),
                reasons=reasons,
                special_instructions=list(
                    site.special_instructions
                ),
                access_instructions=site.access_instructions
            )
        )

    covered_visits = sum(
        1
        for employee_id in assignments.values()
        if employee_id is not None
    )

    changed_visits = sum(
        1
        for visit in visits
        if assignments[visit.id] != visit.assigned_employee_id
    )

    return ScheduleProposal(
        absent_employee_ids=sorted(all_absent_ids),
        total_visits=len(visits),
        covered_visits=covered_visits,
        uncovered_visits=len(visits) - covered_visits,
        changed_visits=changed_visits,
        assignments=assignments,
        changes=changes
    )


def apply_schedule_proposal(
    visits: list[CleaningVisit],
    proposal: ScheduleProposal
) -> list[CleaningVisit]:
    """Apply a schedule proposal by creating updated visit copies.

    Validate that the proposal contains assignments for exactly
    the same visit IDs as the current schedule.

    The original visit objects remain unchanged.
    """

    visit_ids = {
        visit.id
        for visit in visits
    }

    if visit_ids != set(proposal.assignments):
        raise ValueError(
            "Proposal does not match the current visits"
        )

    return [
        replace(
            visit,
            assigned_employee_id=proposal.assignments[visit.id]
        )
        for visit in visits
    ]