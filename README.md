
# CleanOps Demo

A browser-based daily operations and absence management demo for home cleaning services.

CleanOps helps supervisors respond to unexpected employee absences by generating optimized cleaning schedules while prioritizing customer satisfaction, operational feasibility and service continuity.

**Want to try the demo?** See the [Quick Start Guide](QUICKSTART.md) for installation and testing instructions.

## Live Demo

https://cleanops-demo.onrender.com/

No login credentials are required.

The application is hosted on Render's free tier.
The initial loading time may be longer after
a period of inactivity.

## Background

Unexpected employee absences can create significant challenges in cleaning operations, especially when reported shortly before the working day begins.

Finding a replacement involves more than identifying an available employee. Supervisors must consider working hours, travel times, customer-specific requirements, employee familiarity and previous appointment rescheduling.

CleanOps demonstrates how this decision-making process can be supported through automation while keeping the supervisor in control.

## Key Features

- Interactive daily schedule with five days of fictional demo data.
- Employee shifts, cleaning visits, travel times and lunch breaks.
- Single and multiple employee absence reporting.
- Automatic schedule optimization.
- Comparison between the current and proposed schedules.
- Explanations for proposed assignment changes.
- Identification of visits that cannot be covered.
- Supervisor approval or rejection of proposed changes.
- Customer-specific cleaning instructions, feedback and employee notes.
- Independent browser sessions.
- Reset functionality for testing different scenarios.

The user interface is in Finnish.

## How It Works

1. The supervisor selects a working day.
2. One or more employees are marked as absent.
3. The backend generates an optimized schedule proposal.
4. The supervisor reviews the proposed assignments and their explanations.
5. The supervisor accepts or rejects the proposal.
6. Uncovered visits are identified for customer contact and further action.

The application does not automatically apply proposed changes.

## Schedule Optimization

The optimization engine uses Google OR-Tools CP-SAT.

### Hard Constraints

Every proposed assignment must satisfy the following requirements:

- Absent employees cannot receive cleaning assignments.
- Employees must have a scheduled shift on the selected day.
- Cleaning visits must fit within employee working hours.
- Each visit can be assigned to at most one employee.
- Assigned visits must not overlap.
- Sufficient travel time must be available between visits.
- Employees must meet the eligibility requirements of complex customer sites.
- A 30-minute lunch break must fit between visits when an employee has multiple assignments.

Cleaning appointment times and employee working hours remain unchanged.

### Optimization Priorities

The optimization objectives are applied sequentially in strict priority order:

1. Maximize the number of covered cleaning visits.
2. Prioritize customers whose appointments have been rescheduled within the previous 30 days.
3. Preserve existing employee assignments where possible.
4. Prefer employees who are already familiar with the customer site.
5. Preserve floater capacity for additional unexpected situations.
6. Minimize travel time between consecutive visits.

Each objective is optimized before proceeding to the next objective. Lower-priority improvements cannot compromise previously achieved higher-priority objectives.

This approach prioritizes customer satisfaction and service continuity over travel efficiency alone.

## Technology Stack

| Component | Technology |
|---|---|
| Backend | Python 3.12 |
| REST API | FastAPI |
| Optimization | Google OR-Tools CP-SAT |
| Frontend | HTML, CSS, JavaScript |
| Data models | Python dataclasses |
| API validation | Pydantic |
| Testing | pytest |
| Application server | Uvicorn |
| Version control | Git and GitHub |

## Project Structure

```text
cleanops-demo/
├── app/
│   ├── __init__.py
│   ├── main.py
│   ├── models.py
│   ├── optimizer.py
│   ├── scheduling_service.py
│   ├── scenario_data.py
│   ├── demo_data.py
│   └── timeline.py
├── static/
│   ├── index.html
│   ├── app.js
│   └── styles.css
├── tests/
│   ├── test_api.py
│   ├── test_optimizer.py
│   ├── test_scenario_data.py
│   ├── test_scheduling_service.py
│   └── test_timeline.py
├── .gitignore
├── requirements.txt
├── requirements-dev.txt
└── README.md
```

### Main Components

- `main.py` — API endpoints, session management and application state.
- `models.py` — Core domain models and basic data validation.
- `optimizer.py` — Scheduling constraints and optimization objectives.
- `scheduling_service.py` — Schedule proposal generation, explanations and acceptance.
- `scenario_data.py` — Reproducible fictional data for the interactive demo.
- `demo_data.py` — Small fixed dataset for automated testing.
- `timeline.py` — Travel and lunch break visualization data.
- `static/` — Browser-based user interface.
- `tests/` — Automated tests for backend functionality.

## Running Locally

### Prerequisites

- Python 3.12
- Git

Clone or download the repository and open a terminal in the project directory.

### 1. Create a virtual environment

```bash
python -m venv .venv
```

Activate the virtual environment.

Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

Linux or macOS:

```bash
source .venv/bin/activate
```

### 2. Install dependencies

```bash
python -m pip install -r requirements.txt
```

### 3. Start the application

```bash
python -m uvicorn app.main:app
```

Open the application in your browser:

http://127.0.0.1:8000

No login credentials or API keys are required.

Interactive API documentation is available at:

http://127.0.0.1:8000/docs

## Suggested Demo Scenarios

The following scenarios demonstrate different scheduling challenges.

Reset the selected day before testing each scenario.

| Date | Absent employee | Scenario |
|---|---|---|
| December 1, 2026 | Emma | Replacement of an absent employee |
| December 1, 2026 | Maria | Reassignment involving changes to existing assignments |
| December 4, 2026 | Emma | Limited replacement capacity and an uncovered visit |

Try comparing the original and proposed schedules before accepting or rejecting a proposal.

Multiple employee absences can also be selected simultaneously.

## Testing

The project includes 92 automated tests covering:

- Employee eligibility and working hours.
- Travel time calculations.
- Overlapping visits.
- Lunch break constraints.
- Optimization priorities.
- Schedule proposal generation and acceptance.
- Fictional scenario data.
- Timeline block generation.
- API endpoints and session isolation.

Install development dependencies:

```bash
python -m pip install -r requirements-dev.txt
```

Run the test suite:

```bash
python -m pytest -q
```

The browser interface has also been manually tested, including proposal generation, schedule comparison, acceptance, rejection and reset functionality.

## Design Decisions

### Human-in-the-loop automation

The application generates recommendations rather than making operational decisions automatically.

The supervisor remains responsible for reviewing and accepting schedule changes.

### Customer-centric scheduling

Previously rescheduled appointments and employee familiarity are considered to reduce repeated inconvenience to customers and maintain cleaning quality.

### Service continuity

Customer-specific instructions, feedback and employee notes are available when reviewing cleaning assignments. This helps supervisors and replacement employees understand the requirements of unfamiliar customer sites.

### Reproducible demo data

A fixed random seed ensures that the same initial demo scenarios are available across application restarts.

### Separation of responsibilities

The optimization engine, scheduling service, API and frontend are separated to improve maintainability and testability.

## Scope and Limitations

This application is a proof of concept rather than a production-ready workforce management system.

Current simplifications include:

- All employee and customer records are fictional.
- Travel times are simplified estimates based on district and transport mode.
- Travel to the first customer site and from the final site is not modeled.
- Key collection and equipment preparation are not included in scheduling.
- Cleaning appointment times and employee shifts cannot be changed.
- Each cleaning visit requires one employee.
- Lunch breaks are modeled between visits rather than through a complete working-time management system.
- Application state is stored in memory and is lost when the server restarts.
- No authentication, persistent database or external company integrations are included.
- Proposal explanations describe relevant assignment characteristics and constraints rather than providing a complete explanation of every optimization decision.

## Potential Future Development

- Manual schedule editing.
- Alternative appointment time suggestions.
- Customer notifications and appointment confirmation.
- Integration with routing and travel time services.
- Persistent database and user authentication.
- Support for cleaning teams and paired assignments.
- Customer feedback and employee note management.
- Integration with existing workforce management systems.
- More comprehensive working-time and break management.
- Performance testing with larger scheduling datasets.

## Data and Privacy

The demo operates independently of real company systems.

It does not contain real customer or employee data, confidential company information or connections to production systems.

## Project Context

Developed as a recruitment assignment for a Software Developer Trainee position focused on automation and integrations.

The project combines software development, constraint optimization and practical understanding of cleaning operations.
