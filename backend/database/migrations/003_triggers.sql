-- Reusable UTC updated_at trigger.

create or replace function public.set_updated_at()
returns trigger
language plpgsql
set search_path = public, pg_catalog
as $$
begin
    new.updated_at = timezone('utc', now());
    return new;
end;
$$;

do $$
declare
    table_name text;
begin
    foreach table_name in array array[
        'organizations',
        'users',
        'leads',
        'email_drafts',
        'automation_rules'
    ] loop
        execute format(
            'drop trigger if exists set_updated_at on public.%I',
            table_name
        );
        execute format(
            'create trigger set_updated_at before update on public.%I
             for each row execute function public.set_updated_at()',
            table_name
        );
    end loop;
end;
$$;
