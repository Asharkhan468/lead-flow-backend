-- Reconcile qualification schema drift without restoring authenticated write
-- access removed by the trusted-write hardening migration.
-- Existing lead, score, and analysis rows are retained.

begin;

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

alter table public.lead_scores
    add column if not exists score_fingerprint text;

create or replace function public.set_lead_score_fingerprint()
returns trigger
language plpgsql
set search_path = ''
as $function$
begin
    new.score_fingerprint := md5(
        jsonb_build_object(
            'total_score', new.total_score,
            'priority', new.priority,
            'criteria_breakdown', new.criteria_breakdown,
            'scoring_version', new.scoring_version,
            'is_complete', new.is_complete
        )::text
    );
    return new;
end;
$function$;

drop trigger if exists lead_scores_set_fingerprint on public.lead_scores;
create trigger lead_scores_set_fingerprint
before insert on public.lead_scores
for each row
execute function public.set_lead_score_fingerprint();

create unique index if not exists lead_scores_org_lead_fingerprint_uidx
    on public.lead_scores(organization_id, lead_id, score_fingerprint)
    where score_fingerprint is not null;

create index if not exists lead_analyses_org_lead_created_idx
    on public.lead_analyses(organization_id, lead_id, created_at desc);
create index if not exists lead_scores_org_lead_created_idx
    on public.lead_scores(organization_id, lead_id, created_at desc);

create or replace function public.create_lead_score_once(
    p_organization_id uuid,
    p_lead_id uuid,
    p_total_score integer,
    p_priority text,
    p_criteria_breakdown jsonb,
    p_scoring_version text,
    p_is_complete boolean
)
returns setof public.lead_scores
language plpgsql
security invoker
set search_path = ''
as $function$
declare
    requested_fingerprint text;
begin
    requested_fingerprint := md5(
        jsonb_build_object(
            'total_score', p_total_score,
            'priority', p_priority,
            'criteria_breakdown', p_criteria_breakdown,
            'scoring_version', p_scoring_version,
            'is_complete', p_is_complete
        )::text
    );

    insert into public.lead_scores (
        organization_id,
        lead_id,
        total_score,
        priority,
        criteria_breakdown,
        scoring_version,
        is_complete
    )
    values (
        p_organization_id,
        p_lead_id,
        p_total_score,
        p_priority,
        p_criteria_breakdown,
        p_scoring_version,
        p_is_complete
    )
    on conflict (organization_id, lead_id, score_fingerprint)
        where score_fingerprint is not null
        do nothing;

    return query
    select score.*
    from public.lead_scores as score
    where score.organization_id = p_organization_id
      and score.lead_id = p_lead_id
      and score.score_fingerprint = requested_fingerprint
    limit 1;
end;
$function$;

alter table public.lead_analyses enable row level security;
alter table public.lead_analyses force row level security;
alter table public.lead_scores enable row level security;
alter table public.lead_scores force row level security;

drop policy if exists lead_analyses_insert on public.lead_analyses;
drop policy if exists lead_analyses_update on public.lead_analyses;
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

drop policy if exists lead_scores_insert on public.lead_scores;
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

grant usage on schema public to authenticated, service_role;

revoke all on table public.lead_analyses from public, anon, authenticated;
grant select on table public.lead_analyses to authenticated;
grant select, insert, update on table public.lead_analyses to service_role;

revoke all on table public.lead_scores from public, anon, authenticated;
grant select on table public.lead_scores to authenticated;
grant select, insert on table public.lead_scores to service_role;

revoke all on function public.create_lead_score_once(
    uuid, uuid, integer, text, jsonb, text, boolean
) from public, anon, authenticated;
grant execute on function public.create_lead_score_once(
    uuid, uuid, integer, text, jsonb, text, boolean
) to service_role;

notify pgrst, 'reload schema';

commit;
