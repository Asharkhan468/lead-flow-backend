-- Organization-scoped RLS. All policies verify public.users membership.

create or replace function public.current_org_id()
returns uuid
language sql
stable
security definer
set search_path = public, pg_temp
as $$
    select organization_id
    from public.users
    where id = auth.uid()
      and is_active = true
    limit 1
$$;

revoke execute on function public.current_org_id() from public;
grant execute on function public.current_org_id() to authenticated;

do $$
declare
    table_name text;
begin
    foreach table_name in array array[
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
    ] loop
        execute format('alter table public.%I enable row level security', table_name);
        execute format('alter table public.%I force row level security', table_name);
    end loop;
end;
$$;

-- Organizations: users may view only their own organization.
create policy organizations_select on public.organizations
for select to authenticated
using (id = public.current_org_id());

create policy organizations_update_admin on public.organizations
for update to authenticated
using (
    id = public.current_org_id()
    and exists (
        select 1 from public.users
        where id = auth.uid() and role = 'admin'
    )
)
with check (id = public.current_org_id());

-- Profiles
create policy users_select on public.users
for select to authenticated
using (organization_id = public.current_org_id());

create policy users_insert_admin on public.users
for insert to authenticated
with check (
    organization_id = public.current_org_id()
    and exists (
        select 1 from public.users
        where id = auth.uid() and role = 'admin'
    )
);

create policy users_update_admin on public.users
for update to authenticated
using (
    organization_id = public.current_org_id()
    and exists (
        select 1 from public.users
        where id = auth.uid() and role = 'admin'
    )
)
with check (organization_id = public.current_org_id());

create policy users_delete_admin on public.users
for delete to authenticated
using (
    organization_id = public.current_org_id()
    and id <> auth.uid()
    and exists (
        select 1 from public.users
        where id = auth.uid() and role = 'admin'
    )
);

-- Shared organization-owned tables: members may read/write operational records.
do $$
declare
    table_name text;
begin
    foreach table_name in array array[
        'leads',
        'lead_analyses',
        'lead_scores',
        'assignments',
        'email_drafts',
        'automation_rules'
    ] loop
        execute format(
            'create policy %I_select on public.%I for select to authenticated
             using (organization_id = public.current_org_id())',
            table_name || '_select', table_name
        );
        execute format(
            'create policy %I_insert on public.%I for insert to authenticated
             with check (organization_id = public.current_org_id())',
            table_name || '_insert', table_name
        );
        execute format(
            'create policy %I_update on public.%I for update to authenticated
             using (organization_id = public.current_org_id())
             with check (organization_id = public.current_org_id())',
            table_name || '_update', table_name
        );
    end loop;
end;
$$;

-- Activities are append-only for ordinary users.
create policy activities_select on public.activities
for select to authenticated
using (organization_id = public.current_org_id());

create policy activities_insert on public.activities
for insert to authenticated
with check (organization_id = public.current_org_id());

-- No update/delete policy is created for activities.

-- Notifications belong to the current user.
create policy notifications_select on public.notifications
for select to authenticated
using (
    organization_id = public.current_org_id()
    and user_id = auth.uid()
);

create policy notifications_insert_admin on public.notifications
for insert to authenticated
with check (
    organization_id = public.current_org_id()
    and exists (
        select 1 from public.users
        where id = auth.uid() and role in ('admin', 'manager')
    )
);

create policy notifications_update_owner on public.notifications
for update to authenticated
using (
    organization_id = public.current_org_id()
    and user_id = auth.uid()
)
with check (
    organization_id = public.current_org_id()
    and user_id = auth.uid()
);
