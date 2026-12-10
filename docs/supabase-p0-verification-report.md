# LeadFlow AI — Supabase P0 Verification

**Audit date:** 2026-12-04  
**Scope:** Read-only review of repository migrations, database documentation,
connection/authentication code, repositories/services, and database tests.

## Executive status

**Live Supabase verification: BLOCKED.** No PostgreSQL connection string or
authenticated user token was available to this audit. The configured
application settings validate locally, but the project has no direct
PostgreSQL connection configuration in the checked environment. No credentials
were printed or sent to Supabase, and no SQL was executed.

Consequently, migration application, live tables/columns, effective grants,
RLS policies, and runtime persistence are **UNKNOWN**. SQL files prove intended
state only.

The migration definitions contain direct authenticated database paths that
can bypass FastAPI field and role checks if those migrations are applied:

- Authenticated users receive table-wide lead writes, including the
  system-controlled score/priority/qualification/evidence columns.
- Authenticated users can insert arbitrary score snapshots via the table or
  score RPC; the RPC does not recompute or validate the supplied score.
- Lead, analysis, and score read policies are organization-scoped, not
  assignment-scoped. The FastAPI services provide additional assignment checks
  that direct PostgREST calls do not pass through.
- Authenticated users can insert activity records for any lead in their
  organization, provided they identify themselves as actor.

These are migration-defined risks, conditional on actual deployment. The live
database posture remains unknown.

## Access and method

Reviewed the numbered migration files, `DATABASE_DOCUMENTATION.md`,
`database/connection.py`, configuration, auth dependencies and JWT validation,
lead/qualification/activity repositories and services, and database tests.

Application configuration provides Supabase project URL/API-key settings, not a
PostgreSQL catalog connection. A safe local
availability check found no `DATABASE_URL`, `SUPABASE_DB_URL`, `POSTGRES_URL`,
`SUPABASE_ACCESS_TOKEN`, or `SUPABASE_USER_ACCESS_TOKEN` value available to this
audit, and `psql` is not installed. A service-role key is configured locally,
but it was not read, printed, or used; that key is privileged and does not
provide a safe direct SQL/catalog inspection path. No Supabase network request
or database query was attempted.

The documentation describes manual migration execution in the Supabase SQL
Editor or the Supabase CLI. No migration ledger is present in the repository.
Manual SQL execution does not itself establish a migration history record.

## Expected schema inventory from migrations

The actual table names are `assignments` (not `lead_assignments`) and the
following ten tables are created by `001_initial_schema.sql`. The columns below
are the migration-defined columns; later migrations add the noted columns.

| Table | Expected columns |
|---|---|
| `organizations` | `id`, `name`, `slug`, `industry`, `website`, `company_size`, `subscription_plan`, `is_active`, `settings`, `created_at`, `updated_at` |
| `users` | `id`, `organization_id`, `email`, `full_name`, `role`, `is_active`, `created_at`, `updated_at` |
| `leads` | `id`, `organization_id`, `full_name`, `email`, `phone`, `company_name`, `website`, `industry`, `employee_count`, `service_required`, `monthly_budget`, `currency`, `requirements`, `urgency`, `lead_source`, `qualification_status`, `lead_score`, `priority`, `status`, `assigned_to`, `contact_consent`, `created_at`, `updated_at`; `icp_evidence` added by 011 |
| `lead_analyses` | `id`, `organization_id`, `lead_id`, `provider`, `model`, `summary`, `extracted_requirements`, `intent_indicators`, `missing_information`, `suggested_next_action`, `confidence`, `analysis_status`, `raw_result`, `created_at`; 011 adds `qualification`, `buying_intent`, `recommended_priority`, `identified_problems`, `workflow_gaps`, `icp_score_snapshot`, `error_code` |
| `lead_scores` | `id`, `organization_id`, `lead_id`, `total_score`, `priority`, `criteria_breakdown`, `scoring_version`, `is_complete`, `created_at`; 012 adds `score_fingerprint` |
| `assignments` | `id`, `organization_id`, `lead_id`, `assigned_to`, `assigned_by`, `assignment_reason`, `created_at` |
| `activities` | `id`, `organization_id`, `lead_id`, `actor_id`, `event_type`, `description`, `details`, `created_at` |
| `email_drafts` | `id`, `organization_id`, `lead_id`, `subject`, `body`, `tone`, `status`, `created_by`, `approved_by`, `approved_at`, `created_at`, `updated_at` |
| `automation_rules` | `id`, `organization_id`, `name`, `description`, `trigger_type`, `conditions`, `actions`, `is_enabled`, `created_by`, `created_at`, `updated_at` |
| `notifications` | `id`, `organization_id`, `user_id`, `notification_type`, `title`, `message`, `payload`, `is_read`, `read_at`, `created_at` |

Migration 001 adds organization foreign keys and composite lead/user
constraints. Migrations 002–003 add indexes and timestamp triggers. Migration
005 is a demo seed and is documented as development-only.

## Expected migration/policy/grant inventory

### Migration files present

Files `001_initial_schema.sql` through `014_qualification_analysis_update_grants.sql`
are present. Their presence does **not** establish application to any live
database. The docs call for numbered execution and identify 005 as optional
development seed data. No live migration version can be reported.

### Policies described by the SQL

These are expected definitions, not verified live policies:

| Table(s) | Migration-defined policy behavior |
|---|---|
| `organizations` | Select own organization; update restricted to owner/admin. |
| `users` | Select within organization; membership insert/update/delete restricted to owner/admin, with self-delete prohibited. |
| `leads` | 004 provides organization-scoped operational policies. 008 narrows updates to owner/admin/manager or the assigned sales user; 007 narrows deletes to active owner/admin. The select policy remains organization-wide rather than assignment-scoped. |
| `lead_analyses` | 011 select/insert/update scoped to current organization and a matching lead. No delete policy is created. |
| `lead_scores` | 011 select/insert scoped to current organization and a matching lead. No update/delete policy is created. |
| `assignments`, `email_drafts`, `automation_rules` | 004 creates organization-scoped select/insert/update policies; no delete policy is created by that migration. |
| `activities` | 004 select/insert organization-scoped; 010 replaces insert policy with actor=self and same-organization lead checks. No update/delete policy. |
| `notifications` | Select/update restricted to the current user; insert restricted to owner/admin/manager. |

Migration 004 enables and forces RLS for all ten tables. It defines
`current_org_id()` as `SECURITY DEFINER`, with a fixed search path, revokes
PUBLIC execution, and grants execution to `authenticated`. Migration 006
updates role values and owner/admin policy checks.

### Expected grants and functions

- Migration 009 grants `authenticated` schema usage, execution on
  `current_org_id()`, `users` SELECT, table-wide leads SELECT/INSERT/UPDATE/
  DELETE, and activities INSERT.
- Migration 010 explicitly revokes activity INSERT from `anon` and `PUBLIC`,
  then grants INSERT to `authenticated`.
- Migration 011 revokes all table privileges on `lead_analyses` and
  `lead_scores` from `anon`, `PUBLIC`, and `authenticated`; it then grants
  authenticated SELECT/INSERT on both, plus column-scoped UPDATE on analysis
  fields.
- Migration 012 defines `create_lead_score_once(...)` as
  `SECURITY INVOKER`, sets an empty `search_path`, revokes execution from
  `PUBLIC`/`anon`, and grants execution to `authenticated`. It adds a score
  fingerprint trigger and unique index for idempotency.
- Migrations 013–014 grant analysis updates for `error_code` and
  `analysis_status`.
- The migrations do not establish effective `service_role` privileges or the
  full effective grants for every other table. Supabase defaults and any
  manual grants must be checked live.

## Live expected-versus-actual results

`UNKNOWN` means no live catalog query was run. It is not a pass.

| Check | Expected | Actual | Result |
|---|---|---|---|
| Required tables | Ten tables in the schema inventory above | Not queried | UNKNOWN |
| Required columns | Base columns plus 011/012 additions above | Not queried | UNKNOWN |
| Migration history | Determine whether versions 001–014 are recorded/applied; 005 is development-only | No repository ledger; live Supabase ledger not queried | UNKNOWN |
| RLS | Enabled and forced; applicable organization and role policies above | Not queried | UNKNOWN |
| Lead permissions | Authenticated operations required by API; policies remain enforced | Not queried | UNKNOWN |
| Analysis permissions | Authenticated SELECT/INSERT and required column UPDATE, under RLS | Not queried | UNKNOWN |
| Score permissions | Authenticated SELECT/INSERT and expected RPC execution, under RLS | Not queried | UNKNOWN |
| Score RPC | Exists, invoker rights, empty search path, authenticated execute | Not queried | UNKNOWN |
| Activity permissions | Authenticated INSERT; actor and organization/lead constraints | Not queried | UNKNOWN |
| `anon` / `service_role` effective access | Match intended ACL/RLS behavior; service role handled as privileged | Not queried | UNKNOWN |

## Security findings

The findings below are supported by repository migration definitions. They
describe exposure **if those definitions are applied**; they do not prove the
live database has those grants or policies.

### Summary table

| # | Severity | File | Lines | Vulnerability | Confidence |
|---|----------|------|-------|---------------|------------|
| 1 | 🟡 MEDIUM | `migrations/009_lead_api_grants.sql` | 13-15 | Table-wide authenticated lead UPDATE allows direct PostgREST modification of `lead_score`, `priority`, `qualification_status`, and `icp_evidence`, bypassing FastAPI schemas. | 10/10 |
| 2 | 🟡 MEDIUM | `migrations/004_rls_policies.sql`; `migrations/011_ai_qualification.sql` | 101-121; 84-182 | RLS scopes lead/analysis/score access to an organization, not assigned-lead visibility or qualification permissions; authenticated callers can also insert caller-supplied scores/analyses. | 10/10 |
| 3 | 🟡 MEDIUM | `migrations/010_activity_insert_security.sql` | 5-23 | An authenticated member can create plausible activity records for any lead in their organization, even if the corresponding operation did not happen. | 9/10 |

### Details and recommended next actions

**P0 — Lead system-field mutation.**  
Affected objects: `public.leads` columns `lead_score`, `priority`,
`qualification_status`, and `icp_evidence`. Migration 009 grants table-wide
authenticated UPDATE; migration 008 limits eligible rows, not columns.
Migration 004 also permits organization-scoped lead insertion, and migration
011 adds `icp_evidence` without narrowing those write grants. Direct
PostgREST calls can therefore bypass the FastAPI request schemas. The
recommended correction is database-side column-level restrictions or a
trusted, narrowly authorized write path. **A SQL migration would be required.**
The exact design must preserve the backend’s authorized scoring workflow.

**P0 — Assigned-lead / scoring authorization bypass.**  
Affected objects: `public.leads`, `public.lead_analyses`, `public.lead_scores`,
and `public.create_lead_score_once(...)`. The policies enforce organization
and matching-lead ownership but do not enforce the FastAPI assigned-lead or
`qualify_leads` checks. A same-organization authenticated user can read
unassigned leads/history and insert caller-supplied score/analysis data where
the corresponding grants/policies are active. This does **not** demonstrate a
cross-organization read; it is a gap in per-assignment and workflow
authorization. The RPC’s idempotency fingerprint prevents duplicate identical
rows, not fabricated scores. The recommended correction is database-side
role/assignment policy enforcement and a trusted score persistence mechanism
that does not accept unvalidated official score values from arbitrary
authenticated callers. **A SQL migration and likely backend access-path
changes would be required.**

**P1 — Activity timeline fabrication.**  
Affected object: `public.activities`. Migration 010 requires the authenticated
actor to equal `actor_id` and the lead to be in the same organization, but does
not verify that the event corresponds to an authorized state change. A member
can write misleading timeline entries for other leads in that organization.
The recommended correction is to restrict direct inserts or use a trusted
operation that validates the event and underlying operation. **A SQL migration
would be required.**

**RPC posture (migration-defined).**  
`create_lead_score_once` is `SECURITY INVOKER`, uses an empty search path, and
schema-qualifies its table reference. That limits privilege/search-path
escalation risk. It accepts score fields as caller-supplied parameters and
does not calculate the score, so it is not an authenticity boundary.
Effective live function configuration and EXECUTE grants are **UNKNOWN**.

## Read-only SQL queries and results

The following queries are supplied for a database administrator to run in
Supabase SQL Editor. They contain only `SELECT`; **none were executed for this
audit**, so there are no live result rows to report.

### Migration ledger existence

```sql
SELECT to_regclass('supabase_migrations.schema_migrations') AS migration_ledger;
```

If that returns a relation, inspect its records:

```sql
SELECT version, name
FROM supabase_migrations.schema_migrations
ORDER BY version;
```

If the ledger is absent or migrations were applied manually, database
migration history cannot be proven from a version table; inspect catalog
objects and deployment records instead.

**Audit result:** Not executed; live ledger state UNKNOWN.

### Tables and RLS flags

```sql
WITH required(table_name) AS (
    VALUES
        ('organizations'), ('users'), ('leads'), ('lead_analyses'),
        ('lead_scores'), ('assignments'), ('activities'), ('email_drafts'),
        ('automation_rules'), ('notifications')
)
SELECT
    r.table_name,
    c.oid IS NOT NULL AS table_exists,
    COALESCE(c.relrowsecurity, false) AS rls_enabled,
    COALESCE(c.relforcerowsecurity, false) AS force_rls
FROM required AS r
LEFT JOIN pg_class AS c
    ON c.oid = to_regclass(format('public.%I', r.table_name))
ORDER BY r.table_name;
```

**Audit result:** Not executed; table and RLS states UNKNOWN.

### Expected key columns

```sql
WITH expected(table_name, column_name) AS (
    VALUES
        ('leads', 'icp_evidence'),
        ('lead_analyses', 'analysis_status'),
        ('lead_analyses', 'qualification'),
        ('lead_analyses', 'buying_intent'),
        ('lead_analyses', 'recommended_priority'),
        ('lead_analyses', 'identified_problems'),
        ('lead_analyses', 'workflow_gaps'),
        ('lead_analyses', 'icp_score_snapshot'),
        ('lead_analyses', 'error_code'),
        ('lead_scores', 'score_fingerprint')
)
SELECT
    e.table_name,
    e.column_name,
    c.column_name IS NOT NULL AS column_exists
FROM expected AS e
LEFT JOIN information_schema.columns AS c
    ON c.table_schema = 'public'
   AND c.table_name = e.table_name
   AND c.column_name = e.column_name
ORDER BY e.table_name, e.column_name;
```

**Audit result:** Not executed; column states UNKNOWN.

### RLS policy definitions

```sql
SELECT tablename, policyname, roles, cmd, qual, with_check
FROM pg_policies
WHERE schemaname = 'public'
  AND tablename IN (
      'organizations', 'users', 'leads', 'lead_analyses', 'lead_scores',
      'assignments', 'activities', 'email_drafts', 'automation_rules',
      'notifications'
  )
ORDER BY tablename, policyname;
```

**Audit result:** Not executed; live policies UNKNOWN.

### Effective table grants for `anon`, `authenticated`, and `service_role`

```sql
WITH roles(role_name) AS (
    VALUES ('anon'), ('authenticated'), ('service_role')
),
targets(table_name, privilege) AS (
    VALUES
        ('organizations', 'SELECT'), ('organizations', 'INSERT'),
        ('organizations', 'UPDATE'), ('organizations', 'DELETE'),
        ('users', 'SELECT'), ('users', 'INSERT'), ('users', 'UPDATE'),
        ('users', 'DELETE'),
        ('leads', 'SELECT'), ('leads', 'INSERT'), ('leads', 'UPDATE'),
        ('leads', 'DELETE'),
        ('lead_analyses', 'SELECT'), ('lead_analyses', 'INSERT'),
        ('lead_analyses', 'UPDATE'), ('lead_analyses', 'DELETE'),
        ('lead_scores', 'SELECT'), ('lead_scores', 'INSERT'),
        ('lead_scores', 'UPDATE'), ('lead_scores', 'DELETE'),
        ('assignments', 'SELECT'), ('assignments', 'INSERT'),
        ('assignments', 'UPDATE'), ('assignments', 'DELETE'),
        ('activities', 'SELECT'), ('activities', 'INSERT'),
        ('activities', 'UPDATE'), ('activities', 'DELETE'),
        ('email_drafts', 'SELECT'), ('email_drafts', 'INSERT'),
        ('email_drafts', 'UPDATE'), ('email_drafts', 'DELETE'),
        ('automation_rules', 'SELECT'), ('automation_rules', 'INSERT'),
        ('automation_rules', 'UPDATE'), ('automation_rules', 'DELETE'),
        ('notifications', 'SELECT'), ('notifications', 'INSERT'),
        ('notifications', 'UPDATE'), ('notifications', 'DELETE')
)
SELECT
    r.role_name,
    t.table_name,
    t.privilege,
    CASE
        WHEN pr.oid IS NULL OR c.oid IS NULL THEN NULL
        ELSE has_table_privilege(pr.oid, c.oid, t.privilege)
    END AS privilege_granted
FROM roles AS r
LEFT JOIN pg_roles AS pr ON pr.rolname = r.role_name
CROSS JOIN targets AS t
LEFT JOIN pg_class AS c
    ON c.oid = to_regclass(format('public.%I', t.table_name))
ORDER BY r.role_name, t.table_name, t.privilege;
```

Column-level analysis updates and role-level RLS bypass flags should also be
checked:

```sql
SELECT
    column_name,
    has_column_privilege(
        'authenticated',
        'public.lead_analyses',
        column_name,
        'UPDATE'
    ) AS update_granted
FROM (
    VALUES
        ('analysis_status'), ('error_code'), ('qualification'), ('summary'),
        ('extracted_requirements'), ('intent_indicators'),
        ('identified_problems'), ('workflow_gaps'), ('missing_information'),
        ('suggested_next_action'), ('confidence'), ('icp_score_snapshot'),
        ('raw_result')
) AS expected(column_name)
ORDER BY column_name;

SELECT rolname, rolsuper, rolbypassrls
FROM pg_roles
WHERE rolname IN ('anon', 'authenticated', 'service_role')
ORDER BY rolname;
```

**Audit result:** Not executed; effective grants and role attributes UNKNOWN.

### Score RPC configuration and execution rights

```sql
WITH target AS (
    SELECT to_regprocedure(
        'public.create_lead_score_once(uuid,uuid,integer,text,jsonb,text,boolean)'
    )::oid AS function_oid
)
SELECT
    t.function_oid IS NOT NULL AS function_exists,
    p.prosecdef AS security_definer,
    p.proconfig AS function_settings,
    CASE
        WHEN t.function_oid IS NULL THEN NULL
        ELSE has_function_privilege(
            'authenticated',
            t.function_oid,
            'EXECUTE'
        )
    END AS authenticated_can_execute,
    CASE
        WHEN t.function_oid IS NULL THEN NULL
        ELSE has_function_privilege(
            'anon',
            t.function_oid,
            'EXECUTE'
        )
    END AS anon_can_execute
FROM target AS t
LEFT JOIN pg_proc AS p ON p.oid = t.function_oid;
```

**Audit result:** Not executed; function presence, security mode, search path,
and EXECUTE grants UNKNOWN.

## Exact access needed to complete live verification

Provide one of the following through a secure local mechanism—not in chat and
not by printing secrets:

1. A temporary PostgreSQL connection usable by `psql` with a **read-only
   database role** that can SELECT from `pg_catalog`, `information_schema`,
   `pg_policies`, `pg_roles`, and the Supabase migration ledger if present; or
2. An authorized operator running the SELECT-only queries above in Supabase
   SQL Editor and sharing the non-secret result rows.

A Supabase project URL plus anon/publishable API key is not enough to inspect
all PostgreSQL catalogs and grants. To test user-context RLS behavior, use
normal test-user JWTs for test organizations; do not use a service-role key as
a substitute. No write-path tests should be run against production data.

## Test evidence and modifications

No tests or SQL were run as part of this database-only audit. The previously
reported 159 passing automated tests are mocked/static application checks, not
proof of live RLS, grants, or migration deployment.

**Fixes applied: ZERO.** No project source, migration, or database object was
changed. This requested report is the only file created.

## Terminal summary

- **Live DB verification:** BLOCKED
- **Tables:** UNKNOWN
- **RLS:** UNKNOWN
- **Grants:** UNKNOWN
- **Score security:** UNKNOWN (migration-defined bypass risks identified)
- **Critical findings:** 2 P0 findings; 1 additional P1 finding (all medium severity)
- **Fixes applied:** ZERO
