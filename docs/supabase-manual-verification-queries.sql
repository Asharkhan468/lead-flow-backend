-- LeadFlow AI: manual Supabase P0 verification.
-- Run one query at a time in Supabase SQL Editor.
-- Every executable statement in this file is read-only.

-- 1. Check whether a Supabase CLI migration ledger exists.
SELECT to_regclass('supabase_migrations.schema_migrations') AS migration_ledger;

-- 1a. Run only if query 1 returns a non-NULL relation.
SELECT version, name
FROM supabase_migrations.schema_migrations
ORDER BY version;

-- 2. Verify required public tables and RLS flags.
WITH expected(table_name) AS (
    VALUES
        ('organizations'),
        ('users'),
        ('leads'),
        ('lead_analyses'),
        ('lead_scores'),
        ('assignments'),
        ('activities'),
        ('email_drafts'),
        ('automation_rules'),
        ('notifications')
)
SELECT
    expected.table_name,
    COALESCE(relation.relkind IN ('r', 'p'), false) AS table_exists,
    COALESCE(relation.relrowsecurity, false) AS rls_enabled,
    COALESCE(relation.relforcerowsecurity, false) AS force_rls
FROM expected
LEFT JOIN pg_class AS relation
    ON relation.oid = to_regclass(format('public.%I', expected.table_name))
ORDER BY expected.table_name;

-- 3. Verify all columns defined across migrations 001, 011, and 012.
WITH expected(table_name, column_name) AS (
    VALUES
        ('organizations', 'id'),
        ('organizations', 'name'),
        ('organizations', 'slug'),
        ('organizations', 'industry'),
        ('organizations', 'website'),
        ('organizations', 'company_size'),
        ('organizations', 'subscription_plan'),
        ('organizations', 'is_active'),
        ('organizations', 'settings'),
        ('organizations', 'created_at'),
        ('organizations', 'updated_at'),

        ('users', 'id'),
        ('users', 'organization_id'),
        ('users', 'email'),
        ('users', 'full_name'),
        ('users', 'role'),
        ('users', 'is_active'),
        ('users', 'created_at'),
        ('users', 'updated_at'),

        ('leads', 'id'),
        ('leads', 'organization_id'),
        ('leads', 'full_name'),
        ('leads', 'email'),
        ('leads', 'phone'),
        ('leads', 'company_name'),
        ('leads', 'website'),
        ('leads', 'industry'),
        ('leads', 'employee_count'),
        ('leads', 'service_required'),
        ('leads', 'monthly_budget'),
        ('leads', 'currency'),
        ('leads', 'requirements'),
        ('leads', 'urgency'),
        ('leads', 'lead_source'),
        ('leads', 'qualification_status'),
        ('leads', 'lead_score'),
        ('leads', 'priority'),
        ('leads', 'status'),
        ('leads', 'assigned_to'),
        ('leads', 'contact_consent'),
        ('leads', 'icp_evidence'),
        ('leads', 'created_at'),
        ('leads', 'updated_at'),

        ('lead_analyses', 'id'),
        ('lead_analyses', 'organization_id'),
        ('lead_analyses', 'lead_id'),
        ('lead_analyses', 'provider'),
        ('lead_analyses', 'model'),
        ('lead_analyses', 'summary'),
        ('lead_analyses', 'extracted_requirements'),
        ('lead_analyses', 'intent_indicators'),
        ('lead_analyses', 'missing_information'),
        ('lead_analyses', 'suggested_next_action'),
        ('lead_analyses', 'confidence'),
        ('lead_analyses', 'analysis_status'),
        ('lead_analyses', 'raw_result'),
        ('lead_analyses', 'qualification'),
        ('lead_analyses', 'buying_intent'),
        ('lead_analyses', 'recommended_priority'),
        ('lead_analyses', 'identified_problems'),
        ('lead_analyses', 'workflow_gaps'),
        ('lead_analyses', 'icp_score_snapshot'),
        ('lead_analyses', 'error_code'),
        ('lead_analyses', 'created_at'),

        ('lead_scores', 'id'),
        ('lead_scores', 'organization_id'),
        ('lead_scores', 'lead_id'),
        ('lead_scores', 'total_score'),
        ('lead_scores', 'priority'),
        ('lead_scores', 'criteria_breakdown'),
        ('lead_scores', 'scoring_version'),
        ('lead_scores', 'is_complete'),
        ('lead_scores', 'score_fingerprint'),
        ('lead_scores', 'created_at'),

        ('assignments', 'id'),
        ('assignments', 'organization_id'),
        ('assignments', 'lead_id'),
        ('assignments', 'assigned_to'),
        ('assignments', 'assigned_by'),
        ('assignments', 'assignment_reason'),
        ('assignments', 'created_at'),

        ('activities', 'id'),
        ('activities', 'organization_id'),
        ('activities', 'lead_id'),
        ('activities', 'actor_id'),
        ('activities', 'event_type'),
        ('activities', 'description'),
        ('activities', 'details'),
        ('activities', 'created_at'),

        ('email_drafts', 'id'),
        ('email_drafts', 'organization_id'),
        ('email_drafts', 'lead_id'),
        ('email_drafts', 'subject'),
        ('email_drafts', 'body'),
        ('email_drafts', 'tone'),
        ('email_drafts', 'status'),
        ('email_drafts', 'created_by'),
        ('email_drafts', 'approved_by'),
        ('email_drafts', 'approved_at'),
        ('email_drafts', 'created_at'),
        ('email_drafts', 'updated_at'),

        ('automation_rules', 'id'),
        ('automation_rules', 'organization_id'),
        ('automation_rules', 'name'),
        ('automation_rules', 'description'),
        ('automation_rules', 'trigger_type'),
        ('automation_rules', 'conditions'),
        ('automation_rules', 'actions'),
        ('automation_rules', 'is_enabled'),
        ('automation_rules', 'created_by'),
        ('automation_rules', 'created_at'),
        ('automation_rules', 'updated_at'),

        ('notifications', 'id'),
        ('notifications', 'organization_id'),
        ('notifications', 'user_id'),
        ('notifications', 'notification_type'),
        ('notifications', 'title'),
        ('notifications', 'message'),
        ('notifications', 'payload'),
        ('notifications', 'is_read'),
        ('notifications', 'read_at'),
        ('notifications', 'created_at')
)
SELECT
    expected.table_name,
    expected.column_name,
    actual.column_name IS NOT NULL AS column_exists
FROM expected
LEFT JOIN information_schema.columns AS actual
    ON actual.table_schema = 'public'
   AND actual.table_name = expected.table_name
   AND actual.column_name = expected.column_name
ORDER BY expected.table_name, expected.column_name;

-- 4. Inspect every policy on the relevant tables, including its command,
-- targeted roles, permissive mode, USING expression, and WITH CHECK expression.
SELECT
    tablename,
    policyname,
    permissive,
    roles,
    cmd,
    qual AS using_expression,
    with_check AS with_check_expression
FROM pg_policies
WHERE schemaname = 'public'
  AND tablename IN (
      'organizations',
      'users',
      'leads',
      'lead_analyses',
      'lead_scores',
      'assignments',
      'activities',
      'email_drafts',
      'automation_rules',
      'notifications'
  )
ORDER BY tablename, policyname;

-- 5. Inspect effective table privileges for common PostgREST roles.
WITH expected_roles(role_name) AS (
    VALUES ('anon'), ('authenticated'), ('service_role')
),
expected_tables(table_name) AS (
    VALUES
        ('organizations'),
        ('users'),
        ('leads'),
        ('lead_analyses'),
        ('lead_scores'),
        ('assignments'),
        ('activities'),
        ('email_drafts'),
        ('automation_rules'),
        ('notifications')
),
expected_privileges(privilege_name) AS (
    VALUES ('SELECT'), ('INSERT'), ('UPDATE'), ('DELETE')
)
SELECT
    expected_roles.role_name,
    role_row.oid IS NOT NULL AS role_exists,
    expected_tables.table_name,
    expected_privileges.privilege_name,
    CASE
        WHEN role_row.oid IS NULL OR relation.oid IS NULL THEN NULL
        ELSE has_table_privilege(
            role_row.oid,
            relation.oid,
            expected_privileges.privilege_name
        )
    END AS effective_privilege
FROM expected_roles
CROSS JOIN expected_tables
CROSS JOIN expected_privileges
LEFT JOIN pg_roles AS role_row
    ON role_row.rolname = expected_roles.role_name
LEFT JOIN pg_class AS relation
    ON relation.oid = to_regclass(format('public.%I', expected_tables.table_name))
ORDER BY expected_roles.role_name, expected_tables.table_name,
         expected_privileges.privilege_name;

-- 5a. Inspect whether these roles are superusers or bypass row security.
SELECT rolname, rolsuper, rolbypassrls
FROM pg_roles
WHERE rolname IN ('anon', 'authenticated', 'service_role')
ORDER BY rolname;

-- 6. Inspect lead-column INSERT and UPDATE rights, particularly fields that
-- FastAPI now treats as system-controlled.
WITH expected_roles(role_name) AS (
    VALUES ('anon'), ('authenticated'), ('service_role')
),
expected_columns(column_name) AS (
    VALUES
        ('full_name'),
        ('email'),
        ('status'),
        ('assigned_to'),
        ('lead_score'),
        ('priority'),
        ('qualification_status'),
        ('icp_evidence')
)
SELECT
    expected_roles.role_name,
    expected_columns.column_name,
    CASE
        WHEN role_row.oid IS NULL OR actual.column_name IS NULL THEN NULL
        ELSE has_column_privilege(
            role_row.oid, 'public.leads', expected_columns.column_name, 'INSERT'
        )
    END AS effective_insert,
    CASE
        WHEN role_row.oid IS NULL OR actual.column_name IS NULL THEN NULL
        ELSE has_column_privilege(
            role_row.oid, 'public.leads', expected_columns.column_name, 'UPDATE'
        )
    END AS effective_update
FROM expected_roles
CROSS JOIN expected_columns
LEFT JOIN pg_roles AS role_row
    ON role_row.rolname = expected_roles.role_name
LEFT JOIN information_schema.columns AS actual
    ON actual.table_schema = 'public'
   AND actual.table_name = 'leads'
   AND actual.column_name = expected_columns.column_name
ORDER BY expected_roles.role_name, expected_columns.column_name;

-- 7. Check direct table INSERT/UPDATE privileges on analysis and score history.
WITH expected_roles(role_name) AS (
    VALUES ('anon'), ('authenticated'), ('service_role')
),
expected_tables(table_name) AS (
    VALUES ('lead_analyses'), ('lead_scores')
)
SELECT
    expected_roles.role_name,
    expected_tables.table_name,
    CASE
        WHEN role_row.oid IS NULL OR relation.oid IS NULL THEN NULL
        ELSE has_table_privilege(role_row.oid, relation.oid, 'INSERT')
    END AS effective_insert,
    CASE
        WHEN role_row.oid IS NULL OR relation.oid IS NULL THEN NULL
        ELSE has_table_privilege(role_row.oid, relation.oid, 'UPDATE')
    END AS effective_table_update
FROM expected_roles
CROSS JOIN expected_tables
LEFT JOIN pg_roles AS role_row
    ON role_row.rolname = expected_roles.role_name
LEFT JOIN pg_class AS relation
    ON relation.oid = to_regclass(format('public.%I', expected_tables.table_name))
ORDER BY expected_roles.role_name, expected_tables.table_name;

-- 7a. Check column-level INSERT/UPDATE rights on score and analysis fields.
WITH expected_roles(role_name) AS (
    VALUES ('anon'), ('authenticated'), ('service_role')
)
SELECT
    expected_roles.role_name,
    actual.table_name,
    actual.column_name,
    CASE
        WHEN role_row.oid IS NULL THEN NULL
        ELSE has_column_privilege(
            role_row.oid,
            format('public.%I', actual.table_name),
            actual.column_name,
            'INSERT'
        )
    END AS effective_insert,
    CASE
        WHEN role_row.oid IS NULL THEN NULL
        ELSE has_column_privilege(
            role_row.oid,
            format('public.%I', actual.table_name),
            actual.column_name,
            'UPDATE'
        )
    END AS effective_update
FROM expected_roles
CROSS JOIN information_schema.columns AS actual
LEFT JOIN pg_roles AS role_row
    ON role_row.rolname = expected_roles.role_name
WHERE actual.table_schema = 'public'
  AND actual.table_name IN ('lead_analyses', 'lead_scores')
ORDER BY expected_roles.role_name, actual.table_name, actual.ordinal_position;

-- 8. Inspect score RPC existence, security mode, function settings, ACL,
-- and effective EXECUTE privilege.
WITH expected_function AS (
    SELECT to_regprocedure(
        'public.create_lead_score_once(uuid,uuid,integer,text,jsonb,text,boolean)'
    )::oid AS function_oid
),
expected_roles(role_name) AS (
    VALUES ('anon'), ('authenticated'), ('service_role')
)
SELECT
    expected_function.function_oid IS NOT NULL AS function_exists,
    expected_roles.role_name,
    proc.proowner::regrole AS function_owner,
    proc.prosecdef AS is_security_definer,
    proc.proconfig AS function_settings,
    proc.proacl AS function_acl,
    CASE
        WHEN role_row.oid IS NULL
          OR expected_function.function_oid IS NULL THEN NULL
        ELSE has_function_privilege(
            role_row.oid,
            expected_function.function_oid,
            'EXECUTE'
        )
    END AS effective_execute
FROM expected_function
CROSS JOIN expected_roles
LEFT JOIN pg_roles AS role_row
    ON role_row.rolname = expected_roles.role_name
LEFT JOIN pg_proc AS proc
    ON proc.oid = expected_function.function_oid
ORDER BY expected_roles.role_name;

-- 8a. Check RLS helper function configuration and execution rights.
WITH expected_function AS (
    SELECT to_regprocedure('public.current_org_id()')::oid AS function_oid
),
expected_roles(role_name) AS (
    VALUES ('anon'), ('authenticated'), ('service_role')
)
SELECT
    expected_function.function_oid IS NOT NULL AS function_exists,
    expected_roles.role_name,
    proc.proowner::regrole AS function_owner,
    proc.prosecdef AS is_security_definer,
    proc.proconfig AS function_settings,
    proc.proacl AS function_acl,
    CASE
        WHEN role_row.oid IS NULL
          OR expected_function.function_oid IS NULL THEN NULL
        ELSE has_function_privilege(
            role_row.oid,
            expected_function.function_oid,
            'EXECUTE'
        )
    END AS effective_execute
FROM expected_function
CROSS JOIN expected_roles
LEFT JOIN pg_roles AS role_row
    ON role_row.rolname = expected_roles.role_name
LEFT JOIN pg_proc AS proc
    ON proc.oid = expected_function.function_oid
ORDER BY expected_roles.role_name;

-- 9. Inspect activity INSERT rights and policy checks separately.
SELECT
    policyname,
    permissive,
    roles,
    cmd,
    qual AS using_expression,
    with_check AS with_check_expression
FROM pg_policies
WHERE schemaname = 'public'
  AND tablename = 'activities'
ORDER BY policyname;

-- 10. Inspect migration-defined idempotency and normalized duplicate indexes.
SELECT schemaname, tablename, indexname, indexdef
FROM pg_indexes
WHERE schemaname = 'public'
  AND indexname IN (
      'leads_org_email_lower_idx',
      'leads_org_phone_normalized_idx',
      'leads_org_website_normalized_idx',
      'lead_analyses_one_processing_per_lead_uidx',
      'lead_analyses_org_lead_created_idx',
      'lead_scores_org_lead_created_idx',
      'lead_scores_org_lead_fingerprint_uidx'
  )
ORDER BY tablename, indexname;
