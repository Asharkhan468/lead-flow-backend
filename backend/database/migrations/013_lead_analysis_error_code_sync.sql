-- Ensure error_code exists even when migration 011 was applied from an older
-- version, and refresh PostgREST's schema cache after the DDL.

alter table public.lead_analyses
    add column if not exists error_code text;

grant update (error_code)
    on table public.lead_analyses
    to authenticated;

notify pgrst, 'reload schema';
