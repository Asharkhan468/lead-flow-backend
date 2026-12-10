-- Module 4: Hard-delete authorization for leads.
-- The existing schema has no deleted_at column, so Module 4 preserves the
-- current database deletion strategy: owner/admin hard deletion only.
-- Execute manually in Supabase after review.

drop policy if exists leads_delete_admin on public.leads;
create policy leads_delete_admin on public.leads
for delete to authenticated
using (
    organization_id = public.current_org_id()
    and exists (
        select 1 from public.users
        where id = auth.uid()
          and is_active = true
          and role in ('owner', 'admin')
    )
);

drop index if exists public.leads_org_email_lower_idx;
create unique index leads_org_email_lower_idx
on public.leads (organization_id, lower(btrim(email)));

create index if not exists leads_org_company_idx
on public.leads (organization_id, company_name);

drop index if exists public.leads_org_phone_normalized_idx;
create unique index leads_org_phone_normalized_idx
on public.leads (
    organization_id,
    regexp_replace(coalesce(phone, ''), '[^0-9]', '', 'g')
)
where phone is not null and btrim(phone) <> '';

drop index if exists public.leads_org_website_normalized_idx;
create unique index leads_org_website_normalized_idx
on public.leads (
    organization_id,
    lower(rtrim(btrim(website), '/'))
)
where website is not null and btrim(website) <> '';
