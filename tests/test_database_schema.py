"""Static checks for database migration consistency."""

from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = ROOT / "backend" / "database" / "migrations"


def test_required_migration_files_exist() -> None:
    expected = [
        "001_initial_schema.sql",
        "002_indexes.sql",
        "003_triggers.sql",
        "004_rls_policies.sql",
        "005_seed_demo_data.sql",
        "011_ai_qualification.sql",
        "012_score_idempotency.sql",
        "013_lead_analysis_error_code_sync.sql",
        "014_qualification_analysis_update_grants.sql",
        "015_p0_write_path_hardening.sql",
    ]
    assert all((MIGRATIONS / name).exists() for name in expected)


def test_initial_schema_contains_required_tables() -> None:
    sql = (MIGRATIONS / "001_initial_schema.sql").read_text(encoding="utf-8")
    for table in [
        "organizations",
        "users",
        "leads",
        "lead_analyses",
        "lead_scores",
        "assignments",
        "activities",
        "email_drafts",
        "automation_rules",
        "notifications",
    ]:
        assert f"create table if not exists public.{table}" in sql


def test_rls_is_enabled_and_policies_are_tenant_scoped() -> None:
    sql = (MIGRATIONS / "004_rls_policies.sql").read_text(encoding="utf-8")
    assert "enable row level security" in sql
    assert "force row level security" in sql
    assert "auth.uid()" in sql
    assert "public.current_org_id()" in sql
    assert "using (true)" not in sql.lower()


def test_lead_api_grants_privileges_without_disabling_rls() -> None:
    sql = (MIGRATIONS / "009_lead_api_grants.sql").read_text(encoding="utf-8").lower()

    assert "grant select, insert, update, delete" in sql
    assert "on table public.leads" in sql
    assert "grant select" in sql
    assert "on table public.users" in sql
    assert "to authenticated" in sql
    assert "disable row level security" not in sql


def test_lead_delete_policy_requires_active_admin_or_owner() -> None:
    sql = (MIGRATIONS / "007_lead_delete_policy.sql").read_text(encoding="utf-8").lower()

    assert "leads_delete_admin" in sql
    assert "is_active = true" in sql
    assert "role in ('owner', 'admin')" in sql


def test_lead_duplicate_indexes_cover_normalized_email_phone_and_website() -> None:
    sql = (MIGRATIONS / "007_lead_delete_policy.sql").read_text(encoding="utf-8").lower()

    assert "create unique index leads_org_email_lower_idx" in sql
    assert "regexp_replace" in sql
    assert "create unique index leads_org_phone_normalized_idx" in sql
    assert "create unique index leads_org_website_normalized_idx" in sql


def test_activity_insert_migration_grants_only_scoped_authenticated_inserts() -> None:
    sql = (MIGRATIONS / "010_activity_insert_security.sql").read_text(
        encoding="utf-8"
    ).lower()

    assert "revoke insert on table public.activities from anon, public" in sql
    assert "grant insert on table public.activities to authenticated" in sql
    assert "organization_id = public.current_org_id()" in sql
    assert "actor_id = auth.uid()" in sql
    assert "from public.leads as lead" in sql
    assert "lead.organization_id = activities.organization_id" in sql
    assert "disable row level security" not in sql


def test_activity_insert_policy_rejects_other_actors_and_tenant_leads() -> None:
    sql = (MIGRATIONS / "010_activity_insert_security.sql").read_text(
        encoding="utf-8"
    ).lower()

    assert "actor_id = auth.uid()" in sql
    assert "organization_id = public.current_org_id()" in sql
    assert "lead.id = activities.lead_id" in sql
    assert "lead.organization_id = activities.organization_id" in sql


def test_seed_contains_no_auth_user_insert() -> None:
    sql = (MIGRATIONS / "005_seed_demo_data.sql").read_text(encoding="utf-8")
    assert "insert into auth.users" not in sql.lower()


def test_qualification_migration_uses_scoped_grants_and_keeps_rls() -> None:
    sql = (MIGRATIONS / "011_ai_qualification.sql").read_text(
        encoding="utf-8"
    ).lower()

    assert "add column if not exists icp_evidence jsonb" in sql
    assert "lead_analyses_one_processing_per_lead_uidx" in sql
    assert "foreign key (analysis_id, organization_id, lead_id)" not in sql
    assert "add column if not exists analysis_id" not in sql
    assert "add column if not exists fit_classification" not in sql
    assert "grant select, insert on table public.lead_analyses to authenticated" in sql
    assert "grant update (" in sql
    assert "grant select, insert on table public.lead_scores to authenticated" in sql
    assert "revoke all on table public.lead_analyses from anon, public, authenticated" in sql
    assert "revoke all on table public.lead_scores from anon, public, authenticated" in sql
    assert "disable row level security" not in sql
    assert re.search(r"\bgrant\b[^;]*\bto\s+anon\b", sql) is None
    assert "lead.id = lead_analyses.lead_id" in sql
    assert "lead.id = lead_scores.lead_id" in sql


def test_score_insert_columns_match_the_confirmed_initial_schema() -> None:
    initial_sql = (MIGRATIONS / "001_initial_schema.sql").read_text(
        encoding="utf-8"
    )
    idempotency_sql = (MIGRATIONS / "012_score_idempotency.sql").read_text(
        encoding="utf-8"
    )
    table_match = re.search(
        r"create table if not exists public\.lead_scores\s*\((.*?)\n\);",
        initial_sql,
        flags=re.IGNORECASE | re.DOTALL,
    )
    assert table_match is not None
    initial_columns = set(
        re.findall(r"^\s*([a-z][a-z0-9_]*)\s+", table_match.group(1), re.MULTILINE)
    )
    insert_columns = {
        "organization_id",
        "lead_id",
        "total_score",
        "priority",
        "criteria_breakdown",
        "scoring_version",
        "is_complete",
    }

    added_columns = set(
        re.findall(
            r"add column if not exists ([a-z][a-z0-9_]*)",
            idempotency_sql,
            flags=re.IGNORECASE,
        )
    )
    assert insert_columns.issubset(initial_columns | added_columns)
    assert "analysis_id" not in initial_columns
    assert "fit_classification" not in initial_columns


def test_score_idempotency_migration_preserves_existing_rows_and_rls() -> None:
    sql = (MIGRATIONS / "012_score_idempotency.sql").read_text(
        encoding="utf-8"
    ).lower()

    assert "add column if not exists score_fingerprint text" in sql
    assert "before insert on public.lead_scores" in sql
    assert "create unique index if not exists lead_scores_org_lead_fingerprint_uidx" in sql
    assert "on conflict (organization_id, lead_id, score_fingerprint)" in sql
    assert "security invoker" in sql
    assert "grant execute on function public.create_lead_score_once" in sql
    assert "from public, anon" in sql
    assert "delete from public.lead_scores" not in sql
    assert "disable row level security" not in sql


def test_qualification_reconciliation_is_additive_and_keeps_writes_trusted() -> None:
    sql = (
        MIGRATIONS / "021_qualification_schema_reconciliation.sql"
    ).read_text(encoding="utf-8").lower()
    compact_sql = " ".join(sql.split())

    for column in (
        "icp_evidence",
        "qualification",
        "buying_intent",
        "recommended_priority",
        "identified_problems",
        "workflow_gaps",
        "icp_score_snapshot",
        "error_code",
        "score_fingerprint",
    ):
        assert f"add column if not exists {column}" in compact_sql

    assert "organization_id = public.current_org_id()" in compact_sql
    assert "lead.organization_id = lead_analyses.organization_id" in compact_sql
    assert "lead.organization_id = lead_scores.organization_id" in compact_sql
    assert "grant select on table public.lead_analyses to authenticated" in compact_sql
    assert "grant select on table public.lead_scores to authenticated" in compact_sql
    assert "grant execute on function public.create_lead_score_once" in compact_sql
    assert "to service_role" in compact_sql
    assert "grant insert, update on table public.lead_analyses to authenticated" not in compact_sql
    assert "grant insert on table public.lead_scores to authenticated" not in compact_sql
    assert "disable row level security" not in compact_sql
    assert "delete from public.lead_" not in compact_sql


def test_analysis_error_code_migration_is_additive_and_refreshes_postgrest() -> None:
    sql = (MIGRATIONS / "013_lead_analysis_error_code_sync.sql").read_text(
        encoding="utf-8"
    ).lower()

    assert "add column if not exists error_code text" in sql
    assert "grant update (error_code)" in sql
    assert "on table public.lead_analyses" in sql
    assert "to authenticated" in sql
    assert "notify pgrst, 'reload schema'" in sql
    assert "disable row level security" not in sql
    assert "drop " not in sql


def test_stale_analysis_update_grant_is_column_scoped_and_rls_remains_tenant_scoped() -> None:
    grants = (MIGRATIONS / "014_qualification_analysis_update_grants.sql").read_text(
        encoding="utf-8"
    ).lower()
    policies = (MIGRATIONS / "011_ai_qualification.sql").read_text(
        encoding="utf-8"
    ).lower()
    compact_grants = " ".join(grants.split())
    update_policy = policies.split("create policy lead_analyses_update", 1)[1].split(
        "drop policy if exists lead_scores_select",
        1,
    )[0]

    assert (
        "grant update (analysis_status, error_code) "
        "on table public.lead_analyses to authenticated;"
    ) in compact_grants
    assert "grant update on table public.lead_analyses" not in compact_grants
    assert "disable row level security" not in grants
    assert "for update to authenticated" in update_policy
    assert update_policy.count("organization_id = public.current_org_id()") == 2
    assert update_policy.count("lead.organization_id = lead_analyses.organization_id") == 2


def test_p0_migration_removes_authenticated_direct_write_paths() -> None:
    sql = (MIGRATIONS / "015_p0_write_path_hardening.sql").read_text(
        encoding="utf-8"
    ).lower()
    compact_sql = " ".join(sql.split())

    assert (
        "revoke insert, update on table public.leads "
        "from public, anon, authenticated;"
    ) in compact_sql
    lead_column_revokes = compact_sql.split(
        "revoke insert, update on table public.leads", 1
    )[1].split("grant select, delete on table public.leads", 1)[0]
    for column in (
        "assigned_to",
        "lead_score",
        "priority",
        "qualification_status",
        "icp_evidence",
    ):
        assert column in lead_column_revokes
    assert "grant select, delete on table public.leads to authenticated;" in compact_sql
    assert (
        "grant select, insert, update on table public.leads to service_role;"
    ) in compact_sql
    assert "grant select on table public.lead_analyses to authenticated;" in compact_sql
    assert (
        "grant select, insert, update on table public.lead_analyses "
        "to service_role;"
    ) in compact_sql
    assert "grant select on table public.lead_scores to authenticated;" in compact_sql
    assert (
        "grant select, insert on table public.lead_scores to service_role;"
    ) in compact_sql
    assert "to authenticated;" not in compact_sql.split(
        "revoke all on function public.create_lead_score_once", 1
    )[1].split("revoke insert, update, delete on table public.activities", 1)[0]
    assert "grant insert on table public.activities to service_role;" in compact_sql
    assert "from public, anon, authenticated;" in compact_sql


def test_p0_migration_scopes_reads_and_hardens_security_definer() -> None:
    sql = (MIGRATIONS / "015_p0_write_path_hardening.sql").read_text(
        encoding="utf-8"
    ).lower()

    assert "set search_path = pg_catalog, pg_temp" in sql
    assert "alter function public.current_org_id() owner to postgres;" in sql

    lead_select = sql.split("create policy leads_select", 1)[1].split(
        "revoke all on table public.lead_analyses", 1
    )[0]
    assert "organization_id = public.current_org_id()" in lead_select
    assert "member.role in ('owner', 'admin', 'manager')" in lead_select
    assert "leads.assigned_to = auth.uid()" in lead_select

    analysis_select = sql.split(
        "create policy lead_analyses_select", 1
    )[1].split("revoke all on table public.lead_scores", 1)[0]
    score_select = sql.split(
        "create policy lead_scores_select", 1
    )[1].split("revoke all on function public.create_lead_score_once", 1)[0]
    for policy in (analysis_select, score_select):
        assert "organization_id = public.current_org_id()" in policy
        assert "lead.id = " in policy
        assert "lead.organization_id = " in policy

    activity_policy = sql.split("create policy activities_insert", 1)[1]
    assert "organization_id = public.current_org_id()" in activity_policy
    assert "actor_id = auth.uid()" in activity_policy
    assert "lead.id = activities.lead_id" in activity_policy
    assert "lead.organization_id = activities.organization_id" in activity_policy


# ------------------------------------------------------------------
# Module 6: email_drafts schema reconciliation tests
# ------------------------------------------------------------------

def test_email_drafts_reconcile_migration_exists() -> None:
    assert (MIGRATIONS / "020_email_drafts_schema_reconcile.sql").exists()


def test_email_drafts_reconcile_migration_adds_all_missing_columns() -> None:
    sql = (MIGRATIONS / "020_email_drafts_schema_reconcile.sql").read_text(
        encoding="utf-8"
    ).lower()
    for column in ("recipient", "sent_at", "provider_message_id", "error_details"):
        assert f"add column if not exists {column}" in sql


def test_email_drafts_reconcile_migration_extends_status_constraint() -> None:
    sql = (MIGRATIONS / "020_email_drafts_schema_reconcile.sql").read_text(
        encoding="utf-8"
    ).lower()
    for status in ("'sent'", "'simulated'", "'failed'"):
        assert status in sql


def test_email_drafts_reconcile_migration_preserves_rls_and_least_privilege() -> None:
    sql = (MIGRATIONS / "020_email_drafts_schema_reconcile.sql").read_text(
        encoding="utf-8"
    ).lower()
    compact_sql = " ".join(sql.split())

    assert "disable row level security" not in compact_sql
    assert "organization_id = public.current_org_id()" in compact_sql
    assert "revoke all on table public.email_drafts" in compact_sql
    assert (
        "grant select on table public.email_drafts to authenticated;"
    ) in compact_sql
    assert (
        "grant select, insert, update on table public.email_drafts to service_role;"
    ) in compact_sql
    assert "grant delete on table public.email_drafts" not in compact_sql
    assert re.search(r"\bgrant\b[^;]*\bto\s+anon\b", compact_sql) is None
    assert "notify pgrst, 'reload schema'" in compact_sql
