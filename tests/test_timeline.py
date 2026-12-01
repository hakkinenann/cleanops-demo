from dataclasses import replace
from datetime import date, time

import pytest

from app.models import (
    Employee,
    CleaningVisit,
    TravelTime,
    TransportMode
)

from app.timeline import (
    TimelineBlock,
    build_timeline_blocks
)


@pytest.fixture
def employee():
    return Employee(
        id=1,
        name="Emma",
        shift_start=time(8),
        shift_end=time(17),
        transport_mode=TransportMode.CAR
    )


@pytest.fixture
def visits():
    return [
        CleaningVisit(
            id=1,
            site_id=101,
            date=date(2026, 12, 1),
            start_time=time(8),
            duration_minutes=180,
            assigned_employee_id=1
        ),
        CleaningVisit(
            id=2,
            site_id=102,
            date=date(2026, 12, 1),
            start_time=time(12),
            duration_minutes=180,
            assigned_employee_id=1
        )
    ]


@pytest.fixture
def travel_times():
    return [
        TravelTime(
            from_site_id=101,
            to_site_id=102,
            car_minutes=15,
            public_transport_minutes=30
        )
    ]


def test_car_travel_and_lunch(
    employee, visits, travel_times
):
    blocks = build_timeline_blocks(
        [employee], visits, travel_times
    )

    assert blocks == [
        TimelineBlock(
            1, "travel", time(11), 15
        ),
        TimelineBlock(
            1, "lunch", time(11, 15), 30
        )
    ]


def test_public_transport(
    employee, visits, travel_times
):
    employee = replace(
        employee,
        transport_mode=TransportMode.PUBLIC_TRANSPORT
    )

    blocks = build_timeline_blocks(
        [employee], visits, travel_times
    )

    assert blocks == [
        TimelineBlock(
            1, "travel", time(11), 30
        ),
        TimelineBlock(
            1, "lunch", time(11, 30), 30
        )
    ]


def test_single_visit(
    employee, visits, travel_times
):
    assert build_timeline_blocks(
        [employee], visits[:1], travel_times
    ) == []


def test_no_visits(employee, travel_times):
    assert build_timeline_blocks(
        [employee], [], travel_times
    ) == []


def test_absent_employee(
    employee, visits, travel_times
):
    assert build_timeline_blocks(
        [employee],
        visits,
        travel_times,
        absent_employee_ids=[1]
    ) == []


def test_unassigned_visit(
    employee, visits, travel_times
):
    visits[1] = replace(
        visits[1],
        assigned_employee_id=None
    )

    assert build_timeline_blocks(
        [employee], visits, travel_times
    ) == []


def test_unsorted_visits(
    employee, visits, travel_times
):
    assert build_timeline_blocks(
        [employee], visits, travel_times
    ) == build_timeline_blocks(
        [employee], visits[::-1], travel_times
    )


def test_zero_travel_time(employee, visits):
    visits[1] = replace(
        visits[1],
        site_id=101
    )

    assert build_timeline_blocks(
        [employee], visits, []
    ) == [
        TimelineBlock(
            1, "lunch", time(11), 30
        )
    ]


def test_insufficient_travel_time(
    employee, visits, travel_times
):
    visits[1] = replace(
        visits[1],
        start_time=time(11, 10)
    )

    with pytest.raises(ValueError):
        build_timeline_blocks(
            [employee], visits, travel_times
        )


def test_lunch_in_later_gap(
    employee, visits, travel_times
):
    visits[1] = replace(
        visits[1],
        start_time=time(11, 20),
        duration_minutes=120
    )

    visits.append(
        CleaningVisit(
            id=3,
            site_id=103,
            date=date(2026, 12, 1),
            start_time=time(14, 30),
            duration_minutes=120,
            assigned_employee_id=1
        )
    )

    travel_times.append(
        TravelTime(102, 103, 15, 30)
    )

    blocks = build_timeline_blocks(
        [employee], visits, travel_times
    )

    assert blocks == [
        TimelineBlock(
            1, "travel", time(11), 15
        ),
        TimelineBlock(
            1, "travel", time(13, 20), 15
        ),
        TimelineBlock(
            1, "lunch", time(13, 35), 30
        )
    ]


def test_only_one_lunch_break(
    employee, visits, travel_times
):
    visits.append(
        CleaningVisit(
            id=3,
            site_id=103,
            date=date(2026, 12, 1),
            start_time=time(16),
            duration_minutes=60,
            assigned_employee_id=1
        )
    )

    travel_times.append(
        TravelTime(102, 103, 15, 30)
    )

    blocks = build_timeline_blocks(
        [employee], visits, travel_times
    )

    assert sum(
        block.type == "lunch"
        for block in blocks
    ) == 1

    assert sum(
        block.type == "travel"
        for block in blocks
    ) == 2