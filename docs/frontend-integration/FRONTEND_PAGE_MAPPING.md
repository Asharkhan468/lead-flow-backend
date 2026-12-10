# Frontend Page Mapping

## Login

- Purpose: authenticate.
- APIs: `POST /api/v1/auth/login`.
- Execution: submit credentials; store session; call `/me`; route to overview.
- Role: public.
- Errors: invalid credentials `401`.

## Register

- API: `POST /api/v1/auth/register`.
- Handle both session and email-verification response.
- Do not assume organization creation is visible through a dedicated endpoint.

## Overview Dashboard

- Supported data: follow-up stats only.
- API: `GET /api/v1/leads/follow-ups/stats`.
- Lead counts may only be derived from lead list pagination; no general dashboard metrics exist.
- No backend support for pipeline metrics or team analytics.

## Leads

- Purpose: searchable lead table.
- APIs: list, duplicate check, create, update, delete.
- Execution: load list; apply server filters.
- Actions: create, edit, delete based on role, duplicate check.
- Loading/empty/error: skeleton, `data=[]`, `401/403/422/500`.

## Lead Details

- APIs: get lead, list qualification history, follow-up list.
- Execution: get lead; load qualification history; load drafts.
- User actions: update lead, recalculate, analyze, generate drafts.
- Empty: no scores/analyses/drafts are valid empty states.

## AI Analysis

- APIs: analyze and score endpoints plus history.
- Execution: load history; recalculate or analyze; refresh history and lead.
- Loading: Gemini calls may be slow; use timeout-aware loading.
- Error: 429, 504, 503, 409, 404.

## Follow-ups

- APIs: generate/list/get/edit/approve/reject/send/schedule/stats.
- Execution: load lead drafts and stats; generate; edit/approve/reject; send/schedule.
- Simulated send: supported and must be labeled.
- Real provider: provider configuration is server-side and may not exist.

## Activity Timeline

**Backend support missing — do not assume this functionality exists.**

The backend writes activities but has no activity retrieval endpoint.

## Pipeline

**Backend support missing — do not assume this functionality exists.**

Lead status fields and lead filtering exist, but no pipeline-specific endpoint or ordered workflow API exists.

## Analytics

**Backend support missing — do not assume this functionality exists.**

Only follow-up stats is implemented.

## Team Management

**Backend support missing — do not assume this functionality exists.**

No member list/create/update/deactivate endpoints exist.

## Settings

**Backend support missing — do not assume this functionality exists.**

No organization settings or application settings endpoints exist.

