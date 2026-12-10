-- Assignment rules for automatic lead routing.
-- Organization-scoped rules with priority, eligible agents, and routing conditions.
-- Execute after 016_p0_permission_alignment.sql.

create table if not exists public.assignment_rules (
    id uuid primary key default gen_random_uuid(),
    organization_id uuid not null references public.organizations(id) on delete restrict,
    name text not null check (btrim(name) <> ''),
    description text,
    rule_type text not null check (btrim(rule_type) <> ''),
    conditions jsonb not null default '{}'::jsonb,
    eligible_agent_ids uuid[] not null default '{}'::uuid[],
    priority integer not null default 0 check (priority >= 0),
    is_enabled boolean not null default true,
    created_by uuid references public.users(id) on delete set null,
    created_at timestamptz not null default timezone('utc', now()),
    updated_at timestamptz not null default timezone('utc', now()),
    foreign key (created_by, organization_id)
        references public.users(id, organization_id) on delete set null
);

create index if not exists assignment_rules_org_idx
    on public.assignment_rules(organization_id);
create index if not exists assignment_rules_org_enabled_idx
    on public.assignment_rules(organization_id, is_enabled);
create index if not exists assignment_rules_org_priority_idx
    on public.assignment_rules(organization_id, priority desc);

alter table public.assignment_rules enable row level security;
alter table public.assignment_rules force row level security;

create policy assignment_rules_select on public.assignment_rules
for select to authenticated
using (organization_id = public.current_org_id());

create policy assignment_rules_insert_admin on public.assignment_rules
for insert to authenticated
with check (
    organization_id = public.current_org_id()
    and exists (
        select 1 from public.users
        where id = auth.uid() and role in ('admin', 'manager') and is_active = true
    )
);

create policy assignment_rules_update_admin on public.assignment_rules
for update to authenticated
using (
    organization_id = public.current_org_id()
    and exists (
        select 1 from public.users
        where id = auth.uid() and role in ('admin', 'manager') and is_active = true
    )
)
with check (organization_id = public.current_org_id());

revoke all on table public.assignment_rules from anon, public, authenticated;
grant select on table public.assignment_rules to authenticated;
grant insert, update on table public.assignment_rules to service_role;

notify pgrst, 'reload schema';
