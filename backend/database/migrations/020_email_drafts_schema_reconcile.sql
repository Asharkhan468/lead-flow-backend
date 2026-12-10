-- Consolidated migration: reconcile email_drafts schema with Module 6 implementation.
-- Adds all columns referenced by follow_up_repository.py and EmailDraft models that
-- are missing from the actual table. Idempotent; safe to re-apply.
--
-- Missing columns added:
--   recipient          text              -- INSERT/SELECT/UPDATE (create, edit, read)
--   sent_at            timestamptz       -- UPDATE/SELECT (mark_sent, read)
--   provider_message_id text             -- UPDATE/SELECT (mark_sent, read)
--   error_details       jsonb            -- UPDATE/SELECT (reject_draft, mark_failed, read)
--
-- Status constraint extended to include: sent, simulated, failed.
-- RLS policies preserved (organization-scoped via public.current_org_id()).
-- Least-privilege grants preserved. No DELETE granted.

-- =========================================================
-- 1. Add missing columns (idempotent)
-- =========================================================

alter table public.email_drafts
    add column if not exists recipient text,
    add column if not exists sent_at timestamptz,
    add column if not exists provider_message_id text,
    add column if not exists error_details jsonb not null default '{}'::jsonb;

-- =========================================================
-- 2. Extend status check constraint to include follow-up states
-- =========================================================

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

-- =========================================================
-- 3. Indexes (idempotent)
-- =========================================================

create index if not exists email_drafts_org_status_idx
    on public.email_drafts(organization_id, status);
create index if not exists email_drafts_next_follow_up_idx
    on public.email_drafts(next_follow_up_date)
    where next_follow_up_date is not null;

-- =========================================================
-- 4. RLS policies (org-scoped, preserve existing architecture)
-- =========================================================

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

-- =========================================================
-- 5. Grants (least privilege, no anon/public, no DELETE)
-- =========================================================

revoke all on table public.email_drafts
from public, anon, authenticated;

grant select on table public.email_drafts
to authenticated;

grant select, insert, update on table public.email_drafts
to service_role;

-- =========================================================
-- 6. PostgREST schema cache refresh
-- =========================================================

notify pgrst, 'reload schema';
