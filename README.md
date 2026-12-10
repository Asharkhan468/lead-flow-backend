# LeadFlow AI

LeadFlow AI is a professional AI-powered lead management and workflow automation backend for marketing agencies. This repository implements Modules 1-5, including organization-scoped lead
management, deterministic ICP scoring, and optional AI lead analysis.

## Technology Stack

- Python 3.12+
- Supabase PostgreSQL
- Official Supabase Python SDK
- Pydantic and Pydantic Settings
- python-dotenv
- Google Gemini SDK (`google-genai`)
- Pytest
- Python logging

## Project Structure

```text
leadflow-ai/
├── backend/
│   ├── __init__.py
│   ├── config/
│   │   ├── __init__.py
│   │   ├── settings.py
│   │   └── logging_config.py
│   ├── database/
│   │   ├── __init__.py
│   │   └── connection.py
│   ├── utils/
│   │   ├── __init__.py
│   │   └── exceptions.py
│   └── main.py
├── tests/
│   ├── __init__.py
│   ├── test_settings.py
│   ├── test_logging.py
│   ├── test_database.py
│   └── test_exceptions.py
├── .env
├── .env.example
├── .gitignore
├── requirements.txt
├── README.md
└── run.py
```

## Windows Installation

From the repository parent directory:

```powershell
cd "leadflow-ai"
py -3.12 -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

If PowerShell blocks activation scripts:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\venv\Scripts\Activate.ps1
```

## Environment Configuration

Copy the example file and replace placeholders with project-specific credentials:

```powershell
Copy-Item .env.example .env
```

Required variables:

```dotenv
APP_NAME=LeadFlow AI
APP_ENV=development
DEBUG=true
LOG_LEVEL=INFO
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_KEY=your_publishable_or_anon_key
```

Use a Supabase publishable or anon key for ordinary user-context operations. Never place a service-role key or other privileged credential in client-accessible code.
Gemini is optional for startup and deterministic scoring. Configure
`GEMINI_API_KEY` to enable AI analysis. Optional settings include
`GEMINI_MODEL`, `GEMINI_TIMEOUT_MS`, and the three
`QUALIFICATION_*_THRESHOLD` values documented in `.env.example`.

## Running the Application

With the virtual environment active and real `.env` values configured:

```powershell
python run.py
```

The FastAPI application also exposes `GET /health` as a liveness check. It
reports process availability only and does not verify Supabase connectivity.

Startup initializes logging and the Supabase SDK client. This module does not create tables or execute database queries. Importing the application does not initialize the database.

## Running Tests

```powershell
python -m pytest -v
```

The test suite uses mocked Supabase initialization and does not require live credentials or Gemini API calls.

## Security Considerations

- Never commit `.env`, API keys, passwords, tokens, or Supabase service-role keys.
- Keep privileged server secrets outside client-side code.
- Keep Supabase Row Level Security enabled and use appropriate user context for data operations.
- Settings and exceptions are designed not to log credentials or sensitive lead information.
- Logs use a consistent timestamp, level, logger name, and message format.

## Current Module Scope

Module 1 provides typed configuration, centralized logging, a lazy Supabase client factory, shared exceptions, application startup, and test coverage.

## Remaining Modules

The next planned features are assignment/routing, follow-up automation, and
analytics/reporting. The database already contains foundational tables for
these modules; their application behavior remains outside the current scope.

## Module 2 Database

Database migrations, Pydantic models, repositories, and database documentation are implemented in Module 2:

- SQL migrations: `backend/database/migrations/`
- Consolidated schema: `backend/database/schema.sql`
- Pydantic models: `backend/models/`
- Repositories: `backend/database/repositories/`
- Architecture and RLS guide: `backend/database/DATABASE_DOCUMENTATION.md`

Execute migrations in Supabase in numbered order. Never execute the demo seed in production.

## Module 3 Authentication

Module 3 adds FastAPI authentication routes, cryptographic Supabase JWT
verification, trusted public-user lookup, centralized RBAC, password validation,
and the authentication documentation.

- API documentation: `docs/module-3-authentication.md`
- Auth migration: `backend/database/migrations/006_auth_roles.sql`

Run the API locally with:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:create_app --factory --reload
```

## Module 4 Lead Management

Module 4 provides organization-scoped lead CRUD, duplicate detection,
pagination, search, filtering, activity tracking, and lead authorization.

- API documentation: `docs/module-4-lead-management.md`
- Lead migration: `backend/database/migrations/007_lead_delete_policy.sql`
- API grants migration: `backend/database/migrations/009_lead_api_grants.sql`

## Module 5: AI Lead Qualification

Module 5 adds explicit ICP evidence, deterministic scoring, historical score
storage, and optional Gemini evidence extraction and analysis. Gemini never
calculates or overwrites the official score. Lead create/update and score
recalculation work without a Gemini key.

- API documentation: `docs/module-5-ai-qualification.md`
- Migrations: `backend/database/migrations/011_ai_qualification.sql` and
  `backend/database/migrations/012_score_idempotency.sql` and
  `backend/database/migrations/013_lead_analysis_error_code_sync.sql` and
  `backend/database/migrations/014_qualification_analysis_update_grants.sql`
  and `backend/database/migrations/021_qualification_schema_reconciliation.sql`
- Database access remains under the existing organization-scoped RLS policies.
  Apply migration 021 after the numbered migrations already deployed. It is
  additive and restores qualification schema/read access without granting
  authenticated users direct score or analysis writes.
