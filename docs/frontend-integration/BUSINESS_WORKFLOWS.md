# Business Workflows

## A. Authentication

1. Register with `POST /api/v1/auth/register`.
2. If session absent, show email verification and route to login.
3. Login with `POST /api/v1/auth/login`.
4. Store access/refresh tokens and trusted user response.
5. Load `GET /api/v1/auth/me` on application bootstrap.
6. Use organization/role data for UI only.
7. Refresh using `POST /api/v1/auth/refresh`.
8. Logout using `POST /api/v1/auth/logout`.

Errors: invalid credentials `401`, disabled account `403`, expired/invalid token `401`, missing profile `401`.

## B. Lead creation

Frontend form → Pydantic validation → `POST /api/v1/leads` → duplicate query → service-role insert → activity insert → response.

Required: `full_name`, `email`. Sales reps/agents are assigned to themselves if `assigned_to` is omitted.

State transitions: no lead is created if a duplicate exists. A new lead defaults to `new` and `pending` qualification unless fields are supplied.

Database updates: lead insert plus `lead_created` activity.

Refresh: refetch lead list/detail. `LeadResponse` is also returned directly.

## C. AI analysis

1. `POST /api/v1/leads/{lead_id}/qualification/analyze`.
2. Authorized lead lookup.
3. Deterministic score calculation from `icp_evidence`.
4. Stale processing rows are marked failed.
5. Processing analysis row inserted.
6. Score snapshot saved.
7. Gemini request generates structured evidence and qualification.
8. Analysis row completed.
9. `lead_analyzed` activity inserted.

Database updates: `lead_analyses`, `lead_scores`, `activities`. Gemini is separate from the official deterministic score.

Errors: no Gemini key/invalid configuration `503`, rate limit `429`, timeout `504`, concurrent processing `409`, invalid stored evidence `422`, lead `404`.

## D. Lead scoring

1. `POST /api/v1/leads/{lead_id}/qualification/score`.
2. Read evidence.
3. Score each of seven criteria.
4. Unknown facts receive 0 and make the fit `insufficient_data`.
5. Save a historical score.
6. Record `lead_score_recalculated`.

Criteria points:

- service_fit 15
- industry_fit 20
- active_campaign_count 15
- website_lead_capture 10
- decision_maker_involved 15
- verified_tools 10
- workflow_automation_gap 15

Thresholds default: excellent >=80, good >=60, moderate >=40.

## E. Follow-up draft

1. `POST .../{lead_id}/follow-ups/generate`.
2. Reject if a status `draft` already exists.
3. If Gemini is not configured, create a simulated professional draft.
4. If configured, call Gemini for subject/body/purpose/recommended follow-up interval.
5. Insert draft with status `draft`.
6. Record `follow_up_draft_generated`.

Approval: edit as needed, then approve. Only `draft` can become `approved`.

Rejection: only `draft` or `pending_review` can become `rejected`.

Scheduling: set future `next_follow_up_date`.

Sending:

- Only approved drafts.
- `simulated=true` or unconfigured provider → status `simulated`, no send.
- Real provider configured → provider call; success becomes `sent`, failure becomes `failed`.

Refresh: reload draft detail/list and stats after every mutation.

## F. Activity timeline

Internal event types include:

- `lead_created`
- `lead_updated`
- `lead_status_changed`
- `lead_assigned`
- `lead_score_recalculated`
- `lead_analyzed`
- `follow_up_draft_generated`
- `follow_up_draft_edited`
- `follow_up_draft_approved`
- `follow_up_draft_rejected`
- `follow_up_simulated_send`
- `follow_up_send_failed`
- `follow_up_email_sent`
- `follow_up_schedule_updated`

There is no frontend retrieval endpoint. Do not build a live timeline from this API.

## G. Analytics

No general analytics/dashboard endpoint exists.

The only supported metric endpoint is `GET /api/v1/leads/follow-ups/stats`, with organization-wide counts for draft states.

Lead list pagination contains `total`, which can support basic list counts but is not an analytics API.

