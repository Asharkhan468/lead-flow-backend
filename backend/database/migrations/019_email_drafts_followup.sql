-- Extend email_drafts table for follow-up and human approval workflow.
-- Adds recipient, follow-up scheduling, send tracking, and provider metadata.
-- Execute after 018_assignment_notification_write_hardening.sql.

alter table public.email_drafts
    add column if not exists recipient text,
    add column if not exists next_follow_up_date timestamptz,
    add column if not exists sent_at timestamptz,
    add column if not exists provider_message_id text,
    add column if not exists error_details jsonb not null default '{}'::jsonb;

create index if not exists email_drafts_org_status_idx
    on public.email_drafts(organization_id, status);
create index if not exists email_drafts_lead_idx
    on public.email_drafts(lead_id);
create index if not exists email_drafts_next_follow_up_idx
    on public.email_drafts(next_follow_up_date)
    where next_follow_up_date is not null;

-- Extend the status check constraint to include follow-up workflow states.
do $$
begin
    if not exists (
        select 1
        from pg_constraint
        where conname = 'email_drafts_status_chk'
          and conrelid = 'public.email_drafts'::regclass
    ) then
        alter table public.email_drafts
            add constraint email_drafts_status_chk
            check (status in (
                'draft', 'pending_review', 'approved', 'rejected',
                'manually_sent', 'sent', 'simulated', 'failed'
            ));
    else
        -- Constraint exists; drop and recreate with expanded values.
        alter table public.email_drafts
            drop constraint email_drafts_status_chk;
        alter table public.email_drafts
            add constraint email_drafts_status_chk
            check (status in (
                'draft', 'pending_review', 'approved', 'rejected',
                'manually_sent', 'sent', 'simulated', 'failed'
            ));
    end if;
end;
$$;

-- RLS policies for email_drafts (org-scoped, consistent with migration 004).
drop policy if exists email_drafts_select on public.email_drafts;
create policy email_drafts_select on public.email_drafts
for select to authenticated
using (organization_id = public.current_org_id());

drop policy if exists email_drafts_insert on public.email_drafts;
create policy email_drafts_insert on public.email_drafts
for insert to authenticated
with check (organization_id = public.current_org_id());

drop policy if exists email_drafts_update on public.email_drafts;
create policy email_drafts_update on public.email_drafts
for update to authenticated
using (organization_id = public.current_org_id())
with check (organization_id = public.current_org_id());

-- Grants.
-- Follow the same hardening pattern as migration 015: revoke all from
-- non-service roles, then grant only the minimum required privileges.
-- The authenticated PostgREST role needs SELECT for read operations.
-- The service_role (trusted client) needs SELECT + INSERT + UPDATE because
-- all write operations use INSERT ... RETURNING / UPDATE ... RETURNING.
-- No DELETE is granted. No access is granted to anon or public.

revoke all on table public.email_drafts
from public, anon, authenticated;

grant select on table public.email_drafts
to authenticated;

grant select, insert, update on table public.email_drafts
to service_role;

notify pgrst, 'reload schema';
