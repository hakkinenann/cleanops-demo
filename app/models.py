"""Core data models for cleaning operations and schedule optimization.

Defines employees, customer sites, cleaning visits, work shifts
and travel times used throughout the application.
"""

from dataclasses import dataclass, field
from datetime import date, time
from enum import Enum


class TransportMode(str, Enum):
    CAR = "car"
    PUBLIC_TRANSPORT = "public_transport"


@dataclass
class Employee:
    """Represent an employee's working hours, availability and capabilities."""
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
    """Represent a customer site and its cleaning requirements.

    Stores employee familiarity, cleaning instructions,
    customer feedback and rescheduling history.
    """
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
    """Represent a cleaning appointment with a fixed date and start time.

    An employee ID of None indicates an uncovered visit.
    """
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
    """Represent estimated travel times between two sites by transport mode."""
    from_site_id: int
    to_site_id: int
    car_minutes: int
    public_transport_minutes: int

    def __post_init__(self):
        if self.car_minutes < 0 or self.public_transport_minutes < 0:
            raise ValueError("Travel time must be non-negative")


@dataclass
class WorkShift:
    """Represent an employee's scheduled working hours for a specific date."""
    employee_id: int
    date: date
    start_time: time
    end_time: time

    def __post_init__(self):
        if self.end_time <= self.start_time:
            raise ValueError(
                "Shift end must be after shift start"
            )