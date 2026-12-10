-- Supabase SQL table privileges are required in addition to RLS policies.
-- These grants allow the authenticated PostgREST role to perform the lead API
-- operations; existing RLS policies continue to enforce tenant and role rules.
-- Execute manually in Supabase SQL Editor after review.

grant usage on schema public to authenticated;
grant execute on function public.current_org_id() to authenticated;

grant select
on table public.users
to authenticated;

grant select, insert, update, delete
on table public.leads
to authenticated;

grant insert
on table public.activities
to authenticated;
