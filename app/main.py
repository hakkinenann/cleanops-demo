"""FastAPI application for daily cleaning operations management.

Provides API endpoints for viewing schedules, reporting absences,
generating schedule proposals and accepting or rejecting changes.

Each browser session has independent in-memory demo state.
No external systems or persistent databases are used.
"""

from pathlib import Path
from dataclasses import replace
from datetime import date, timedelta
from threading import RLock
from uuid import uuid4
from time import monotonic

from fastapi import FastAPI, HTTPException, Request, Depends
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.timeline import build_timeline_blocks
from app.scenario_data import (
    DEMO_START_DATE,
    employees,
    sites,
    travel_times,
    get_daily_employees,
    get_daily_visits,
)
from app.scheduling_service import (
    create_schedule_proposal,
    apply_schedule_proposal,
)


app = FastAPI(
    title="CleanOps Demo",
    description="Daily cleaning operations and absence management",
    version="0.2.0"
)

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

app.mount(
    "/static",
    StaticFiles(directory=STATIC_DIR),
    name="static"
)


DEMO_DATES = [
    DEMO_START_DATE + timedelta(days=i)
    for i in range(5)
]

sites_by_id = {
    site.id: site
    for site in sites
}

# Session state is stored in memory and expires after
# 24 hours of inactivity.
SESSION_COOKIE = "cleanops_session"
SESSION_LIFETIME = 24 * 60 * 60

sessions = {}

# Protect shared in-memory state from concurrent access.
state_lock = RLock()


class ProposalRequest(BaseModel):
    date: date
    absent_employee_ids: list[int]


class ResetRequest(BaseModel):
    date: date


def remove_expired_sessions() -> None:
    """Remove sessions that have exceeded the inactivity limit."""

    now = monotonic()

    expired_ids = [
        session_id
        for session_id, session in sessions.items()
        if now - session["last_access"] > SESSION_LIFETIME
    ]

    for session_id in expired_ids:
        del sessions[session_id]


@app.middleware("http")
async def session_middleware(request: Request, call_next):
    """Maintain independent demo state for each browser session.

    API requests reuse an existing session or create a new one.
    Session identifiers are stored in HTTP-only cookies.

    Static files do not require session management.
    """

    if not request.url.path.startswith("/api/"):
        return await call_next(request)

    with state_lock:

        remove_expired_sessions()

        session_id = request.cookies.get(SESSION_COOKIE)

        if session_id not in sessions:

            session_id = str(uuid4())

            sessions[session_id] = {
                "daily_states": {},
                "pending_proposals": {},
                "last_access": monotonic()
            }

        session = sessions[session_id]
        session["last_access"] = monotonic()

        request.state.demo_session = session

    response = await call_next(request)

    response.set_cookie(
        key=SESSION_COOKIE,
        value=session_id,
        max_age=SESSION_LIFETIME,
        httponly=True,
        samesite="lax",
        secure=request.url.scheme == "https"
    )

    # Prevent caching of session-specific API responses.
    response.headers["Cache-Control"] = "no-store"

    return response


def get_session(request: Request) -> dict:

    return request.state.demo_session


def validate_date(selected_date: date) -> None:

    if selected_date not in DEMO_DATES:
        raise HTTPException(
            status_code=404,
            detail="Date is outside the demo period."
        )


def get_daily_state(
    session: dict,
    selected_date: date
) -> dict:
    """Retrieve or initialize the schedule state for a selected date.

    Each session receives its own copies of the original demo visits,
    allowing schedule changes without affecting other sessions.
    """

    validate_date(selected_date)

    daily_states = session["daily_states"]

    if selected_date not in daily_states:

        daily_states[selected_date] = {
            "visits": [
                replace(visit)
                for visit in get_daily_visits(selected_date)
            ],
            "absent_employee_ids": [],
            "revision": 0
        }

    return daily_states[selected_date]


def clear_daily_proposals(
    session: dict,
    selected_date: date
) -> None:
    """Remove all pending proposals for the selected date."""

    pending_proposals = session["pending_proposals"]

    proposal_ids = [
        proposal_id
        for proposal_id, entry in pending_proposals.items()
        if entry["date"] == selected_date
    ]

    for proposal_id in proposal_ids:
        del pending_proposals[proposal_id]


@app.get("/")
def root():

    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/dates")
def get_dates():
    """Return the available dates in the demo period."""

    return {
        "dates": DEMO_DATES
    }


@app.get("/api/schedule")
def get_schedule(
    selected_date: date,
    session: dict = Depends(get_session)
):
    """Return the current schedule for the selected date.

    Includes employee availability, cleaning visits, site details,
    travel and lunch blocks, and schedule statistics.
    """

    with state_lock:

        state = get_daily_state(session, selected_date)

        daily_employees = {
            employee.id: employee
            for employee in get_daily_employees(selected_date)
        }

        employee_data = []

        for employee in employees:

            daily_employee = daily_employees.get(employee.id)

            is_working = daily_employee is not None

            is_absent = (
                employee.id in state["absent_employee_ids"]
            )

            if not is_working:
                status = "day_off"
            elif is_absent:
                status = "absent"
            else:
                status = "available"

            employee_data.append({
                "id": employee.id,
                "name": employee.name,
                "status": status,
                "shift_start": (
                    daily_employee.shift_start
                    if is_working else None
                ),
                "shift_end": (
                    daily_employee.shift_end
                    if is_working else None
                ),
                "transport_mode": employee.transport_mode,
                "is_floater": employee.is_floater,
                "qualified_for_complex_sites": (
                    employee.qualified_for_complex_sites
                )
            })

        visit_data = [
            {
                "visit": visit,
                "site": sites_by_id[visit.site_id]
            }
            for visit in state["visits"]
        ]

        return {
            "date": selected_date,
            "revision": state["revision"],
            "employees": employee_data,
            "visits": visit_data,
            "timeline_blocks": build_timeline_blocks(
                list(daily_employees.values()),
                state["visits"],
                travel_times,
                state["absent_employee_ids"]
            ),
            "absent_employee_ids": (
                state["absent_employee_ids"]
            ),
            "total_visits": len(state["visits"]),
            "uncovered_visits": sum(
                visit.assigned_employee_id is None
                for visit in state["visits"]
            )
        }


@app.post("/api/proposals")
def generate_proposal(
    request: ProposalRequest,
    session: dict = Depends(get_session)
):
    """Generate an optimized schedule proposal for reported absences.

    Existing absences are preserved. The proposal is stored for
    review without modifying the current schedule.

    Only the latest proposal for a selected date is retained.
    """

    with state_lock:

        state = get_daily_state(session, request.date)

        daily_employees = get_daily_employees(
            request.date
        )

        # Combine previously accepted absences with newly reported ones.
        absent_ids = sorted(
            set(state["absent_employee_ids"])
            | set(request.absent_employee_ids)
        )

        if not absent_ids:
            raise HTTPException(
                status_code=400,
                detail="Select at least one absent employee."
            )

        try:

            proposal = create_schedule_proposal(
                daily_employees,
                sites,
                state["visits"],
                travel_times,
                absent_employee_ids=absent_ids
            )

        except ValueError as error:

            raise HTTPException(
                status_code=400,
                detail=str(error)
            ) from error

        clear_daily_proposals(session, request.date)

        proposal_id = str(uuid4())

        # Store the schedule revision to detect outdated proposals.
        session["pending_proposals"][proposal_id] = {
            "date": request.date,
            "revision": state["revision"],
            "proposal": proposal
        }

        return {
            "proposal_id": proposal_id,
            "date": request.date,
            "proposal": proposal,
            "timeline_blocks": build_timeline_blocks(
                daily_employees,
                apply_schedule_proposal(
                    state["visits"],
                    proposal
                ),
                travel_times,
                proposal.absent_employee_ids
    )
}


@app.post("/api/proposals/{proposal_id}/accept")
def accept_proposal(
    proposal_id: str,
    session: dict = Depends(get_session)
):
    """Accept a pending proposal and update the current schedule.

    The proposal must belong to the current session and match
    the current schedule revision.
    """

    with state_lock:

        entry = session["pending_proposals"].get(
            proposal_id
        )

        if entry is None:
            raise HTTPException(
                status_code=404,
                detail="Proposal not found or expired."
            )

        selected_date = entry["date"]

        state = get_daily_state(session, selected_date)

        # Prevent outdated proposals from overwriting newer schedules.
        if state["revision"] != entry["revision"]:

            raise HTTPException(
                status_code=409,
                detail="Schedule has changed. Generate a new proposal."
            )

        proposal = entry["proposal"]

        state["visits"] = apply_schedule_proposal(
            state["visits"],
            proposal
        )

        state["absent_employee_ids"] = list(
            proposal.absent_employee_ids
        )

        state["revision"] += 1

        clear_daily_proposals(session, selected_date)

        return {
            "status": "accepted",
            "date": selected_date,
            "revision": state["revision"]
        }


@app.delete("/api/proposals/{proposal_id}")
def reject_proposal(
    proposal_id: str,
    session: dict = Depends(get_session)
):
    """Discard a pending proposal without changing the current schedule."""

    with state_lock:

        if proposal_id not in session["pending_proposals"]:
            raise HTTPException(
                status_code=404,
                detail="Proposal not found or expired."
            )

        del session["pending_proposals"][proposal_id]

        return {
            "status": "rejected"
        }


@app.post("/api/reset")
def reset_schedule(
    request: ResetRequest,
    session: dict = Depends(get_session)
):
    """Restore the original demo schedule for the selected date.

    Clears accepted absences and pending proposals without
    affecting other dates or browser sessions.
    """

    with state_lock:

        state = get_daily_state(session, request.date)

        session["daily_states"][request.date] = {
            "visits": [
                replace(visit)
                for visit in get_daily_visits(request.date)
            ],
            "absent_employee_ids": [],
            "revision": state["revision"] + 1
        }

        clear_daily_proposals(session, request.date)

        return {
            "status": "reset",
            "date": request.date
        }