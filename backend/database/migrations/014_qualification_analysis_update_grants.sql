-- fail_stale_processing and failed-analysis persistence update only these
-- columns. Keep the existing organization-scoped RLS policy authoritative.

grant update (analysis_status, error_code)
    on table public.lead_analyses
    to authenticated;
