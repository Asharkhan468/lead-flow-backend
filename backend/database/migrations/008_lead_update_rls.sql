-- Restrict lead updates at the database layer as well as in the API.
-- Execute manually in Supabase SQL Editor after review.
--
-- Owners, admins, and managers can update leads in their organization.
-- Sales reps/agents can update only leads assigned to themselves, and the
-- WITH CHECK clause prevents them from changing or clearing that assignment.

drop policy if exists leads_update on public.leads;

create policy leads_update on public.leads
for update to authenticated
using (
    organization_id = public.current_org_id()
    and (
        exists (
            select 1
            from public.users u
            where u.id = auth.uid()
              and u.is_active = true
              and u.role in ('owner', 'admin', 'manager')
        )
        or (
            assigned_to = auth.uid()
            and exists (
                select 1
                from public.users u
                where u.id = auth.uid()
                  and u.is_active = true
                  and u.role in ('sales_rep', 'sales_agent')
            )
        )
    )
)
with check (
    organization_id = public.current_org_id()
    and (
        exists (
            select 1
            from public.users u
            where u.id = auth.uid()
              and u.is_active = true
              and u.role in ('owner', 'admin', 'manager')
        )
        or (
            assigned_to = auth.uid()
            and exists (
                select 1
                from public.users u
                where u.id = auth.uid()
                  and u.is_active = true
                  and u.role in ('sales_rep', 'sales_agent')
            )
        )
    )
);
