
# CleanOps Demo – Quick Start

## Online Demo

The application can be tested directly in a browser.

Demo URL: https://cleanops-demo.onrender.com/

No login credentials are required.

## Running Locally

### Requirements

- Python 3.12
- Internet connection for installing dependencies

Download or clone the repository and open a terminal in the project directory.

### Windows (PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app
```

### Linux / macOS

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn app.main:app
```

Open the application:

http://127.0.0.1:8000

Stop the application by pressing Ctrl+C in the terminal.

## Recommended Demo Scenarios

| Date | Absent employee | Expected scenario |
|---|---|---|
| 01.12.2026 | Emma | Replacement of an absent employee |
| 01.12.2026 | Maria | Reassignment of existing cleaning visits |
| 04.12.2026 | Emma | Insufficient replacement capacity |

1. Select the recommended date.
2. Mark the employee as absent.
3. Review the generated schedule proposal.
4. Compare the original and proposed schedules.
5. Accept or reject the proposal.

Use the reset button before testing another scenario.

The user interface is in Finnish.

## Running Automated Tests (Optional)

Windows:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

Linux / macOS:

```bash
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
```

## Additional Information

See README.md for architecture, optimization logic, design decisions and known limitations.

All demo data is fictional.
