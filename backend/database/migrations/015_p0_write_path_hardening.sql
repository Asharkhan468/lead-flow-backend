
-- Route trusted mutations through FastAPI.
-- Authenticated PostgREST users retain read access subject to RLS,
-- but cannot write protected or workflow-owned data.

BEGIN;

-- =========================================================
-- 1. ORGANIZATION SECURITY FUNCTION
-- =========================================================

CREATE OR REPLACE FUNCTION public.current_org_id()
RETURNS uuid
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $function$
    SELECT member.organization_id
    FROM public.users AS member
    WHERE member.id = auth.uid()
      AND member.is_active = true
    LIMIT 1
$function$;

ALTER FUNCTION public.current_org_id() OWNER TO postgres;

REVOKE ALL ON FUNCTION public.current_org_id()
FROM public, anon, authenticated, service_role;

GRANT EXECUTE ON FUNCTION public.current_org_id()
TO authenticated;


-- =========================================================
-- 2. LEADS TABLE PERMISSIONS
-- =========================================================

REVOKE INSERT, UPDATE ON TABLE public.leads
FROM public, anon, authenticated;

REVOKE INSERT (
    id,
    organization_id,
    full_name,
    email,
    phone,
    company_name,
    website,
    industry,
    employee_count,
    service_required,
    monthly_budget,
    currency,
    requirements,
    urgency,
    lead_source,
    qualification_status,
    lead_score,
    priority,
    status,
    assigned_to,
    contact_consent,
    icp_evidence,
    created_at,
    updated_at
), UPDATE (
    id,
    organization_id,
    full_name,
    email,
    phone,
    company_name,
    website,
    industry,
    employee_count,
    service_required,
    monthly_budget,
    currency,
    requirements,
    urgency,
    lead_source,
    qualification_status,
    lead_score,
    priority,
    status,
    assigned_to,
    contact_consent,
    icp_evidence,
    created_at,
    updated_at
)
ON TABLE public.leads
FROM public, anon, authenticated;

GRANT SELECT, DELETE ON TABLE public.leads
TO authenticated;

GRANT SELECT, INSERT, UPDATE ON TABLE public.leads
TO service_role;


-- =========================================================
-- 3. LEADS RLS POLICY
-- =========================================================

DROP POLICY IF EXISTS leads_select ON public.leads;

CREATE POLICY leads_select
ON public.leads
FOR SELECT
TO authenticated
USING (
    organization_id = public.current_org_id()
    AND EXISTS (
        SELECT 1
        FROM public.users AS member
        WHERE member.id = auth.uid()
          AND member.organization_id = leads.organization_id
          AND member.is_active = true
          AND (
              member.role IN ('owner', 'admin', 'manager')
              OR (
                  member.role IN ('sales_rep', 'sales_agent')
                  AND leads.assigned_to = auth.uid()
              )
          )
    )
);


-- =========================================================
-- 4. LEAD ANALYSES PERMISSIONS
-- =========================================================

REVOKE ALL ON TABLE public.lead_analyses
FROM public, anon, authenticated;

REVOKE INSERT (
    id,
    organization_id,
    lead_id,
    provider,
    model,
    summary,
    extracted_requirements,
    intent_indicators,
    missing_information,
    suggested_next_action,
    confidence,
    analysis_status,
    raw_result,
    qualification,
    buying_intent,
    recommended_priority,
    identified_problems,
    workflow_gaps,
    icp_score_snapshot,
    error_code,
    created_at
), UPDATE (
    id,
    organization_id,
    lead_id,
    provider,
    model,
    summary,
    extracted_requirements,
    intent_indicators,
    missing_information,
    suggested_next_action,
    confidence,
    analysis_status,
    raw_result,
    qualification,
    buying_intent,
    recommended_priority,
    identified_problems,
    workflow_gaps,
    icp_score_snapshot,
    error_code,
    created_at
)
ON TABLE public.lead_analyses
FROM public, anon, authenticated;

GRANT SELECT ON TABLE public.lead_analyses
TO authenticated;

GRANT SELECT, INSERT, UPDATE ON TABLE public.lead_analyses
TO service_role;


-- =========================================================
-- 5. LEAD ANALYSES RLS POLICY
-- =========================================================

DROP POLICY IF EXISTS lead_analyses_insert
ON public.lead_analyses;

DROP POLICY IF EXISTS lead_analyses_update
ON public.lead_analyses;

DROP POLICY IF EXISTS lead_analyses_select
ON public.lead_analyses;

CREATE POLICY lead_analyses_select
ON public.lead_analyses
FOR SELECT
TO authenticated
USING (
    organization_id = public.current_org_id()
    AND EXISTS (
        SELECT 1
        FROM public.leads AS lead
        WHERE lead.id = lead_analyses.lead_id
          AND lead.organization_id = lead_analyses.organization_id
    )
);


-- =========================================================
-- 6. LEAD SCORES PERMISSIONS
-- =========================================================

REVOKE ALL ON TABLE public.lead_scores
FROM public, anon, authenticated;

REVOKE INSERT (
    id,
    organization_id,
    lead_id,
    total_score,
    priority,
    criteria_breakdown,
    scoring_version,
    is_complete,
    score_fingerprint,
    created_at
), UPDATE (
    id,
    organization_id,
    lead_id,
    total_score,
    priority,
    criteria_breakdown,
    scoring_version,
    is_complete,
    score_fingerprint,
    created_at
)
ON TABLE public.lead_scores
FROM public, anon, authenticated;

GRANT SELECT ON TABLE public.lead_scores
TO authenticated;

GRANT SELECT, INSERT ON TABLE public.lead_scores
TO service_role;


-- =========================================================
-- 7. LEAD SCORES RLS POLICY
-- =========================================================

DROP POLICY IF EXISTS lead_scores_insert
ON public.lead_scores;

DROP POLICY IF EXISTS lead_scores_select
ON public.lead_scores;

CREATE POLICY lead_scores_select
ON public.lead_scores
FOR SELECT
TO authenticated
USING (
    organization_id = public.current_org_id()
    AND EXISTS (
        SELECT 1
        FROM public.leads AS lead
        WHERE lead.id = lead_scores.lead_id
          AND lead.organization_id = lead_scores.organization_id
    )
);


-- =========================================================
-- 8. SECURE LEAD SCORE RPC
-- =========================================================

REVOKE ALL ON FUNCTION public.create_lead_score_once(
    uuid,
    uuid,
    integer,
    text,
    jsonb,
    text,
    boolean
)
FROM public, anon, authenticated;

GRANT EXECUTE ON FUNCTION public.create_lead_score_once(
    uuid,
    uuid,
    integer,
    text,
    jsonb,
    text,
    boolean
)
TO service_role;


-- =========================================================
-- 9. ACTIVITIES PERMISSIONS
-- =========================================================

REVOKE INSERT, UPDATE, DELETE
ON TABLE public.activities
FROM public, anon, authenticated;

REVOKE INSERT (
    id,
    organization_id,
    lead_id,
    actor_id,
    event_type,
    description,
    details,
    created_at
)
ON TABLE public.activities
FROM public, anon, authenticated;

REVOKE UPDATE (
    id,
    organization_id,
    lead_id,
    actor_id,
    event_type,
    description,
    details,
    created_at
)
ON TABLE public.activities
FROM public, anon, authenticated;

GRANT INSERT ON TABLE public.activities
TO service_role;


-- =========================================================
-- 10. ACTIVITIES RLS POLICY
-- =========================================================

DROP POLICY IF EXISTS activities_insert
ON public.activities;

CREATE POLICY activities_insert
ON public.activities
FOR INSERT
TO authenticated
WITH CHECK (
    organization_id = public.current_org_id()
    AND actor_id = auth.uid()
    AND EXISTS (
        SELECT 1
        FROM public.leads AS lead
        WHERE lead.id = activities.lead_id
          AND lead.organization_id = activities.organization_id
    )
);


-- =========================================================
-- 11. SCHEMA ACCESS AND POSTGREST RELOAD
-- =========================================================

GRANT USAGE ON SCHEMA public TO service_role;

NOTIFY pgrst, 'reload schema';

COMMIT;
