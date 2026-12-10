# Supabase Manual Verification Guide

This guide accompanies [supabase-manual-verification-queries.sql](./supabase-manual-verification-queries.sql).
It is a read-only inspection package for the migration-defined LeadFlow AI
schema. It does not apply or repair migrations.

## Safety and execution

1. Open the correct project's Supabase SQL Editor and confirm the project
   environment before running anything.
2. Run the queries one at a time, in order. All executable statements in the
   query file are catalog or information-schema `SELECT` queries.
3. Do not substitute a service-role HTTP key for a database connection. The
   SQL Editor or a separately authorized read-only PostgreSQL connection is
   needed for catalog and effective privilege inspection.
4. Do not use any output from the privileged SQL Editor as proof of
   user-context RLS behavior. This package inspects policy definitions,
   effective grants, and flags; it does not simulate an authenticated user.
5. Save query results without including credentials, access tokens, or
   unrelated row data. The queries intentionally inspect schema metadata, not
   customer records.

The migration documentation says migrations are applied manually as well as
through CLI workflows. A migration ledger, if present, may not record SQL
applied manually. Migration presence or ledger absence alone does not prove
that a migration is missing or applied.

## Query-by-query expected results

### 1. Migration ledger

The first query returns the `supabase_migrations.schema_migrations` relation
when it exists; otherwise it returns NULL. Run query 1a only when the relation
exists.

- A ledger with versions is evidence of recorded CLI migrations, not proof that
  manually executed SQL was recorded.
- A missing ledger is not by itself a migration failure because the project
  documentation describes manual SQL execution.
- Compare any recorded versions with catalog objects and the project
  deployment history. Do not infer the numbered SQL files map one-to-one to
  timestamped CLI versions.
- Migration 005 is development seed data and is not required in production.

### 2. Tables and RLS flags

Expected: all ten migration-defined `public` tables exist and have both
`rls_enabled = true` and `force_rls = true`, as specified by migration 004.
The assignment table is named `assignments`, not `lead_assignments`.

- `table_exists = false`: the base schema or table was not deployed under that
  name/schema, or the SQL Editor is connected to the wrong project.
- RLS disabled or not forced: investigate before treating organization
  policies as an enforcement boundary.
- A true RLS flag is not a pass by itself; inspect query 4's policies next.

### 3. Expected columns

Expected: every listed `column_exists` value is true. Columns include the base
schema from migration 001 plus `icp_evidence` and analysis fields from 011 and
`score_fingerprint` from 012.

- Missing base columns may indicate an incomplete/incorrect schema.
- Missing later columns may indicate migration 011 or 012 was not reflected in
  the inspected schema, or that the project uses a different schema version.
- This query checks names, not types, nullability, constraints, or data
  correctness.

### 4. RLS policies

Review every returned row; an absent policy is not automatically wrong for a
table/command that intentionally has no policy. Expected migration-defined
patterns include:

- `organizations`: authenticated organization-scoped SELECT and owner/admin
  UPDATE.
- `users`: authenticated organization-scoped SELECT, with owner/admin
  membership-write policies.
- `leads`: migration 015 restricts SELECT to organization owners/admins/
  managers or the sales user assigned to the lead. Earlier INSERT/UPDATE
  policies remain, but authenticated users have no direct INSERT/UPDATE grant;
  lead writes use the backend service-role path.
- `lead_analyses`: migration 015 permits authenticated SELECT only, and the
  matching lead must be visible under the lead policies.
- `lead_scores`: migration 015 permits authenticated SELECT only, and the
  matching lead must be visible under the lead policies.
- `assignments`, `email_drafts`, and `automation_rules`: organization-scoped
  SELECT/INSERT/UPDATE from migration 004.
- `activities`: organization-scoped SELECT; the retained INSERT policy
  additionally requires `actor_id = auth.uid()` and an existing lead with
  matching organization. Migration 015 revokes INSERT from authenticated
  users; the backend service-role path records activities.
- `notifications`: organization plus current-user SELECT/UPDATE; restricted
  authenticated INSERT.

`qual` is the policy's USING expression; `with_check` is its WITH CHECK
expression. For INSERT, focus on `with_check`; for UPDATE, inspect both. Check
`roles` and `cmd`, not just expression text.

Migration 004 originally defined organization-wide lead SELECT. Migration 015
replaces it with organization and role/assignment checks so direct PostgREST
reads cannot expose unassigned leads to sales users.

For activity INSERT, the expected `with_check` includes all of:

- Current organization equals the row organization.
- Actor equals `auth.uid()`.
- A lead exists with the supplied lead ID and the same organization.

Those checks prevent cross-organization and actor impersonation. Migration 015
also revokes authenticated INSERT; ordinary users cannot fabricate events
through direct PostgREST. The backend service-role path is trusted and must
continue to be called only after the corresponding authorized operation.

### 5. Effective table grants and role attributes

Query 5 reports effective table-level SELECT/INSERT/UPDATE/DELETE privileges
for `anon`, `authenticated`, and `service_role`. `role_exists = false` means
the role name was not found. NULL privilege values mean the role or table was
missing.

Migration-defined expectations to compare after migration 015:

- `authenticated`: `users` SELECT; `leads` SELECT/DELETE; `lead_analyses` and
  `lead_scores` SELECT. It has no direct lead, history, or activity INSERT or
  UPDATE grant.
- `service_role`: lead SELECT/INSERT/UPDATE, analysis SELECT/INSERT/UPDATE, score
  SELECT/INSERT, and activity INSERT are granted for backend writes. This role
  bypasses RLS and must remain server-only.
- `anon` and PUBLIC have no direct lead, history, or activity write access.
- The repository does not establish all grants for unrelated tables. Inspect
  actual results rather than assuming defaults.
- Supabase `service_role` is privileged; inspect `rolbypassrls`. It must not be
  used as a substitute for an authenticated-user RLS check.

An unexpected TRUE can arise from direct grants, inherited role privileges, or
PUBLIC grants. Effective privilege checks include those sources. A TRUE for
`authenticated` does not mean RLS permits every row; query 4 still matters.
Query 5a reports whether a role is superuser or has `BYPASSRLS`; treat either
attribute as highly privileged and never use that role to validate normal-user
RLS behavior.

### 6. Lead column-level INSERT/UPDATE

The protected columns are `assigned_to`, `lead_score`, `priority`,
`qualification_status`, and `icp_evidence`. After migration 015, authenticated
INSERT and UPDATE should be false for these and all other lead columns. The
backend writes leads through a server-only service-role client after FastAPI
authorization and validation.

### 7. Direct score/analysis writes

Query 7 checks direct table-level INSERT and UPDATE on both history tables.
Query 7a checks column-level INSERT and UPDATE rights for every column that
currently exists on those two tables. Review both outputs because column
privileges can be granted without a table-level privilege.

After migration 015, `authenticated` should have no INSERT or UPDATE privilege
on either history table; it retains SELECT under assignment-aware RLS.
`service_role` is the server-only persistence path. A true authenticated
write privilege indicates migration 015 is missing, incomplete, or overridden
by another grant and leaves a direct-write bypass.

### 8. Score RPC and RLS helper

Query 8 checks `public.create_lead_score_once(uuid,uuid,integer,text,jsonb,text,boolean)`.
Query 8a checks `public.current_org_id()`.

Migration-defined expectation for the score RPC after migration 015:

- `function_exists = true`.
- `is_security_definer = false` (`SECURITY INVOKER`).
- `function_settings` contains an empty `search_path`.
- `authenticated` EXECUTE is false; `service_role` EXECUTE is true; `anon`
  EXECUTE is false.
- Its table operations remain subject to the caller's table grants and RLS.

The RPC accepts score values as arguments and only makes identical inserts
idempotent. It does not recalculate or authenticate those values. Migration
015 therefore removes authenticated EXECUTE and routes calls through the
backend's server-only client; invoker security and a safe search path alone do
not validate score authenticity.

For `current_org_id()`, query 8a also returns the owner. Migration 015 sets the
owner to `postgres`, pins `search_path` to `pg_catalog, pg_temp`, and grants
EXECUTE only to `authenticated`. Verify owner, settings, and effective
privileges; do not infer them from the file.

### 9. Activity INSERT

Query 9 isolates the activity policy expressions; query 5 supplies the
effective INSERT privilege.

Expected under migration 015: an INSERT policy whose `with_check` tests the
authenticated actor, current organization, and a same-organization lead.
Authenticated, anon, and PUBLIC INSERT should be revoked; the backend
service-role client performs the workflow write.

The FastAPI activity workflow requires the service-role key. Direct
authenticated INSERT should fail. The policy remains as defense in depth if
an authenticated grant is accidentally reintroduced.

### 10. Migration-related indexes

Expected migration artifacts include the normalized duplicate indexes,
analysis single-processing index, and score fingerprint uniqueness index.
Missing entries mean the corresponding index is not present under that exact
name; inspect any differently named equivalent before drawing conclusions.
Indexes do not prove the migration history or RLS behavior.

## Reporting results

Share the result sets from queries 1–10, including applicable 1a, 5a, 7a, and
8a results, and note if query 1's ledger is absent. Do not share credentials.
Mark a check **UNKNOWN** if the query errors, the
relation is inaccessible, or the result is ambiguous; do not translate an
unknown into a pass. No changes should be made based solely on this inspection
package.
