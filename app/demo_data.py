"""Small fictional dataset for automated testing.

Provides a fixed set of employees, customer sites, cleaning visits
and travel times for testing scheduling and optimization logic.

The interactive demo uses the larger dataset in scenario_data.py.
"""

from datetime import date, time
from app.models import (
    Employee,
    Site,
    CleaningVisit,
    TravelTime,
    TransportMode
)


employees = [
    Employee(
        id=1,
        name="Emma",
        shift_start=time(8, 0),
        shift_end=time(16, 0),
        transport_mode=TransportMode.CAR
    ),
    Employee(
        id=2,
        name="Laura",
        shift_start=time(8, 0),
        shift_end=time(16, 0),
        transport_mode=TransportMode.PUBLIC_TRANSPORT,
        is_floater=True
    ),
    Employee(
        id=3,
        name="Mikko",
        shift_start=time(8, 0),
        shift_end=time(16, 0),
        transport_mode=TransportMode.CAR
    ),
    Employee(
        id=4,
        name="Sofia",
        shift_start=time(9, 0),
        shift_end=time(16, 0),
        transport_mode=TransportMode.CAR,
        qualified_for_complex_sites=True
    )
]

sites = [
    Site(
        id=101,
        name="Kohde A",
        regular_employee_id=1,
        familiar_employee_ids=[1, 2],
        special_instructions=[
            "Kiinnitä erityistä huomiota imurointiin."
        ],
        access_instructions="Avain toimistolta."
    ),
    Site(
        id=102,
        name="Kohde B",
        regular_employee_id=1,
        is_complex=True,
        familiar_employee_ids=[1, 3],
        special_instructions=[
            "Suihkuseinän kalkinpoisto jokaisella käynnillä."
        ],
        reschedule_history=[date(2026, 11, 16)]
    ),
    Site(
        id=103,
        name="Kohde C",
        regular_employee_id=3,
        familiar_employee_ids=[3, 4]
    ),
    Site(
        id=104,
        name="Kohde D",
        regular_employee_id=3,
        familiar_employee_ids=[3]
    ),
    Site(
        id=105,
        name="Kohde E",
        regular_employee_id=4,
        familiar_employee_ids=[4, 2]
    ),
    Site(
        id=106,
        name="Kohde F",
        regular_employee_id=4,
        familiar_employee_ids=[4]
    )
]

demo_date = date(2026, 11, 30)

visits = [
    CleaningVisit(1, 101, demo_date, time(8, 0), 180, 1),
    CleaningVisit(2, 102, demo_date, time(12, 0), 180, 1),
    CleaningVisit(3, 103, demo_date, time(8, 0), 180, 3),
    CleaningVisit(4, 104, demo_date, time(12, 0), 180, 3),
    CleaningVisit(5, 105, demo_date, time(9, 0), 180, 4),
    CleaningVisit(6, 106, demo_date, time(13, 0), 180, 4)
]

travel_times = [
    TravelTime(101, 102, 15, 30),
    TravelTime(101, 103, 10, 20),
    TravelTime(101, 104, 20, 35),
    TravelTime(101, 105, 25, 45),
    TravelTime(101, 106, 30, 50),
    TravelTime(102, 103, 15, 25),
    TravelTime(102, 104, 10, 20),
    TravelTime(102, 105, 20, 35),
    TravelTime(102, 106, 25, 40),
    TravelTime(103, 104, 15, 30),
    TravelTime(103, 105, 30, 45),
    TravelTime(103, 106, 35, 55),
    TravelTime(104, 105, 20, 35),
    TravelTime(104, 106, 15, 25),
    TravelTime(105, 106, 10, 20)
]