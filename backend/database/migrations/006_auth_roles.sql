-- Module 3: Expand public.users roles without orphaning existing Module 2 data.
-- Execute manually in Supabase SQL Editor after review.

alter table public.users drop constraint if exists users_role_check;
alter table public.users
    add constraint users_role_check
    check (role in ('owner', 'admin', 'manager', 'sales_rep', 'sales_agent'));

-- RLS role compatibility: owner is granted in RLS wherever admin was granted.
drop policy if exists organizations_update_admin on public.organizations;
create policy organizations_update_admin on public.organizations
for update to authenticated
using (
    id = public.current_org_id()
    and exists (
        select 1 from public.users
        where id = auth.uid() and role in ('owner', 'admin')
    )
)
with check (id = public.current_org_id());

drop policy if exists users_insert_admin on public.users;
create policy users_insert_admin on public.users
for insert to authenticated
with check (
    organization_id = public.current_org_id()
    and exists (
        select 1 from public.users
        where id = auth.uid() and role in ('owner', 'admin')
    )
);

drop policy if exists users_update_admin on public.users;
create policy users_update_admin on public.users
for update to authenticated
using (
    organization_id = public.current_org_id()
    and exists (
        select 1 from public.users
        where id = auth.uid() and role in ('owner', 'admin')
    )
)
with check (organization_id = public.current_org_id());

drop policy if exists users_delete_admin on public.users;
create policy users_delete_admin on public.users
for delete to authenticated
using (
    organization_id = public.current_org_id()
    and id <> auth.uid()
    and exists (
        select 1 from public.users
        where id = auth.uid() and role in ('owner', 'admin')
    )
);

-- Notification administration remains owner/admin compatible.
drop policy if exists notifications_insert_admin on public.notifications;
create policy notifications_insert_admin on public.notifications
for insert to authenticated
with check (
    organization_id = public.current_org_id()
    and exists (
        select 1 from public.users
        where id = auth.uid() and role in ('owner', 'admin', 'manager')
    )
);

-- Secure first-organization synchronization from Supabase Auth.
create or replace function public.handle_new_auth_user()
returns trigger
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
    organization_id uuid;
    organization_name text;
begin
    if exists (select 1 from public.users where id = new.id) then
        return new;
    end if;
    organization_name := nullif(btrim(coalesce(new.raw_user_meta_data->>'organization_name', '')), '');
    if organization_name is null then
        organization_name := 'Personal Organization';
    end if;
    insert into public.organizations (name)
    values (organization_name)
    returning id into organization_id;
    insert into public.users (id, organization_id, email, full_name, role)
    values (
        new.id,
        organization_id,
        coalesce(new.email, ''),
        nullif(btrim(coalesce(new.raw_user_meta_data->>'full_name', '')), ''),
        'owner'
    );
    return new;
end;
$$;

revoke execute on function public.handle_new_auth_user() from public;
revoke execute on function public.handle_new_auth_user() from authenticated;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
after insert on auth.users
for each row execute function public.handle_new_auth_user();
