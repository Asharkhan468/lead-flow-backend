# Module 4: Lead Management

## Architecture

Module 4 uses the existing FastAPI application, Supabase Auth dependency,
Pydantic v2 models, organization-scoped repositories, and centralized lead
services.

- API routes: `backend/api/leads_routes.py`
- Request/response schemas: `backend/schemas/lead.py`
- Lead repository: `backend/database/repositories/lead_repository.py`
- Business service: `backend/services/lead_service.py`

No AI scoring or assignment automation is included.

## Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/v1/leads` | Create a lead |
| GET | `/api/v1/leads/{lead_id}` | Retrieve a lead |
| GET | `/api/v1/leads` | Search, filter, sort, and paginate leads |
| PATCH | `/api/v1/leads/{lead_id}` | Partially update a lead |
| DELETE | `/api/v1/leads/{lead_id}` | Hard-delete a lead |
| GET | `/api/v1/leads/check-duplicate` | Check an organization-scoped duplicate |

All endpoints require a bearer access token.

Example create request:

```json
{
  "full_name": "Jane Doe",
  "email": "jane@example.com",
  "phone": "+1 555 0100",
  "company_name": "Example Company",
  "website": "https://example.com",
  "industry": "Technology",
  "employee_count": 25,
  "lead_source": "website",
  "status": "new"
}
```

The organization ID is always derived from the authenticated public user
record. Request bodies cannot contain or change `organization_id`.
Score and qualification fields (`lead_score`, `priority`,
`qualification_status`, and `icp_evidence`) are system-controlled and rejected
in lead create/update requests. The qualification workflow owns those values.

## Query options

`GET /api/v1/leads` supports:

- `page` (default 1)
- `page_size` (default 20, maximum 100)
- `sort_by`
- `sort_order=asc|desc`
- `search`
- `status`
- `industry`
- `source`
- `company_name`
- `assigned_to`
- `created_from=YYYY-MM-DD`
- `created_to=YYYY-MM-DD`

Sortable fields are strictly allowlisted.

The list response is:

```json
{
  "success": true,
  "data": [],
  "pagination": {
    "page": 1,
    "page_size": 20,
    "total": 0,
    "total_pages": 0
  }
}
```

## Duplicate detection

Duplicates are detected by organization and normalized email or phone. Website
comparison is also checked. Company name is never treated as a confirmed
duplicate. Confirmed duplicates return HTTP 409 on create or conflicting update.
The check endpoint returns matching lead records only within the authenticated
organization and the caller's lead visibility. Sales users see duplicate
details only for leads assigned to them; matches on inaccessible leads are
indistinguishable from no match in the check endpoint. Create and update still
enforce organization-wide uniqueness and return the same generic conflict for
any duplicate, without identifying the existing lead.

## Authorization

- Owner/admin: full lead management, subject to the existing Module 3 policy.
- Manager: create, view, and update organization leads.
- Sales agent/sales rep: create leads and access/update only assigned leads.
  Assignment changes are denied.
- Lead deletion: owner/admin only.

`assigned_to` is validated by the existing lead foreign-key relationship and
must belong to the same active organization. Assignment writes are performed
by the backend's trusted write client only after role and membership checks.
Sales users can read only their assigned leads; organization owners, admins,
and managers can read all organization leads.

## Activity tracking

Lead creation and updates record append-only activity events in
`public.activities`. Lead deletion is not recorded because the existing
`activities` foreign key cascades on lead deletion, and no activity history
record survives a hard delete.

## Deletion behavior

The existing schema has no `deleted_at` column. Module 4 therefore uses hard
deletion and does not silently switch to soft deletion. Migration
`007_lead_delete_policy.sql` adds the owner/admin RLS delete policy and supporting
lead indexes.

## Migration

Execute `backend/database/migrations/007_lead_delete_policy.sql` manually in the
Supabase SQL Editor after review. Confirm RLS is enabled and test deletion using
two normal user JWTs without the service-role key.

Execute `backend/database/migrations/008_lead_update_rls.sql` after 007 to
replace the broad lead-update policy with role- and assignment-aware RLS. Test
updates as an owner/admin, manager, assigned sales user, and unassigned sales
user using normal access tokens.

Execute `backend/database/migrations/009_lead_api_grants.sql` after 008 as the
historical baseline. Its broad authenticated lead-write grant is superseded by
015; do not treat 009 alone as the final privilege state.

Execute `backend/database/migrations/010_activity_insert_security.sql` after
009. Activity inserts use `returning=minimal`, so they require only the
backend service role's INSERT privilege. The policy requires the activity actor
to match the verified JWT user and the lead to belong to the same organization.

Execute `backend/database/migrations/015_p0_write_path_hardening.sql` after
014. Authenticated PostgREST users retain RLS-scoped reads and role-checked
lead deletion, but cannot directly insert or update leads, histories, or
activities. FastAPI performs validation and authorization before using the
server-only service-role client for those writes. Keep
`SUPABASE_SERVICE_ROLE_KEY` out of client applications and logs.

## Testing

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

The suite includes Pydantic schema and lead service tests. Real cross-tenant
tests require two Supabase organizations and normal user access tokens.
