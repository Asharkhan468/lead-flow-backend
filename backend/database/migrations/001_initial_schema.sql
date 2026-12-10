-- LeadFlow AI Module 2: Initial schema
-- Execute in Supabase SQL Editor or through the Supabase migration CLI.
-- Supabase Auth users must already exist before inserting public.users rows.

create extension if not exists pgcrypto;

create table if not exists public.organizations (
    id uuid primary key default gen_random_uuid(),
    name text not null check (btrim(name) <> ''),
    slug text unique check (slug is null or btrim(slug) <> ''),
    industry text,
    website text,
    company_size text,
    subscription_plan text not null default 'free',
    is_active boolean not null default true,
    settings jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default timezone('utc', now()),
    updated_at timestamptz not null default timezone('utc', now())
);

create table if not exists public.users (
    id uuid primary key references auth.users(id) on delete restrict,
    organization_id uuid not null references public.organizations(id) on delete restrict,
    email text not null check (btrim(email) <> ''),
    full_name text,
    role text not null default 'sales_agent'
        check (role in ('admin', 'manager', 'sales_agent')),
    is_active boolean not null default true,
    created_at timestamptz not null default timezone('utc', now()),
    updated_at timestamptz not null default timezone('utc', now()),
    unique (id, organization_id)
);

create table if not exists public.leads (
    id uuid primary key default gen_random_uuid(),
    organization_id uuid not null references public.organizations(id) on delete restrict,
    full_name text not null check (btrim(full_name) <> ''),
    email text not null check (btrim(email) <> ''),
    phone text,
    company_name text,
    website text,
    industry text,
    employee_count integer check (employee_count is null or employee_count >= 0),
    service_required text,
    monthly_budget numeric(14,2) check (monthly_budget is null or monthly_budget >= 0),
    currency text not null default 'USD',
    requirements text,
    urgency text,
    lead_source text,
    qualification_status text not null default 'pending'
        check (qualification_status in ('pending', 'qualified', 'needs_review', 'disqualified')),
    lead_score integer not null default 0 check (lead_score between 0 and 100),
    priority text not null default 'unclassified'
        check (priority in ('unclassified', 'low', 'medium', 'high')),
    status text not null default 'new'
        check (status in ('new', 'analyzing', 'contacted', 'follow_up', 'meeting', 'won', 'lost')),
    assigned_to uuid,
    contact_consent boolean not null default false,
    created_at timestamptz not null default timezone('utc', now()),
    updated_at timestamptz not null default timezone('utc', now()),
    unique (id, organization_id),
    foreign key (assigned_to, organization_id)
        references public.users(id, organization_id) on delete set null
);

create table if not exists public.lead_analyses (
    id uuid primary key default gen_random_uuid(),
    organization_id uuid not null references public.organizations(id) on delete restrict,
    lead_id uuid not null,
    provider text,
    model text,
    summary text,
    extracted_requirements jsonb not null default '{}'::jsonb,
    intent_indicators jsonb not null default '{}'::jsonb,
    missing_information jsonb not null default '[]'::jsonb,
    suggested_next_action text,
    confidence numeric(5,4) check (confidence is null or confidence between 0 and 1),
    analysis_status text,
    raw_result jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default timezone('utc', now()),
    foreign key (lead_id, organization_id)
        references public.leads(id, organization_id) on delete cascade
);

create table if not exists public.lead_scores (
    id uuid primary key default gen_random_uuid(),
    organization_id uuid not null references public.organizations(id) on delete restrict,
    lead_id uuid not null,
    total_score integer check (total_score is null or total_score between 0 and 100),
    priority text check (priority is null or priority in ('unclassified', 'low', 'medium', 'high')),
    criteria_breakdown jsonb not null default '{}'::jsonb,
    scoring_version text,
    is_complete boolean not null default false,
    created_at timestamptz not null default timezone('utc', now()),
    foreign key (lead_id, organization_id)
        references public.leads(id, organization_id) on delete cascade
);

create table if not exists public.assignments (
    id uuid primary key default gen_random_uuid(),
    organization_id uuid not null references public.organizations(id) on delete restrict,
    lead_id uuid not null,
    assigned_to uuid,
    assigned_by uuid,
    assignment_reason text,
    created_at timestamptz not null default timezone('utc', now()),
    foreign key (lead_id, organization_id)
        references public.leads(id, organization_id) on delete cascade,
    foreign key (assigned_to, organization_id)
        references public.users(id, organization_id) on delete set null,
    foreign key (assigned_by, organization_id)
        references public.users(id, organization_id) on delete set null
);

create table if not exists public.activities (
    id uuid primary key default gen_random_uuid(),
    organization_id uuid not null references public.organizations(id) on delete restrict,
    lead_id uuid not null,
    actor_id uuid,
    event_type text not null,
    description text,
    details jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default timezone('utc', now()),
    foreign key (lead_id, organization_id)
        references public.leads(id, organization_id) on delete cascade,
    foreign key (actor_id, organization_id)
        references public.users(id, organization_id) on delete set null
);

create table if not exists public.email_drafts (
    id uuid primary key default gen_random_uuid(),
    organization_id uuid not null references public.organizations(id) on delete restrict,
    lead_id uuid not null,
    subject text,
    body text,
    tone text,
    status text not null default 'draft'
        check (status in ('draft', 'pending_review', 'approved', 'rejected', 'manually_sent')),
    created_by uuid,
    approved_by uuid,
    approved_at timestamptz,
    created_at timestamptz not null default timezone('utc', now()),
    updated_at timestamptz not null default timezone('utc', now()),
    foreign key (lead_id, organization_id)
        references public.leads(id, organization_id) on delete cascade,
    foreign key (created_by, organization_id)
        references public.users(id, organization_id) on delete set null,
    foreign key (approved_by, organization_id)
        references public.users(id, organization_id) on delete set null
);

create table if not exists public.automation_rules (
    id uuid primary key default gen_random_uuid(),
    organization_id uuid not null references public.organizations(id) on delete restrict,
    name text not null check (btrim(name) <> ''),
    description text,
    trigger_type text,
    conditions jsonb not null default '{}'::jsonb,
    actions jsonb not null default '{}'::jsonb,
    is_enabled boolean not null default false,
    created_by uuid,
    created_at timestamptz not null default timezone('utc', now()),
    updated_at timestamptz not null default timezone('utc', now()),
    foreign key (created_by, organization_id)
        references public.users(id, organization_id) on delete set null
);

create table if not exists public.notifications (
    id uuid primary key default gen_random_uuid(),
    organization_id uuid not null references public.organizations(id) on delete restrict,
    user_id uuid not null,
    notification_type text,
    title text not null,
    message text,
    payload jsonb not null default '{}'::jsonb,
    is_read boolean not null default false,
    read_at timestamptz,
    created_at timestamptz not null default timezone('utc', now()),
    foreign key (user_id, organization_id)
        references public.users(id, organization_id) on delete cascade
);
