"""Generate travel and lunch blocks for the schedule timeline.

Transforms employee visit assignments into additional timeline
elements for visualization in the user interface.
"""

from dataclasses import dataclass
from datetime import time

from app.models import (
    Employee,
    CleaningVisit,
    TravelTime
)

from app.optimizer import (
    time_to_minutes,
    build_travel_lookup,
    get_travel_minutes
)


LUNCH_MINUTES = 30


@dataclass
class TimelineBlock:
    """Represent a travel or lunch block on an employee's timeline."""
    employee_id: int
    type: str
    start_time: time
    duration_minutes: int


def minutes_to_time(value: int) -> time:
    return time(
        hour=value // 60,
        minute=value % 60
    )


def build_timeline_blocks(
    employees: list[Employee],
    visits: list[CleaningVisit],
    travel_times: list[TravelTime],
    absent_employee_ids: list[int] | None = None
) -> list[TimelineBlock]:
    """Generate travel and lunch blocks between assigned visits.

    Travel is placed immediately after the preceding visit.
    A lunch break is placed in the first suitable gap after travel.

    Absent employees are excluded from timeline block generation.
    """

    absent_ids = set(absent_employee_ids or [])

    travel_lookup = build_travel_lookup(
        travel_times
    )

    blocks = []

    for employee in employees:

        if (
            employee.is_absent
            or employee.id in absent_ids
        ):
            continue

        assigned_visits = sorted(
            [
                visit
                for visit in visits
                if visit.assigned_employee_id == employee.id
            ],
            key=lambda visit: visit.start_time
        )

        lunch_added = False

        # Process consecutive visits in chronological order.
        for first, second in zip(
            assigned_visits,
            assigned_visits[1:]
        ):

            if first.date != second.date:
                raise ValueError(
                    "Visits must belong to the same date"
                )

            first_end = (
                time_to_minutes(first.start_time)
                + first.duration_minutes
            )

            second_start = time_to_minutes(
                second.start_time
            )

            travel_minutes = get_travel_minutes(
                first.site_id,
                second.site_id,
                employee.transport_mode,
                travel_lookup
            )

            travel_end = first_end + travel_minutes

            if travel_end > second_start:
                raise ValueError(
                    "Insufficient time between visits"
                )

            if travel_minutes > 0:
                blocks.append(
                    TimelineBlock(
                        employee_id=employee.id,
                        type="travel",
                        start_time=minutes_to_time(first_end),
                        duration_minutes=travel_minutes
                    )
                )

            # Place one lunch break in the first gap that
            # has sufficient time remaining after travel.
            if (
                not lunch_added
                and travel_end + LUNCH_MINUTES <= second_start
            ):
                blocks.append(
                    TimelineBlock(
                        employee_id=employee.id,
                        type="lunch",
                        start_time=minutes_to_time(travel_end),
                        duration_minutes=LUNCH_MINUTES
                    )
                )

                lunch_added = True

    return blocks