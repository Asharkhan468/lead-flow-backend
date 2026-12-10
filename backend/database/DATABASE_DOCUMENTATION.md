# LeadFlow AI Database Documentation

## Architecture

LeadFlow AI uses Supabase PostgreSQL with organization-scoped multi-tenancy. Every organization-owned record has an `organization_id` foreign key, and PostgreSQL RLS enforces tenant isolation for authenticated reads. Mutations are authorized by FastAPI and use a server-only service-role client; the service-role key must never be exposed to a browser or ordinary user.

Supabase Auth owns identities. The `public.users.id` value is also the `auth.users.id` value. The public profile stores application role and organization membership only.

## Tables

| Table | Responsibility |
|---|---|
| `organizations` | Tenant and agency account configuration |
| `users` | Supabase Auth-linked profile and one-organization membership |
| `leads` | Incoming prospects and current lead state |
| `lead_analyses` | Tenant-scoped AI analysis history and processing state |
| `lead_scores` | Historical ICP and priority score explanations |
| `assignments` | Lead reassignment and audit history |
| `activities` | Append-only lead timeline |
| `email_drafts` | AI or manual follow-up drafts without automatic sending |
| `automation_rules` | Declarative future automation configuration |
| `notifications` | Per-user organization notifications |

## Relationships

```mermaid
erDiagram
    ORGANIZATIONS ||--o{ USERS : has
    ORGANIZATIONS ||--o{ LEADS : has
    ORGANIZATIONS ||--o{ AUTOMATION_RULES : has
    ORGANIZATIONS ||--o{ NOTIFICATIONS : has
    USERS ||--o{ NOTIFICATIONS : receives
    USERS ||--o{ ASSIGNMENTS : assigned
    LEADS ||--o{ LEAD_ANALYSES : has
    LEADS ||--o{ LEAD_SCORES : has
    LEADS ||--o{ ASSIGNMENTS : has
    LEADS ||--o{ ACTIVITIES : has
    LEADS ||--o{ EMAIL_DRAFTS : has

    ORGANIZATIONS {
        uuid id PK
        text name
        text slug UK
    }
    USERS {
        uuid id PK
        uuid organization_id FK
        text email
        text role
    }
    LEADS {
        uuid id PK
        uuid organization_id FK
        uuid assigned_to FK
        text email
        text status
    }
    LEAD_ANALYSES {
        uuid id PK
        uuid organization_id FK
        uuid lead_id FK
    }
    LEAD_SCORES {
        uuid id PK
        uuid organization_id FK
        uuid lead_id FK
    }
    ASSIGNMENTS {
        uuid id PK
        uuid organization_id FK
        uuid lead_id FK
        uuid assigned_to FK
    }
    ACTIVITIES {
        uuid id PK
        uuid organization_id FK
        uuid lead_id FK
    }
    EMAIL_DRAFTS {
        uuid id PK
        uuid organization_id FK
        uuid lead_id FK
    }
    AUTOMATION_RULES {
        uuid id PK
        uuid organization_id FK
    }
    NOTIFICATIONS {
        uuid id PK
        uuid organization_id FK
        uuid user_id FK
    }
```

Composite foreign keys between lead/user IDs and `organization_id` prevent cross-organization references. Restrict deletes protect tenant and audit data; lead deletion cascades its operational history.

## Constraints and Statuses

- Lead names and emails cannot be blank.
- Employee count and budget cannot be negative.
- Lead scores and confidence scores stay within documented ranges.
- `qualification_status` is separate from `priority` and current lead `status`.
- Email drafts use explicit review states and never send automatically.
- Activity and historical analysis/scoring/assignment records are preserved.
- `leads.icp_evidence` stores explicit evidence in a JSON object; each asserted
  ICP fact includes a supporting evidence note.
- Deterministic fit classification is stored under
  `lead_scores.criteria_breakdown._score_metadata.fit_classification`, using
  the existing JSONB column. AI recommendations are kept separate from this
  deterministic result.

## Indexes

Indexes cover organization filtering and common lead filters, sorting, assignment, analysis, activity, notification, and assignment lookups. Composite organization-plus-status, priority, and created-time indexes support tenant-local lists.

## Timestamp Triggers

`public.set_updated_at()` updates `updated_at` using UTC time for organizations, users, leads, email drafts, and automation rules. Timestamps use `TIMESTAMPTZ`.

## RLS

All organization-owned tables have RLS enabled. `public.current_org_id()` is a `SECURITY DEFINER` helper that reads the active Auth user's public profile and active status. Migration 015 pins its search path to `pg_catalog, pg_temp`, assigns ownership to `postgres`, and grants execution only to `authenticated`.

The helper has a fixed `search_path` and must remain narrow. It is not a substitute for:

- Organization foreign keys
- Composite organization constraints
- Service-role restrictions
- Application-level authorization checks

Policies:

- Members can select only records from their organization.
- Owners, admins, and managers can select all leads in their organization; sales users can select only leads assigned to themselves.
- Operational organization data requires organization membership for insert/update.
- Users, organizations, and notifications have role/owner restrictions.
- Activities have no update or delete policy, making historical records append-only for ordinary users.
- Cross-organization assignments cannot insert because composite foreign keys require matching organization IDs.

## Migration Execution

Run in Supabase SQL Editor or the Supabase migration CLI in exact numbered order:

1. `001_initial_schema.sql`
2. `002_indexes.sql`
3. `003_triggers.sql`
4. `004_rls_policies.sql`
5. `005_seed_demo_data.sql` only in development

Example CLI:

```powershell
supabase migration new module_2_database
```

Copy each migration into the generated folder in numbered order, review it, then run:

```powershell
supabase db push
```

`backend/database/schema.sql` provides a readable consolidated entrypoint for PostgreSQL tooling.

Module 3 and 4 migrations are also applied manually in numeric order after the
Module 2 policies: `006_auth_roles.sql`, `007_lead_delete_policy.sql`,
`008_lead_update_rls.sql`, `009_lead_api_grants.sql`, and
`010_activity_insert_security.sql`. Migration 009 is the historical baseline
for PostgREST table privileges but does not disable or bypass RLS. Migration
010 restricts activity inserts to the authenticated actor and their
organization and leads.
Migration `011_ai_qualification.sql` adds the evidence and analysis fields and
the single-processing-analysis index. Migration `012_score_idempotency.sql`
adds a nullable score fingerprint, a database-managed fingerprint trigger,
and a tenant/lead-scoped unique index. Its `create_lead_score_once` RPC uses
invoker privileges, so existing RLS policies apply while identical concurrent
score snapshots reuse one row. It preserves existing score rows. The
migrations grant `authenticated` only the select, insert, and update privileges
required by the existing organization RLS policies; they grant no access to
`anon` or `PUBLIC`. Resolve any pre-existing duplicate `processing` rows
before applying the unique index. Migration
`013_lead_analysis_error_code_sync.sql` idempotently ensures the nullable
`lead_analyses.error_code` column and its authenticated update grant, then
notifies PostgREST to reload its schema cache. Migration
`014_qualification_analysis_update_grants.sql` grants `authenticated` update
privileges only on `analysis_status` and `error_code`; the existing
organization-scoped RLS update policy remains required. Apply
`015_p0_write_path_hardening.sql` after 014. It removes direct authenticated
writes to leads, analysis/score history, and activities; retains authenticated
reads and RLS-scoped lead deletion; restricts sales-user lead reads to assigned
leads; scopes history reads through visible leads; and grants workflow writes
to `service_role` for the FastAPI-only write path. The service-role key must be
configured as `SUPABASE_SERVICE_ROLE_KEY` on the backend only. FastAPI must
perform identity, organization, role, assignment, and input validation before
using that client. Settings loads this value from the project-root `.env`; use
the matching project's `service_role` JWT or Supabase secret key, not the
publishable/anon `SUPABASE_KEY`. Migration 015 must be applied after 014 so the
database grants `service_role` the table privileges required by these writes.

## Demo Data

Create a real demo user in Supabase Auth first. Replace the placeholder UUID in `005_seed_demo_data.sql` with that Auth UUID, then execute the seed once in development.

The seed creates only fictional organizations and leads. It never inserts into `auth.users`. Real personal information must not be added.

## Manual RLS Verification

Create and authenticate two users in separate organizations. For every test, use that user's JWT through Supabase, never the service role.

1. **Organization isolation:** User A selects leads and sees only organization A records.
2. **Cross-tenant read denial:** User A requests organization B lead IDs and receives no rows.
3. **Cross-organization assignment:** User A attempts to assign an organization A lead to a user from organization B and confirm it fails.
4. **Unauthorized update:** A sales agent attempts to update organization settings and confirm denial.
5. **Unauthorized delete:** An ordinary user attempts to delete a lead or activity and confirm denial.
6. **Activity protection:** User A inserts an activity, then attempts an update/delete and confirm denial.
7. **Notification ownership:** User A cannot read or update another user's notification.
8. **Membership change:** Removing/deactivating a user's profile removes access to tenant records.
9. **Qualification tenant scope:** Read and write score/analysis history with
   two normal user JWTs and confirm a user cannot access another organization's
   lead or history.
10. **Assignment scope:** A sales user cannot read an unassigned
    same-organization lead or its score/analysis history.
11. **Direct-write denial:** With a normal authenticated JWT, confirm INSERT
    or UPDATE on leads, lead analyses, and lead scores is denied, and activity
    INSERT is denied. Verify authorized FastAPI lead, scoring, analysis, and
    activity workflows still persist through the server-only service-role
    client.

Automated unit tests validate SQL structure and Pydantic behavior but do not prove live RLS. Live RLS must be tested with authenticated Supabase sessions.

## Security

- Never use the Supabase service-role key in browser or ordinary user operations.
- Service-role writes bypass RLS; keep the key server-only and perform every
  authorization check in the FastAPI service before the trusted write.
- Prefer publishable/anon keys for user-context Supabase clients.
- Keep privileged credentials server-side.
- RLS is part of the database security boundary.
- Audit tables should remain append-only in application code and policies.
