-- Consolidated migration entrypoint for SQL review and local tooling.
-- Supabase migrations should be executed in numbered order:
-- 001_initial_schema.sql
-- 002_indexes.sql
-- 003_triggers.sql
-- 004_rls_policies.sql
-- 005_seed_demo_data.sql is intentionally excluded from this entrypoint.
-- 006_auth_roles.sql
-- 007_lead_delete_policy.sql
-- 008_lead_update_rls.sql
-- 009_lead_api_grants.sql
-- 010_activity_insert_security.sql
-- 011_ai_qualification.sql
-- 012_score_idempotency.sql
-- 013_lead_analysis_error_code_sync.sql
-- 014_qualification_analysis_update_grants.sql
\i migrations/001_initial_schema.sql
\i migrations/002_indexes.sql
\i migrations/003_triggers.sql
\i migrations/004_rls_policies.sql
\i migrations/006_auth_roles.sql
\i migrations/007_lead_delete_policy.sql
\i migrations/008_lead_update_rls.sql
\i migrations/009_lead_api_grants.sql
\i migrations/010_activity_insert_security.sql
\i migrations/011_ai_qualification.sql
\i migrations/012_score_idempotency.sql
\i migrations/013_lead_analysis_error_code_sync.sql
\i migrations/014_qualification_analysis_update_grants.sql
