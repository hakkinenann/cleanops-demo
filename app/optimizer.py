from datetime import date, time
from app.models import Employee, Site, CleaningVisit
from app.models import TravelTime, TransportMode
from datetime import timedelta


def time_to_minutes(value: time) -> int:
    return value.hour * 60 + value.minute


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
    travel_times: list[TravelTime]
) -> int:

    if from_site_id == to_site_id:
        return 0

    for travel in travel_times:
        if (
            travel.from_site_id == from_site_id
            and travel.to_site_id == to_site_id
        ) or (
            travel.from_site_id == to_site_id
            and travel.to_site_id == from_site_id
        ):
            if transport_mode == TransportMode.CAR:
                return travel.car_minutes

            return travel.public_transport_minutes

    raise ValueError(
        f"Missing travel time between "
        f"{from_site_id} and {to_site_id}"
    )

def can_combine_visits(
    employee: Employee,
    visit_a: CleaningVisit,
    visit_b: CleaningVisit,
    travel_times: list[TravelTime]
) -> bool:

    first, second = sorted(
        [visit_a, visit_b],
        key=lambda visit: visit.start_time
    )

    first_end = (
        time_to_minutes(first.start_time)
        + first.duration_minutes
    )

    second_start = time_to_minutes(second.start_time)

    travel_minutes = get_travel_minutes(
        first.site_id,
        second.site_id,
        employee.transport_mode,
        travel_times
    )

    return first_end + travel_minutes <= second_start

def count_recent_reschedules(
    site: Site,
    reference_date: date,
    days: int = 30
) -> int:

    cutoff_date = reference_date - timedelta(days=days)

    return sum(
        1
        for reschedule_date in site.reschedule_history
        if cutoff_date <= reschedule_date < reference_date
    )