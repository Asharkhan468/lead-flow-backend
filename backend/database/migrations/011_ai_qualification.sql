-- Structured ICP evidence and tenant-scoped score/analysis persistence.
-- Existing organization RLS policies from 004 remain enabled and enforced.

alter table public.leads
    add column if not exists icp_evidence jsonb not null default '{}'::jsonb;

do $$
begin
    if not exists (
        select 1
        from pg_constraint
        where conname = 'leads_icp_evidence_object_chk'
          and conrelid = 'public.leads'::regclass
    ) then
        alter table public.leads
            add constraint leads_icp_evidence_object_chk
            check (jsonb_typeof(icp_evidence) = 'object');
    end if;
end;
$$;

alter table public.lead_analyses
    add column if not exists qualification text,
    add column if not exists buying_intent text,
    add column if not exists recommended_priority text,
    add column if not exists identified_problems jsonb not null default '[]'::jsonb,
    add column if not exists workflow_gaps jsonb not null default '[]'::jsonb,
    add column if not exists icp_score_snapshot jsonb,
    add column if not exists error_code text;

do $$
begin
    if not exists (
        select 1
        from pg_constraint
        where conname = 'lead_analyses_qualification_chk'
          and conrelid = 'public.lead_analyses'::regclass
    ) then
        alter table public.lead_analyses
            add constraint lead_analyses_qualification_chk
            check (qualification is null or qualification in (
                'qualified', 'needs_review', 'disqualified'
            ));
    end if;

    if not exists (
        select 1
        from pg_constraint
        where conname = 'lead_analyses_buying_intent_chk'
          and conrelid = 'public.lead_analyses'::regclass
    ) then
        alter table public.lead_analyses
            add constraint lead_analyses_buying_intent_chk
            check (buying_intent is null or buying_intent in (
                'high', 'medium', 'low', 'unknown'
            ));
    end if;

    if not exists (
        select 1
        from pg_constraint
        where conname = 'lead_analyses_recommended_priority_chk'
          and conrelid = 'public.lead_analyses'::regclass
    ) then
        alter table public.lead_analyses
            add constraint lead_analyses_recommended_priority_chk
            check (recommended_priority is null or recommended_priority in (
                'low', 'medium', 'high'
            ));
    end if;
end;
$$;

-- A partial unique index makes simultaneous analysis requests single-flight.
create unique index if not exists lead_analyses_one_processing_per_lead_uidx
    on public.lead_analyses(organization_id, lead_id)
    where analysis_status = 'processing';

create index if not exists lead_analyses_org_lead_created_idx
    on public.lead_analyses(organization_id, lead_id, created_at desc);
create index if not exists lead_scores_org_lead_created_idx
    on public.lead_scores(organization_id, lead_id, created_at desc);

-- A score or analysis is accessible only when its referenced lead is visible
-- under that lead's existing organization/assignment RLS rules.
drop policy if exists lead_analyses_select on public.lead_analyses;
create policy lead_analyses_select on public.lead_analyses
for select to authenticated
using (
    organization_id = public.current_org_id()
    and exists (
        select 1
        from public.leads as lead
        where lead.id = lead_analyses.lead_id
          and lead.organization_id = lead_analyses.organization_id
    )
);

drop policy if exists lead_analyses_insert on public.lead_analyses;
create policy lead_analyses_insert on public.lead_analyses
for insert to authenticated
with check (
    organization_id = public.current_org_id()
    and exists (
        select 1
        from public.leads as lead
        where lead.id = lead_analyses.lead_id
          and lead.organization_id = lead_analyses.organization_id
    )
);

drop policy if exists lead_analyses_update on public.lead_analyses;
create policy lead_analyses_update on public.lead_analyses
for update to authenticated
using (
    organization_id = public.current_org_id()
    and exists (
        select 1
        from public.leads as lead
        where lead.id = lead_analyses.lead_id
          and lead.organization_id = lead_analyses.organization_id
    )
)
with check (
    organization_id = public.current_org_id()
    and exists (
        select 1
        from public.leads as lead
        where lead.id = lead_analyses.lead_id
          and lead.organization_id = lead_analyses.organization_id
    )
);

drop policy if exists lead_scores_select on public.lead_scores;
create policy lead_scores_select on public.lead_scores
for select to authenticated
using (
    organization_id = public.current_org_id()
    and exists (
        select 1
        from public.leads as lead
        where lead.id = lead_scores.lead_id
          and lead.organization_id = lead_scores.organization_id
    )
);

drop policy if exists lead_scores_insert on public.lead_scores;
create policy lead_scores_insert on public.lead_scores
for insert to authenticated
with check (
    organization_id = public.current_org_id()
    and exists (
        select 1
        from public.leads as lead
        where lead.id = lead_scores.lead_id
          and lead.organization_id = lead_scores.organization_id
    )
);

-- No access is granted to anon or PUBLIC, and score history is append-only.
revoke all on table public.lead_analyses from anon, public, authenticated;
revoke all on table public.lead_scores from anon, public, authenticated;
grant usage on schema public to authenticated;
grant select, insert on table public.lead_analyses to authenticated;
grant update (
    analysis_status,
    qualification,
    buying_intent,
    recommended_priority,
    summary,
    extracted_requirements,
    intent_indicators,
    identified_problems,
    workflow_gaps,
    missing_information,
    suggested_next_action,
    confidence,
    icp_score_snapshot,
    raw_result,
    error_code
) on table public.lead_analyses to authenticated;
grant select, insert on table public.lead_scores to authenticated;
