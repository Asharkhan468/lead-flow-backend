-- Fictional development-only seed data.
-- This script intentionally inserts no auth.users records.
-- Create an auth user first, then add public.users for that real auth UUID.

insert into public.organizations (
    id, name, slug, industry, website, company_size, subscription_plan, settings
) values (
    '10000000-0000-0000-0000-000000000001',
    'Example Marketing Studio',
    'example-marketing-studio',
    'Digital Marketing',
    'https://example.invalid',
    '11-50',
    'free',
    '{"demo": true}'::jsonb
) on conflict (id) do update set
    name = excluded.name,
    slug = excluded.slug,
    settings = excluded.settings;

-- Replace this placeholder UUID only in development after creating a real Auth user.
-- The identity below is an intentionally invalid public profile reference unless
-- a matching auth.users row exists.
do $$
declare
    auth_user_id uuid := '20000000-0000-0000-0000-000000000001';
    org_id uuid := '10000000-0000-0000-0000-000000000001';
begin
    if exists (select 1 from auth.users where id = auth_user_id) then
        insert into public.users (
            id, organization_id, email, full_name, role
        ) values (
            auth_user_id,
            org_id,
            'demo-admin@example.invalid',
            'Demo Administrator',
            'admin'
        ) on conflict (id) do update set
            organization_id = excluded.organization_id,
            email = excluded.email,
            role = excluded.role;
    end if;
end;
$$;

insert into public.leads (
    id, organization_id, full_name, email, phone, company_name,
    industry, employee_count, service_required, monthly_budget,
    requirements, urgency, lead_source, qualification_status,
    lead_score, priority, status, contact_consent
) values (
    '30000000-0000-0000-0000-000000000001',
    '10000000-0000-0000-0000-000000000001',
    'Fictional Prospect',
    'prospect@example.invalid',
    '+1-555-0100',
    'Example Prospect Company',
    'SaaS',
    25,
    'Performance marketing',
    5000.00,
    'Generate qualified demo pipeline',
    'medium',
    'demo',
    'qualified',
    82,
    'high',
    'new',
    true
) on conflict (id) do nothing;

insert into public.lead_analyses (
    id, organization_id, lead_id, provider, model, summary,
    extracted_requirements, intent_indicators, missing_information,
    suggested_next_action, confidence, analysis_status, raw_result
) values (
    '40000000-0000-0000-0000-000000000001',
    '10000000-0000-0000-0000-000000000001',
    '30000000-0000-0000-0000-000000000001',
    'demo-provider',
    'fictional-v1',
    'Fictional demo analysis generated for development testing.',
    '{"service": "performance marketing"}'::jsonb,
    '{"intent": "high"}'::jsonb,
    '["customer timeline"]'::jsonb,
    'Schedule a fictional discovery call.',
    0.82,
    'completed',
    '{"demo": true}'::jsonb
) on conflict (id) do nothing;

insert into public.lead_scores (
    id, organization_id, lead_id, total_score, priority,
    criteria_breakdown, scoring_version, is_complete
) values (
    '50000000-0000-0000-0000-000000000001',
    '10000000-0000-0000-0000-000000000001',
    '30000000-0000-0000-0000-000000000001',
    82,
    'high',
    '{"budget": 25, "urgency": 20, "fit": 37, "unknown": ["timeline"]}'::jsonb,
    'demo-v1',
    true
) on conflict (id) do nothing;

insert into public.activities (
    id, organization_id, lead_id, event_type, description, details
) values (
    '60000000-0000-0000-0000-000000000001',
    '10000000-0000-0000-0000-000000000001',
    '30000000-0000-0000-0000-000000000001',
    'lead_created',
    'Fictional lead created by the demo seed script.',
    '{"source": "seed", "demo": true}'::jsonb
) on conflict (id) do nothing;
