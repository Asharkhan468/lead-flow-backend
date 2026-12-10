# API Endpoint Reference

All routes use JSON unless noted. Base URL: backend origin, for example `http://127.0.0.1:8000`.

## Authentication

### POST /api/v1/auth/register
- Public; body `RegisterRequest`.
- Fields: `email` required EmailStr; `password` required string, minimum 8 characters plus configured policy (default minimum 12); `organization_name` optional 1-200 characters.
- Extra fields forbidden.
- Success `200`: `AuthTokenResponse` when Supabase returns a session, otherwise `RegistrationResponse`.
- Registration response: `{"message":"...","email_verification_required":true}`.
- Errors: `422` Pydantic validation/password policy; `503` external/registration service failure; `401` registration credentials unavailable.

Example:
```json
{"email":"user@example.com","password":"a-strong-password","organization_name":"Acme Agency"}
```

### POST /api/v1/auth/login
- Public; body `LoginRequest`: `email` required EmailStr, `password` required non-empty string.
- Success `200` `AuthTokenResponse`.
- Errors: `401` invalid email/password or incomplete session.

### POST /api/v1/auth/logout
- Header: `Authorization: Bearer <access_token>`.
- Empty body.
- Success `200`: `{"message":"Logout completed"}`.
- Errors: `401` missing/invalid bearer or Supabase logout failure.

### POST /api/v1/auth/refresh
- Public; body: `{"refresh_token":"..."}`.
- Success `200` `AuthTokenResponse`.
- Errors: `401` invalid or expired refresh session.

### GET /api/v1/auth/me
- Bearer required.
- Success `200`: `AuthenticatedUser`.
- Errors: `401`, `403` disabled account; `500` database identity failure.

## Lead management

All lead routes require a bearer access token and resolve the current organization from the public user profile.

| Endpoint | Access |
|---|---|
| POST `/api/v1/leads` | All roles with `create_leads` |
| GET `/api/v1/leads/check-duplicate` | All roles with `create_leads` |
| GET `/api/v1/leads` | Manager/admin/owner use `view_all_leads`; sales roles use only assigned leads |
| GET `/api/v1/leads/{lead_id}` | Organization and assignment visibility |
| PATCH `/api/v1/leads/{lead_id}` | Manager/admin/owner or assigned sales rep/agent |
| DELETE `/api/v1/leads/{lead_id}` | Owner/admin only |

### POST /api/v1/leads
- Status `201`; body `LeadCreate`.
- Required: `full_name`, `email`; optional fields: `phone`, `company_name`, `website`, `industry`, `employee_count`, `service_required`, `monthly_budget`, `currency`, `requirements`, `urgency`, `lead_source`, `status`, `assigned_to`, `contact_consent`.
- Validation: extra forbidden; full name 1-300 chars; phone 7-15 digits; website must begin `http://` or `https://`; employee/budget >= 0; currency 3 chars normalized uppercase; status enum.
- Sales rep/agent: `assigned_to` defaults to the current user and cannot target another user.
- Errors: `409` duplicate email/phone/website; `422` application validation; `403` role/assignment denial; `404` assignee not found.

Example:
```json
{
  "full_name":"Jordan Lee","email":"jordan@example.com","phone":"+1 555 010 2000",
  "company_name":"Northstar Growth","website":"https://northstar.example",
  "industry":"digital marketing","employee_count":12,"service_required":"Google Ads",
  "monthly_budget":"5000.00","currency":"usd","requirements":"Improve lead generation",
  "urgency":"high","lead_source":"website","status":"new","contact_consent":true
}
```

### GET /api/v1/leads/check-duplicate
Required query: `email`. Optional: `phone`, `website`.
Success: `{"is_duplicate":true,"matches":[LeadResponse...]}`.

### GET /api/v1/leads
Query parameters:

| Parameter | Type/default | Rules |
|---|---|---|
| `page` | int/1 | >=1 |
| `page_size` | int/20 | 1-100 |
| `sort_by` | string/created_at | created_at, updated_at, full_name, email, company_name, status, lead_score, priority |
| `sort_order` | string/desc | asc or desc |
| `search` | optional string | name, email, phone, company, industry, or website |
| `status` | LeadStatus | new, analyzing, contacted, follow_up, meeting, won, lost |
| `industry` | string | partial match |
| `source` | string | partial match on `lead_source` |
| `company_name` | string | partial match |
| `priority` | priority | unclassified, low, medium, high |
| `assigned_to` | UUID | accepted only for non-sales roles |
| `created_from` | YYYY-MM-DD | inclusive start |
| `created_to` | YYYY-MM-DD | inclusive end |

Success: `LeadListResponse` with `success`, `data`, and pagination.

### GET /api/v1/leads/{lead_id}
Success `200` `LeadResponse`. Sales users receive `404` for unassigned/invisible leads.

### PATCH /api/v1/leads/{lead_id}
Body `LeadUpdate`; all fields optional. Extra fields forbidden. Sales reps/agents cannot set `assigned_to`.
Success `200` `LeadResponse`. Errors: `409` duplicate; `403` assignment denial; `404` lead not found.

### DELETE /api/v1/leads/{lead_id}
Owner/admin only. Success `200`: `{"success":true}`. Lead deletion cascades activity/analysis/score/draft records. Missing: `404`.

## AI qualification and scoring

### GET /api/v1/leads/{lead_id}/qualification
- Bearer; role `view_assigned_leads` for sales or `view_all_leads` otherwise.
- Success: `{"lead_id":"<uuid>","scores":[LeadScore...],"analyses":[LeadAnalysis...]}`
- Errors `404` lead absent/invisible.

### POST /api/v1/leads/{lead_id}/qualification/score
- Bearer; `qualify_leads`.
- Status `201`; recalculates the deterministic evidence score and persists a score snapshot.
- Success: `{"lead_id":"<uuid>","score":LeadScore,"scored_at":"<datetime>"}`.
- Errors `422` invalid stored evidence; `404` lead absent/invisible; `403` role.

### POST /api/v1/leads/{lead_id}/qualification/analyze
- Bearer; `qualify_leads`.
- Status `201`.
- Success: `{"analysis":LeadAnalysis,"score":LeadScore}`.
- Gemini absent: `500` `ExternalServiceError` mapped to `500` or `503` depending exception handler? The general LeadFlowError handler uses 500 for ExternalService? ExternalServiceError has specific 503 handler.
- `429` Gemini rate limit; `504` timeout; `503` unavailable/invalid provider; `409` analysis already processing; `404` lead absent/invisible.

## Follow-ups

All follow-up routes require bearer and `manage_follow_ups`.

### POST /api/v1/leads/{lead_id}/follow-ups/generate
- Status `201`; body `FollowUpGenerateRequest`.
- `tone` optional max 100 chars; `purpose` enum `introduction`, `follow_up`, `re_engagement`, default `introduction`.
- Success: `{"draft":EmailDraft,"simulated":boolean}`.
- Errors: `409` existing draft status `draft`; `404` lead; `429/504/503` Gemini; `500` database.

### GET /api/v1/leads/{lead_id}/follow-ups
- Query `status` optional, `page` >=1 default 1, `page_size` 1-100 default 20.
- Success: `{"drafts":[EmailDraft...],"total":number}`.

### GET /api/v1/leads/follow-ups/{draft_id}
- Success `EmailDraft`; `404` if missing.

### PATCH /api/v1/leads/follow-ups/{draft_id}
- Body fields: `subject` 1-500, `body` 1-10000, `tone` max100, `recipient` EmailStr; all optional.
- Extra forbidden. Must include at least one field.
- Cannot edit status `sent`, `simulated`, `rejected`, or `failed`; `422` if prohibited/empty.

### POST /api/v1/leads/follow-ups/{draft_id}/approve
- Body must be `{}` or omitted because `FollowUpApproveRequest` has no fields and extra is forbidden.
- Only status `draft`; recipient/subject/body required.
- Success `EmailDraft` status `approved`.

### POST /api/v1/leads/follow-ups/{draft_id}/reject
- Body `{"reason":"optional max 500 chars"}` or `{}`.
- Only `draft` or `pending_review`.
- Success `EmailDraft` status `rejected`.

### POST /api/v1/leads/follow-ups/{draft_id}/send
- Body `{"simulated":false}` optional.
- Only `approved`; simulated if requested or no provider is configured.
- Success `FollowUpSendResponse`.
- Real-provider failure is returned with HTTP `200` and response status `failed`, plus `error`; it does not raise an HTTP provider error.

### PATCH /api/v1/leads/follow-ups/{draft_id}/schedule
- Body: `{"next_follow_up_date":"<ISO-8601 datetime>"}`.
- Date must be in the future.
- Success `EmailDraft`.

### GET /api/v1/leads/follow-ups/stats
- Success:
```json
{"total_drafts":0,"pending_review":0,"approved":0,"sent":0,"simulated":0,"rejected":0,"failed":0}
```

## Health

### GET /health
Public; success `200`: `{"status":"ok"}`. It is a liveness check and does not test database/Gemini dependencies.

