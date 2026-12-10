# Database Schema

The source of truth is the SQL migrations and consolidated schema. Live database state should be verified with Supabase because migrations may not have been applied.

## Relevant tables

| Table | Purpose |
|---|---|
| organizations | Tenant record |
| users | Auth-linked profile and membership |
| leads | Lead records |
| lead_analyses | AI analysis history |
| lead_scores | Historical ICP scores |
| assignments | Legacy assignment history |
| activities | Append-only lead timeline |
| email_drafts | Follow-up drafts and send state |
| automation_rules | Legacy/future automation configuration |
| notifications | Per-user notification records |

## organizations

- `id` uuid PK, default `gen_random_uuid()`
- `name` text NOT NULL, nonblank
- `slug` text UNIQUE, nullable
- `industry`, `website`, `company_size`, `subscription_plan`, `is_active`
- `settings` jsonb NOT NULL default `{}` 
- `created_at`, `updated_at` timestamptz NOT NULL, UTC default

## users

- `id` uuid PK/FK to `auth.users(id)`, on delete restrict
- `organization_id` uuid NOT NULL FK `organizations(id)`, on delete restrict
- `email` text NOT NULL
- `full_name` text nullable
- `role` text NOT NULL; initial constraint `admin|manager|sales_agent`
- `is_active` boolean NOT NULL default true
- composite unique `(id, organization_id)`
- timestamps

## leads

- `id` uuid PK
- `organization_id` uuid NOT NULL FK organizations
- Person/company fields: `full_name`, `email`, `phone`, `company_name`, `website`, `industry`
- `employee_count` integer >=0
- `service_required`, `monthly_budget numeric(14,2) >=0`, `currency`
- `requirements`, `urgency`, `lead_source`
- `qualification_status`: pending/qualified/needs_review/disqualified
- `lead_score` integer 0-100 default 0
- `priority`: unclassified/low/medium/high
- `status`: new/analyzing/contacted/follow_up/meeting/won/lost
- `assigned_to` uuid nullable composite FK with organization to users
- `contact_consent` boolean default false
- `icp_evidence` jsonb NOT NULL default `{}` with object constraint
- timestamps

## lead_analyses

- `id` uuid PK
- `organization_id`, `lead_id` composite FK to lead
- `provider`, `model`, `summary`
- JSONB: `extracted_requirements`, `intent_indicators`, `raw_result`
- `missing_information`, `identified_problems`, `workflow_gaps` JSON/arrays
- `confidence numeric(5,4)` 0-1
- `analysis_status`, `qualification`, `buying_intent`, `recommended_priority`, `icp_score_snapshot`, `error_code`
- `created_at`

The database constraint allows `qualification`: qualified/needs_review/disqualified; `buying_intent`: high/medium/low/unknown; priority: low/medium/high.

## lead_scores

- `id` uuid PK
- organization/lead FKs
- `total_score` 0-100 nullable
- `priority` nullable
- `criteria_breakdown` jsonb
- `scoring_version`
- `is_complete`
- `fit_classification` is derived in Pydantic from `_score_metadata` in criteria breakdown
- `created_at`

## activities

- `id` uuid PK
- organization/lead/actor FKs
- `event_type` text NOT NULL
- `description`
- `details` jsonb default `{}`
- `created_at`

It is append-only in intended policies; no API endpoint retrieves it.

## email_drafts

- `id` uuid PK
- organization/lead/created_by/approved_by FKs
- `recipient` text
- `subject`, `body`, `tone`
- `status`: draft/pending_review/approved/rejected/manually_sent/sent/simulated/failed
- `next_follow_up_date`, `sent_at`, `provider_message_id`
- `error_details` jsonb default `{}`
- timestamps

## ER diagram

```mermaid
erDiagram
  ORGANIZATIONS ||--o{ USERS : has
  ORGANIZATIONS ||--o{ LEADS : has
  USERS ||--o{ LEADS : assigned
  LEADS ||--o{ LEAD_ANALYSES : has
  LEADS ||--o{ LEAD_SCORES : has
  LEADS ||--o{ ACTIVITIES : has
  LEADS ||--o{ EMAIL_DRAFTS : has
  USERS ||--o{ ACTIVITIES : acts
  USERS ||--o{ EMAIL_DRAFTS : creates_approves
  ORGANIZATIONS ||--o{ AUTOMATION_RULES : has
  ORGANIZATIONS ||--o{ NOTIFICATIONS : has
  USERS ||--o{ NOTIFICATIONS : receives
```

## Organization isolation

Organization-owned rows use `organization_id`. `public.current_org_id()` reads the active public user profile and requires an active profile. RLS policies restrict authenticated reads. Migration 015 hardens write access:

- Leads: authenticated SELECT/DELETE only; service-role INSERT/UPDATE.
- Analyses/scores: service-role workflow writes.
- Activities: service-role inserts.
- Email drafts: authenticated SELECT; service-role INSERT/UPDATE.

These claims require migration 015/019/020 to have been applied live.

## RLS and grants

- RLS is enabled on organization-owned tables.
- Sales users can read only assigned leads.
- Qualification history visibility follows lead visibility.
- Direct authenticated lead/analysis/score writes are revoked.
- Service-role writes bypass RLS and are authorized only by FastAPI.
- Live RLS behavior is Not Verified through this repository alone.

## Legacy tables

`assignments`, `automation_rules`, and `notifications` exist in the schema/migrations, but no corresponding active FastAPI routes were found.

