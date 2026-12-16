# HydroSight Reflex web app

An Apple-inspired ("Bento") web front end for HydroSight, built with [Reflex](https://reflex.dev).
It lives in `reflex_ui/` and reuses the existing `src/` backend without changing it.
`cli_app.py` and `streamlit_app.py` keep working exactly as before.

| Light | Dark |
|-------|------|
| ![Overview](screenshots/overview.png) | ![Overview dark](screenshots/overview-dark.png) |
| ![Analytics](screenshots/analytics.png) | ![Records](screenshots/records.png) |

## How it fits the architecture

```mermaid
flowchart LR
    Browser -->|events| STATE["reflex_ui/state.py<br/>AppState (rx.State)"]
    STATE --> SVC["reflex_ui/services.py<br/>pure Python bridge"]
    SVC --> DB["src/database.py"] --> VAL["src/validators.py"]
    SVC --> ANA["src/analytics.py"]
    SVC --> REP["src/reports.py"]
    DB --> SQL[("data/hydrosight.db")]
    REP --> EXP[/"exports/"/]
```

* `services.py` has no Reflex code, so it is unit-tested with pytest (`tests/test_reflex_ui.py`).
* `state.py` only calls those functions, inside `try-except` blocks, and shows the outcome with `rx.toast`.
* Validation messages come straight from `src/validators.py` (for example *"pH must be at most 14.0"*).

## Run it locally (Windows, VS Code)

Reflex builds its web page with **Node.js 22.22 or newer**. Install it once (then restart VS Code):

```powershell
winget install OpenJS.NodeJS.LTS
node --version   # should print v22.22 or higher
```

Open a terminal in the `HydroSight` folder (the one with `rxconfig.py`):

```powershell
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
reflex run
```

The first run downloads the JavaScript build tools (Bun and Node packages) and can take a few minutes.
When it prints `App running at: http://localhost:3000/`, open that link.

* Stop the server with **Ctrl + C**.
* The database is created and seeded automatically if `data/hydrosight.db` does not exist.
* To use a different database file: `$env:HYDROSIGHT_DB="data\other.db"; reflex run`.

### Troubleshooting

| Problem | Fix |
|---------|-----|
| `reflex` is not recognised | Run `pip install -r requirements.txt` with the virtual environment active (`.venv\Scripts\Activate.ps1`). |
| `Reflex requires node version 22.22.0 or higher` | Install Node.js LTS (see above), close and reopen VS Code, then run `reflex run` again. |
| `REFLEX_SECRET_KEY is not set` warning | Harmless for local use: browser sessions just reset when the server restarts. |
| Port 3000 or 8000 already in use | `reflex run --frontend-port 3001 --backend-port 8001` |
| Strange build errors after upgrading | Delete the generated `.web` folder and run `reflex run` again. |
| PowerShell blocks `Activate.ps1` | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, then try again. |

## Deploy free on Render (recommended)

Reflex Cloud's Free plan does not allow hosting apps, so HydroSight ships a `Dockerfile` and a
`render.yaml` Blueprint for [Render](https://render.com)'s free tier.

How it works: the Docker build compiles the Reflex frontend once, then the container serves the
frontend and backend from one small Uvicorn process on `$PORT` (about 85 MB of RAM, well under the
free 512 MB limit).

1. Commit and push `Dockerfile`, `.dockerignore` and `render.yaml` to GitHub.
2. Sign up at [render.com](https://render.com) with your GitHub account and allow it to see the HydroSpark repo.
3. In the Render dashboard click **New → Blueprint**, pick the HydroSpark repo and branch **Main**, then **Apply**.
   Render reads `render.yaml`, creates a free web service called `hydrosight` and generates `REFLEX_SECRET_KEY`.
4. The first build takes about 5–10 minutes. Your app is then live at `https://hydrosight-xxxx.onrender.com`.

Every push to Main redeploys automatically. Free services sleep after 15 minutes without visitors, so the
first visit after a break takes about a minute to wake up; open the link a minute before your demo.
The SQLite database is rebuilt from the demo data on each deploy or restart.

## Deploy to Reflex Cloud (needs a paid Reflex plan)

You need your own Reflex account, so these steps are done on your computer.

1. Make sure the app runs locally with `reflex run` (above).
2. Log in (opens the browser, sign in with GitHub or Google):
   ```powershell
   reflex login
   ```
3. Deploy from the project folder:
   ```powershell
   reflex deploy --app-name hydrosight
   ```
   Then pick a region close to Malaysia if asked (`reflex cloud regions` lists them).
4. When it finishes it prints the live URL (something like `https://hydrosight-xxxx.reflex.run`).
   Open the Reflex Cloud dashboard to see logs and redeploy later with the same `reflex deploy` command.

Notes:

* Reflex Cloud installs packages from `requirements.txt`, which already lists `reflex`.
* The SQLite file on the cloud server is temporary: each redeploy starts from the seeded demo data.
  That is fine for a demo; changes you make on the live site are not permanent.
* Reference: [Reflex deploy quick start](https://reflex.dev/docs/hosting/deploy-quick-start/) and
  [hosting CLI commands](https://reflex.dev/docs/hosting/hosting-cli-commands).
