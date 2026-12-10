-- Indexes for tenant isolation and common LeadFlow query patterns.

create index if not exists organizations_slug_idx on public.organizations(slug);

create index if not exists users_organization_idx on public.users(organization_id);
create index if not exists users_email_idx on public.users(email);

create index if not exists leads_organization_idx on public.leads(organization_id);
create index if not exists leads_email_idx on public.leads(email);
create index if not exists leads_status_idx on public.leads(status);
create index if not exists leads_priority_idx on public.leads(priority);
create index if not exists leads_qualification_status_idx on public.leads(qualification_status);
create index if not exists leads_assigned_to_idx on public.leads(assigned_to);
create index if not exists leads_created_at_idx on public.leads(created_at desc);
create index if not exists leads_org_status_idx on public.leads(organization_id, status);
create index if not exists leads_org_priority_idx on public.leads(organization_id, priority);
create index if not exists leads_org_created_idx on public.leads(organization_id, created_at desc);

create index if not exists lead_analyses_lead_idx on public.lead_analyses(lead_id);
create index if not exists lead_analyses_org_lead_idx on public.lead_analyses(organization_id, lead_id);
create index if not exists lead_scores_lead_idx on public.lead_scores(lead_id);
create index if not exists lead_scores_org_lead_idx on public.lead_scores(organization_id, lead_id);
create index if not exists activities_lead_idx on public.activities(lead_id);
create index if not exists activities_org_lead_idx on public.activities(organization_id, lead_id);
create index if not exists assignments_lead_idx on public.assignments(lead_id);
create index if not exists assignments_org_lead_idx on public.assignments(organization_id, lead_id);
create index if not exists email_drafts_lead_idx on public.email_drafts(lead_id);
create index if not exists automation_rules_org_idx on public.automation_rules(organization_id);
create index if not exists notifications_user_idx on public.notifications(user_id);
create index if not exists notifications_org_user_idx on public.notifications(organization_id, user_id);
