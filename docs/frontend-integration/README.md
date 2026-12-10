# LeadFlow AI Frontend Integration Guide

## Project overview

LeadFlow AI is a FastAPI/Supabase backend for organization-scoped lead management, deterministic ICP qualification, optional Gemini AI analysis, and a human-approved follow-up draft workflow.

## Technology stack

- Python and FastAPI
- Supabase Auth with JWT bearer tokens
- Supabase PostgreSQL with Row Level Security (RLS)
- Pydantic/Pydantic Settings
- Supabase Python SDK
- Optional Google Gemini integration

## Architecture

FastAPI routers call application services. Services enforce RBAC and organization/lead visibility before using:

- A user-context Supabase client for authenticated reads.
- A server-only service-role Supabase client for protected writes.

The frontend must never receive or use the service-role key.

## Active modules

| Module | Backend support |
|---|---|
| Authentication | Register, login, logout, refresh, current user |
| Organization/user context | Supplied through authenticated `users` profile; no dedicated organization or user-management APIs |
| Lead management | Create, duplicate check, list/filter/search, get, update, delete |
| Deterministic ICP scoring | Recalculate and retrieve score/analysis history |
| AI lead analysis | Gemini analysis with database and activity history |
| Follow-ups | Generate, list, get, edit, approve, reject, send/simulate, schedule, and stats |
| Activity timeline | Activity rows are written internally; no activity retrieval endpoint |
| Analytics/dashboard | Only follow-up stats exist; no general dashboard or analytics endpoints |
| Team management | Not implemented |
| Settings | Not implemented |

## Excluded/legacy modules

Lead assignment/routing is not an active API feature. Legacy `assignments` schema and assignment-related migrations exist, but no assignment router or endpoint is registered.

## Documentation index

1. [API endpoint reference](./API_ENDPOINTS.md)
2. [Authentication and RBAC](./AUTHENTICATION_AND_RBAC.md)
3. [Database schema](./DATABASE_SCHEMA.md)
4. [Business workflows](./BUSINESS_WORKFLOWS.md)
5. [Response schemas](./RESPONSE_SCHEMAS.md)
6. [Frontend integration guide](./FRONTEND_INTEGRATION_GUIDE.md)
7. [Frontend page mapping](./FRONTEND_PAGE_MAPPING.md)
8. [Error handling](./ERROR_HANDLING.md)
9. [Postman reference](./POSTMAN_REFERENCE.md)
10. [Implementation gaps](./IMPLEMENTATION_GAPS.md)

## Recommended frontend sequence

1. Implement login/register and token storage.
2. Load `/api/v1/auth/me` and derive organization/role context.
3. Implement lead list/detail/create/update/delete.
4. Implement scoring and analysis.
5. Implement follow-up generation, approval, scheduling, and sending.
6. Use follow-up stats only where a supported dashboard metric is needed.

Do not build team, settings, pipeline, activity, or analytics pages that imply unsupported backend APIs.

## Local development

```powershell
py -3.12 -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python run.py
```

Alternative FastAPI development server:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:create_app --factory --reload
```

## URLs

- Base API URL: backend origin plus no prefix, for example `http://127.0.0.1:8000`
- Health: `GET /health`
- Swagger UI: `GET /docs`
- OpenAPI JSON: `GET /openapi.json`
- API routes begin with `/api/v1`

## Important integration notes

- Send `Authorization: Bearer <access_token>` except on register and login; refresh has no bearer header because it receives a refresh token in JSON.
- Logout requires the access token in the Authorization header.
- Organization ID is derived from the trusted backend user profile. Do not send organization IDs to authorize operations.
- Sales rep/agent users can create and read only leads assigned to themselves.
- `LeadResponse` accepts extra database fields, but the documented fields are the stable Pydantic contract.
- Gemini may be unavailable; follow-up generation and sending can then use simulated behavior.
- A lead cannot be deleted by owner/admin-only RBAC, and it is not an application route for sales roles.

