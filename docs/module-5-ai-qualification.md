# Module 5: AI Lead Qualification and ICP Scoring

## Design

The official ICP score is deterministic and uses evidence from the lead's
`icp_evidence` object plus, when Gemini is configured, structured evidence
extracted from approved lead fields. Python alone calculates points and
priority. Gemini evidence must cite an exact source-field quote; unsupported
citations are rejected. Company names and website URLs are context only,
websites are never visited, and contact data is not used. Missing facts remain
`unknown`, award no points, and produce `insufficient_data` until all seven
criteria have been observed. Without Gemini, only explicitly supplied
`icp_evidence` is scored.

| Criterion | Weight | Positive condition |
|---|---:|---|
| `service_fit` | 15 | Explicitly confirmed |
| `industry_fit` | 20 | Explicitly confirmed |
| `active_campaign_count` | 15 | At least two campaigns |
| `website_lead_capture` | 10 | Explicitly confirmed |
| `decision_maker_involved` | 15 | Explicitly confirmed |
| `verified_tools` | 10 | At least one verified tool |
| `workflow_automation_gap` | 15 | Explicitly confirmed |

False or below-threshold facts are retained as `mismatched`; absent facts are
retained as `unknown`. A zero score does not by itself mean a poor fit if
evidence is incomplete.

Classification thresholds are configurable using:

- `QUALIFICATION_EXCELLENT_THRESHOLD` (default 80)
- `QUALIFICATION_GOOD_THRESHOLD` (default 60)
- `QUALIFICATION_MODERATE_THRESHOLD` (default 40)

Thresholds must be strictly descending. Priority is derived from the completed
deterministic classification. Gemini analysis is separate, can return
qualification/intent/priority recommendations, and never changes the
deterministic score or lead priority.

## Evidence payload

The qualification workflow consumes an internal evidence object in this form.
It is not accepted in lead create/update API bodies, which reject
`icp_evidence`:

```json
{
  "icp_evidence": {
    "service_fit": {
      "value": true,
      "evidence": "The requested service is performance marketing."
    },
    "industry_fit": {
      "value": true,
      "evidence": "The prospect operates a marketing agency."
    },
    "active_campaign_count": {
      "value": 3,
      "evidence": "The prospect confirmed three active campaigns."
    },
    "website_lead_capture": {
      "value": true,
      "evidence": "A lead form was verified on the prospect's site."
    },
    "decision_maker_involved": {
      "value": true,
      "evidence": "The marketing director is participating in discovery."
    },
    "verified_tools": {
      "value": ["HubSpot"],
      "evidence": "The prospect confirmed HubSpot is in use."
    },
    "workflow_automation_gap": {
      "value": true,
      "evidence": "Lead assignment is currently performed manually."
    }
  }
}
```

An evidence fact may be omitted or have `value: null` to preserve an unknown
state. Any non-null value without a non-empty evidence note is rejected.
Campaign counts must be non-negative; tool lists are limited to 25 entries.
An optional `source_field` identifies where the evidence came from; manually
provided facts default to `icp_evidence`. Gemini can extract only from
`requirements`, `service_required`, and `industry`; it cannot infer campaign
counts, decision-maker involvement, website capture, tools, or workflow gaps
without a matching quote.

## Endpoints

All endpoints require the existing bearer-token authentication.

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/v1/leads/{lead_id}/qualification` | Retrieve the latest 20 score and analysis records |
| POST | `/api/v1/leads/{lead_id}/qualification/score` | Recalculate and persist deterministic score history |
| POST | `/api/v1/leads/{lead_id}/qualification/analyze` | Persist deterministic score and request Gemini analysis |

When Gemini is configured, score recalculation may first extract evidence if
stored evidence is incomplete and approved text fields are available. With no
Gemini key, recalculation remains deterministic using only stored
`icp_evidence`; it does not fabricate values.

Organization IDs always come from the trusted authenticated user, never from
the request. Sales users can access only leads assigned to them; other
permissions follow the existing lead RBAC policy. History reads use the
authenticated user's organization and lead-visibility policies. FastAPI
validates the user, role, organization, and lead assignment before persisting
analyses and scores through the server-only service-role client. The
`SUPABASE_SERVICE_ROLE_KEY` must never be sent to a client. Database foreign
keys and read policies keep history associated with the correct organization
and visible lead.

AI analysis returns HTTP 503 when Gemini is not configured or unavailable,
429 for provider rate limiting, 504 for timeouts, and 409 when another analysis
is already processing. Failed requests are recorded as `failed` without
provider response bodies or unsanitized provider errors. A stale processing
record is marked failed before a retry; the database unique index prevents
simultaneous processing for the same organization and lead.

The evidence-extraction request uses the configured `QUALIFICATION_ICP_PROFILE`
(defaulting to the LeadFlow AI target profile) and bounded lead fields.
Contact fields and free-text containing an apparent email address or phone
number are omitted. Raw lead fields are not changed; extracted citations are
stored with each score snapshot. The later analysis request receives the
deterministic result and cannot alter it. API keys are server-side only.

## Persistence and migration

Apply `backend/database/migrations/011_ai_qualification.sql` after migration
010. It adds `leads.icp_evidence`, additive analysis fields, history indexes,
and the processing lock index. Apply
`backend/database/migrations/012_score_idempotency.sql` after 011 to add a
nullable score fingerprint, a database-managed fingerprint trigger, and a
tenant-scoped unique index. It preserves existing rows and prevents concurrent
duplicate snapshots through the RLS-invoker `create_lead_score_once` RPC.
Apply `backend/database/migrations/013_lead_analysis_error_code_sync.sql` after
012 to ensure `lead_analyses.error_code` is present and reload PostgREST's
schema cache. Apply
`backend/database/migrations/014_qualification_analysis_update_grants.sql` as
the historical grant baseline. Apply
`backend/database/migrations/015_p0_write_path_hardening.sql` after it to
remove direct authenticated writes to analysis and score history and permit
the backend service-role write path. Authenticated users retain SELECT access
subject to assignment-aware lead visibility; `create_lead_score_once` is
executable only by `service_role`.
Deterministic fit classification is kept in the existing
`lead_scores.criteria_breakdown` JSONB under `_score_metadata`; score rows do
not require an analysis foreign key. Migration 011 grants the existing
`authenticated` role only the required access; these migrations grant no
`anon` or `PUBLIC` access and do not disable RLS. Score/analysis policies require the
referenced lead to be visible under the existing organization and assignment
policies. Analysis updates are column-limited. Check for duplicate `processing`
rows before applying the unique index.

Lead analysis and score reads use the request-scoped authenticated Supabase
client. Writes use a distinct service-role client only after FastAPI
authorization and deterministic scoring/analysis validation. If the server
service-role key is unavailable, trusted persistence fails explicitly rather
than falling back to an authenticated direct-write path.

## Testing and live verification

Run the backend suite:

```powershell
.\venv\Scripts\python.exe -m pytest -q
```

Automated tests cover score weights/boundaries, unknown and mismatched facts,
Gemini schema validation, timeout/rate-limit handling, authorization,
organization scoping, persistence, and migration structure. They use mocked
Gemini and Supabase clients. Applying the migration and testing Postgres RLS
with real users in multiple organizations must be done against the target
Supabase project; unit tests do not claim to prove live database behavior.
