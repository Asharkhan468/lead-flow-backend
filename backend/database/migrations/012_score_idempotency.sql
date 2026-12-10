-- Prevent duplicate score snapshots when recalculation requests race.
-- Existing rows remain intact and use NULL until a new snapshot is inserted.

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

revoke all on function public.create_lead_score_once(
    uuid, uuid, integer, text, jsonb, text, boolean
) from public, anon;
grant execute on function public.create_lead_score_once(
    uuid, uuid, integer, text, jsonb, text, boolean
) to authenticated;

notify pgrst, 'reload schema';
