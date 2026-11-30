from dataclasses import dataclass, field
from datetime import date, time
from enum import Enum


class TransportMode(str, Enum):
    CAR = "car"
    PUBLIC_TRANSPORT = "public_transport"


@dataclass
class Employee:
    id: int
    name: str
    shift_start: time
    shift_end: time
    transport_mode: TransportMode
    is_floater: bool = False
    is_absent: bool = False
    qualified_for_complex_sites: bool = False

@dataclass
class Site:
    id: int
    name: str
    regular_employee_id: int | None
    is_complex: bool = False
    familiar_employee_ids: list[int] = field(
        default_factory=list
    )
    special_instructions: list[str] = field(
        default_factory=list
    )
    access_instructions: str = ""
    reschedule_history: list[date] = field(
        default_factory=list 
    )
    customer_name: str = ""
    district: str = ""
    area_sqm: int = 0
    cleanings_per_month: int | None = None

    customer_feedback: list[str] = field(
        default_factory=list
    )

    employee_notes: list[str] = field(
    default_factory=list
    )
    

@dataclass
class CleaningVisit:
    id: int
    site_id: int
    date: date
    start_time: time
    duration_minutes: int
    assigned_employee_id: int | None

    def __post_init__(self):
        if self.duration_minutes <= 0:
            raise ValueError("Visit duration must be positive")

@dataclass
class TravelTime:
    from_site_id: int
    to_site_id: int
    car_minutes: int
    public_transport_minutes: int

    def __post_init__(self):
        if self.car_minutes < 0 or self.public_transport_minutes < 0:
            raise ValueError("Travel time must be non-negative")

@dataclass
class WorkShift:
    employee_id: int
    date: date
    start_time: time
    end_time: time

    def __post_init__(self):
        if self.end_time <= self.start_time:
            raise ValueError(
                "Shift end must be after shift start"
            )