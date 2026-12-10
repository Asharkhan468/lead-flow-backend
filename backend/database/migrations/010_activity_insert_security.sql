-- Activities are append-only and may only be created by an authenticated
-- member for their own organization, as the acting user, and for its leads.
-- Execute after 009_lead_api_grants.sql.

revoke insert on table public.activities from anon, public;
grant usage on schema public to authenticated;
grant insert on table public.activities to authenticated;

drop policy if exists activities_insert on public.activities;
create policy activities_insert on public.activities
for insert to authenticated
with check (
    organization_id = public.current_org_id()
    and actor_id = auth.uid()
    and exists (
        select 1
        from public.leads as lead
        where lead.id = activities.lead_id
          and lead.organization_id = activities.organization_id
    )
);
