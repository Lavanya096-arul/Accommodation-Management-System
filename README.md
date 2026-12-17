# Habitoria — Staff Accommodation Management System

Habitoria helps a company manage staff accommodation from property setup through resident stays, maintenance, and monthly charges. It includes separate staff and resident experiences, a REST API, and optional AI helpers that still work without a paid API key.

## Live demo

- App: <https://habitoria-web-lavanya096-arul.onrender.com>
- API documentation: <https://habitoria-api-lavanya096-arul.onrender.com/docs>
- API health: <https://habitoria-api-lavanya096-arul.onrender.com/api/health>

The free web service can spin down while idle, so its first request may take about 50 seconds to respond. The free PostgreSQL database expires after 30 days; see [Render's free instance limits](https://render.com/docs/free).

## Deploy on Render

The `render.yaml` Blueprint defines the frontend, API, and PostgreSQL database. In Render, choose **New → Blueprint**, connect this GitHub repository, and deploy the Blueprint. Render will ask you to set the three demo passwords; choose them and keep them private. The app seeds sample data when the new database starts.

This free demo setup has platform limits: Render may spin down the web services when idle, and the free PostgreSQL database expires after 30 days. See [Render free instance limits](https://render.com/docs/free).

The frontend loads Tailwind CSS and Chart.js from public CDNs, so the browser needs internet access while using the app.

## Run the app with Docker Compose

This is the recommended reviewer setup. You need Git, Docker Desktop (Windows or Mac) or Docker Engine with the Compose plugin (Linux), and an internet connection for the first build to download images and Python packages. No Python or Node installation is needed on the host.

From the repository root:

1. Create your private environment file:

   ```bash
   cp .env.example .env
   ```

   On Windows PowerShell:

   ```powershell
   Copy-Item .env.example .env
   ```

2. Open `.env` and set these five values before starting:

   - `POSTGRES_PASSWORD`: a strong URL-safe database password (avoid `@`, `:`, `/`, and `%`).
   - `JWT_SECRET`: a random secret, at least 32 characters. Generate it with a password manager or secure random generator and paste it into `.env`.
   - `DEMO_ADMIN_PASSWORD`: a strong password you choose for the demo admin account.
   - `DEMO_MANAGER_PASSWORD`: a strong password you choose for the demo manager account.
   - `DEMO_RESIDENT_PASSWORD`: a strong password you choose for both demo resident accounts.

   These values are intentionally blank in `.env.example`; Compose will stop with a clear error if a required value is missing. `.env` is ignored by Git and must stay private.

3. Build and start the database, API, and web app:

   ```bash
   docker compose up --build
   ```

   The first start creates the PostgreSQL schema and sample records automatically. Wait for the database health check to pass and for the backend and frontend containers to start.

4. Open the app and API documentation:

   - Web app: <http://localhost:3000>
   - API health: <http://localhost:8000/api/health>
   - Interactive API docs: <http://localhost:8000/docs>

### Reviewer accounts

Use these seeded email addresses with the passwords you entered in `.env`:

| Role | Email | Password variable |
|---|---|---|
| Admin | `admin@accom.com` | `DEMO_ADMIN_PASSWORD` |
| Accommodation Manager | `manager@accom.com` | `DEMO_MANAGER_PASSWORD` |
| Resident — Omar Hassan | `omar.hassan@company.com` | `DEMO_RESIDENT_PASSWORD` |
| Resident — Priya Nair | `priya.nair@company.com` | `DEMO_RESIDENT_PASSWORD` |

The login page can fill the demo email addresses; enter the matching password from your private `.env` file.

For the live Render app, there are no public default passwords. The deployment uses private environment variables; share the live demo passwords with reviewers separately, not in this repository.

To stop the app, press `Ctrl+C` in the Compose terminal. `docker compose down` also stops and removes the containers while preserving the database volume. The sample database is seeded only when the database is empty; existing data and passwords are not overwritten. To recreate a clean sample database, `docker compose down -v` removes the stored database volume and all its data.

## What the project includes

- **Property management:** `Building → Floor → Room → Bed`, capacity, room type, amenities, rent, statuses, and building/room gender policies.
- **Resident records:** Employee details, department, nationality, gender, shift, worksite preference, contract dates, visa and ID expiry dates.
- **Allocation and handover:** Date-aware bed assignments, check-in, check-out, transfers, key records, and furniture condition checklists.
- **Vacancy search:** Filters by building, room type, resident gender policy, and date availability.
- **Maintenance:** Resident and QR-created requests, technician assignment, priority, status tracking, and resolution notes.
- **Billing:** Monthly rent or payroll deduction charges, daily proration for partial months and transfers, and resident statements.
- **Dashboard:** Occupancy by building, vacant and maintenance beds, upcoming check-outs, open tickets, and document expiry alerts.
- **Resident portal:** Mobile-friendly room details, handovers, maintenance requests, and statements.
- **Room QR codes:** From **Properties**, open a room's QR code and download its PNG. Scanning it opens the mobile maintenance form for that room. On Render, the QR link points to the live app; the first request may take longer if the free service has been idle.
- **Other bonus features:** Excel resident import/template, document expiry alerts, and three-month occupancy forecast.

## AI features

The system runs without a Gemini key:

- **Bed recommendations** apply hard availability and gender-policy filters, then rank beds using department, shift, and worksite preferences.
- **Natural-language search** has a deterministic offline parser for queries such as “free beds in Building B for 3 people from the same team”.
- **Occupancy forecast** uses current allocations, contract end dates, and hiring plans.

Setting `GEMINI_API_KEY` enables optional Gemini text extraction and summaries. The core app and offline search/recommendation paths do not require a paid key.

## Languages and technologies

- **Languages:** Python, JavaScript (ES modules), HTML, CSS, and SQL.
- **Backend:** FastAPI, Pydantic, SQLAlchemy, and PostgreSQL.
- **Frontend:** Responsive single-page app served by Nginx.
- **Run and CI:** Docker Compose, Render Blueprint, GitHub Actions, and pytest.
## Architecture and data

- `frontend/` is a responsive JavaScript single-page app served by Nginx. Nginx proxies `/api/` requests to FastAPI.
- `backend/` contains the FastAPI REST API, SQLAlchemy models, validation schemas, routers, business services, sample-data seeding, and tests.
- Docker Compose runs PostgreSQL, the backend, and the frontend as separate services.
- SQLAlchemy models in `backend/app/models.py` define the relational schema and relationships. On startup, `Base.metadata.create_all()` creates missing tables, then the seed service adds sample records to an empty database. This project currently uses schema creation rather than versioned migrations.

```text
.
├── .env.example
├── docker-compose.yml
├── backend/
│   ├── app/
│   │   ├── routers/       # REST endpoints and access control
│   │   ├── services/      # Allocations, billing, AI, imports, QR
│   │   ├── models.py      # SQLAlchemy relational schema
│   │   ├── schemas.py     # Request/response validation
│   │   ├── seed.py        # Sample properties, residents, and activity
│   │   └── main.py        # App startup, schema initialization, API setup
│   ├── tests/             # Backend unit and API tests
│   ├── Dockerfile
│   └── requirements.txt
└── frontend/
    ├── src/pages/         # Staff pages and resident portal
    ├── src/components/    # Shared layout and UI components
    ├── nginx.conf         # Static app and API proxy
    └── Dockerfile
```

## Authentication and API

Passwords are stored as bcrypt hashes. The API issues signed bearer tokens and checks roles on protected endpoints. Admins and accommodation managers can manage operations; residents can access their own profile, allocation, statements, and requests. Public signup creates an unlinked account. After verifying the employee, staff can create the resident record with the same email to link that existing account, or provision a new login from the Residents page.

The API is REST-based and uses Pydantic validation. It returns standard HTTP status codes (including `401`, `403`, `404`, `409`, and `422`) and a consistent JSON error body. OpenAPI documentation is available at `/docs` when the app is running.

Key server-side rules include:

- Overlapping allocations on one bed are rejected; PostgreSQL bed-row locks serialize competing allocation and transfer requests.
- Building and room gender policies are checked on allocation and transfer.
- Beds and rooms under maintenance cannot be allocated.
- Invalid check-in/check-out and allocation date ranges are rejected.
- Monthly charges are prorated by the number of occupied days in the billing month.

## Run the tests

The backend test suite covers authentication and role checks, allocation rules and transfers, billing proration, maintenance, dashboard data, AI fallbacks, QR, document alerts, and Excel import. From the repository root:

```bash
cd backend
python -m pytest
```

The tests use temporary SQLite databases. Install backend dependencies first if they are not already installed:

```bash
python -m pip install -r requirements.txt
```

GitHub Actions runs the backend suite for pushes to `main`/`master` and pull requests.

## Environment variables

`.env.example` lists the application’s environment variables. Docker Compose requires the database password, JWT signing secret, and three demo seed passwords. Gemini and SMTP settings are optional.

| Variable(s) | Purpose | Required? |
|---|---|---|
| `APP_NAME`, `APP_ENV`, `LOG_LEVEL` | App metadata and runtime mode | No |
| `DATABASE_URL` | Local database URL; Compose supplies PostgreSQL automatically | Local only |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | Compose PostgreSQL credentials and database name | Password required by Compose |
| `JWT_SECRET`, `JWT_ALGORITHM`, `JWT_EXPIRE_MINUTES` | Token signing and expiry | Secret required |
| `DEMO_ADMIN_PASSWORD`, `DEMO_MANAGER_PASSWORD`, `DEMO_RESIDENT_PASSWORD` | Passwords used when seeding demo accounts into an empty database | Required for initial seed |
| `CORS_ORIGINS` | Allowed frontend origins | No; defaults to local app origins |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Optional Gemini enhancement | No |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL` | Optional email delivery for password resets | No; local development can use simulated reset flow |
| `PUBLIC_APP_URL` | Base URL embedded in room QR codes | No |

## Notes for existing databases

The app does not replace existing user passwords when it starts. If you are using an old SQLite database or an existing Compose volume from an earlier version, back it up and rotate the account passwords using the Admin **Users & Techs** password controls before exposing it. The passwords you set in `.env` are only used when the seed creates accounts in an empty database.

The frontend loads Tailwind CSS, Chart.js, and fonts from CDNs, so those visual resources need internet access in the reviewer’s browser. Gemini itself remains optional.
