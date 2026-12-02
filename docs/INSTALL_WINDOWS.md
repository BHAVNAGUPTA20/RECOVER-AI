# Installing and running RECOVER AI on Windows

## Requirements
- Windows 10 or 11, 4 GB RAM, 1 GB free disk.
- **Python 3.11, 3.12 or 3.13** from <https://www.python.org/downloads/windows/>. During setup tick **“Add python.exe to PATH”**.
- An internet connection for the first install (Python packages). Node.js is *not* required.
- A modern browser (Chrome, Edge, Firefox).

## Option A — one click
1. Unzip `RECOVER-AI-1.0.zip` to a folder without special permissions, e.g. `C:\RECOVER-AI`.
2. Double-click **`start_windows.bat`**.
   - First run: creates `venv\`, installs `requirements.txt`, applies database migrations, generates synthetic demo data and opens the browser.
   - Later runs start in a few seconds.
3. Sign in with a demo account (password `Recover@Demo2026`). Keep the black console window open while using the app; close it to stop the server.

## Option B — PowerShell
```powershell
cd C:\RECOVER-AI
python -m venv venv
.\venv\Scripts\Activate.ps1          # if blocked: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
pip install -r requirements.txt
python app.py                         # http://127.0.0.1:8000
```

Useful options:

| Command | Effect |
|---|---|
| `python app.py --port 8080` | Use another port |
| `python app.py --no-browser` | Do not open a browser |
| `python app.py --reset-demo` | Delete the local demo database and re-seed (refreshes demo timestamps) |
| `python app.py --migrate-only` | Apply database migrations and exit |
| `python app.py --import-legacy path\to\recover_ai_demo.sqlite3` | Import a v0.4 prototype database (read-only) |

## Where data lives
- `instance\recover_ai.sqlite3` — local demo database (SQLite).
- `instance\field.key` — automatically generated local encryption key for identifying fields. **Deleting it makes encrypted fields in the existing database unreadable**; use `--reset-demo` instead.
- Your v0.4 file `recover_ai_demo.sqlite3` is never modified.

## Running the tests (optional)
```powershell
pip install -r requirements-dev.txt
python -m pytest                                  # backend: 52 tests
python -m playwright install chromium
python -m pytest -m e2e tests\e2e                 # browser workflow tests: 6 tests
```

## Troubleshooting

| Symptom | Fix |
|---|---|
| `'python' is not recognized` | Reinstall Python with “Add to PATH”, or use `py -3` instead of `python`. |
| `Activate.ps1 cannot be loaded` | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, or use `start_windows.bat`. |
| Port 8000 in use | `python app.py --port 8080`. |
| Everything shows “overdue” | Demo timestamps are relative to seeding time — run `reset_demo_windows.bat`. |
| Signed out unexpectedly | Sessions end after 30 minutes of inactivity (configurable in `.env`). |
| Fonts look plain | The UI loads web fonts from Google Fonts; offline it falls back to system fonts. |
| `Account temporarily locked` | Five failed sign-ins lock an account for 15 minutes. |

## Configuration
Copy `.env.example` to `.env` to change settings (session timeout, optional LLM provider, ABDM mode, PostgreSQL URL). Never put real credentials into files you share.
