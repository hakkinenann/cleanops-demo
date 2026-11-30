from pathlib import Path
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from dataclasses import replace
from datetime import date, timedelta
from threading import RLock
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from app.scenario_data import (
    DEMO_START_DATE,
    employees,
    sites,
    travel_times,
    get_daily_employees,
    get_daily_visits
)

from app.scheduling_service import (
    create_schedule_proposal,
    apply_schedule_proposal
)


app = FastAPI(
    title="CleanOps Demo",
    description="Daily cleaning operations and absence management",
    version="0.1.0"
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

daily_states = {}
pending_proposals = {}

state_lock = RLock()


class ProposalRequest(BaseModel):
    date: date
    absent_employee_ids: list[int]


class ResetRequest(BaseModel):
    date: date


def validate_date(selected_date: date) -> None:

    if selected_date not in DEMO_DATES:
        raise HTTPException(
            status_code=404,
            detail="Date is outside the demo period."
        )


def get_daily_state(selected_date: date) -> dict:

    validate_date(selected_date)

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


def clear_daily_proposals(selected_date: date) -> None:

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

    return {
        "dates": DEMO_DATES
    }


@app.get("/api/schedule")
def get_schedule(selected_date: date):

    with state_lock:

        state = get_daily_state(selected_date)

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
def generate_proposal(request: ProposalRequest):

    with state_lock:

        state = get_daily_state(request.date)

        daily_employees = get_daily_employees(
            request.date
        )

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

        clear_daily_proposals(request.date)

        proposal_id = str(uuid4())

        pending_proposals[proposal_id] = {
            "date": request.date,
            "revision": state["revision"],
            "proposal": proposal
        }

        return {
            "proposal_id": proposal_id,
            "date": request.date,
            "proposal": proposal
        }


@app.post("/api/proposals/{proposal_id}/accept")
def accept_proposal(proposal_id: str):

    with state_lock:

        entry = pending_proposals.get(proposal_id)

        if entry is None:
            raise HTTPException(
                status_code=404,
                detail="Proposal not found or expired."
            )

        selected_date = entry["date"]

        state = get_daily_state(selected_date)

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

        clear_daily_proposals(selected_date)

        return {
            "status": "accepted",
            "date": selected_date,
            "revision": state["revision"]
        }


@app.post("/api/reset")
def reset_schedule(request: ResetRequest):

    with state_lock:

        state = get_daily_state(request.date)

        daily_states[request.date] = {
            "visits": [
                replace(visit)
                for visit in get_daily_visits(request.date)
            ],
            "absent_employee_ids": [],
            "revision": state["revision"] + 1
        }

        clear_daily_proposals(request.date)

        return {
            "status": "reset",
            "date": request.date
        }