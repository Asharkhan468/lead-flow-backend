# Implementation Gaps

## CRITICAL

1. **No organization/user administration endpoints.** Frontend cannot manage organization settings or team membership. Registration metadata may provision or reference an organization, but the behavior is not verifiable as an API workflow.
2. **No activity retrieval endpoint.** Activities are written but cannot be displayed.
3. **No general analytics/dashboard endpoints.** A frontend overview cannot calculate operational metrics.
4. **No assignment/routing frontend APIs.** Assignment fields exist in lead create/update and legacy schema, but routing is excluded and dedicated assignment APIs are absent.
5. **Service-role configuration required for writes.** Lead/scoring/follow-up writes are unavailable or fail if the server-only key is missing; browser configuration must never be used.

## HIGH

1. **Password reset missing.**
2. **Logout/logout revocation behavior depends on Supabase SDK and session configuration.**
3. **Organization provisioning for registration is Not Verified.** The API sends metadata but no dedicated post-registration profile/organization endpoint is shown.
4. **Email provider behavior is Not Verified.** `_email_provider_configured` and `_send_via_provider` implementation is present but provider details should be verified before assuming real sending.
5. **Database migration/live schema state is Not Verified.** SQL files exist but live Supabase application was not executed.
6. **Follow-up qualification context is incomplete.** `_get_latest_qualification` and `_get_latest_score` appear placeholders/None, so AI follow-up prompts may omit qualification and score context.
7. **Follow-up repository approve bug:** approve updates `approved_at` to `None` rather than setting it to a timestamp.
8. **Send repository sets `sent_at` to `None` even on simulated/real sends.** The send response and draft therefore may not record an actual send timestamp.

## MEDIUM

1. **Follow-up list response omits pagination metadata**, exposing only `drafts` and `total` despite page/page-size query parameters.
2. **No sorting or lead status filter for follow-up drafts except status.**
3. **No global lead follow-up stats by lead.** Stats are organization-wide.
4. **No organization/team/settings routes.**
5. **No notification routes.**
6. **No automation routes.**
7. **No dedicated pipeline route.**
8. **No route to update `icp_evidence` explicitly.** Evidence is present in lead response/update fields, but lead update schema also accepts `icp_evidence` only through extra-forbid? `LeadUpdate` does not contain `icp_evidence`; LeadCreate similarly has no explicit field even though LeadFields model includes it? In actual schema, LeadCreate from LeadFields includes icp_evidence. LeadUpdate does not. It cannot be changed after creation through the update schema.
9. **Role database constraints may lag newer owner/sales_rep roles.** Live migration alignment must be checked.
10. **No rate-limit middleware for API routes.** Only Gemini provider exceptions are translated to 429.
11. **No token revocation or session-cache verification details exposed to frontend.**
12. **No API activity stream or polling/SSE/WebSocket support.**

## LOW

1. README may describe upcoming assignment/follow-up/analytics scopes that are no longer fully accurate; current source should take precedence.
2. Follow-up `manually_sent` exists in the status enum but repository uses `sent`, `simulated`, or `failed`; no manual-sent route is visible.
3. Lead delete does not retain a lead deletion activity because the schema cascades activities.
4. Lead duplicate check can make additional database queries and only checks exact normalized email/domain/phone matches.

## Missing frontend requirements unsupported by backend

- Team pages
- Organization settings
- Pipeline board
- Live activity feed
- General KPI dashboard
- Assignment/routing
- Password reset
- Notifications
- Automation rules
- Custom report exports

## Security concerns

- Ensure `SUPABASE_SERVICE_ROLE_KEY` is not exposed through `.env.example`, frontend bundles, or logs.
- Verify live RLS and migration privileges.
- Sales UI must not assume an owner/admin assignment endpoint.
- Frontend organization/role values must only change presentation; backend policy remains authoritative.
- Raw database errors are intentionally sanitized.

## Not Verified

- Live Supabase table definitions and migration application state.
- Live RLS behavior for all roles.
- Live Gemini provider availability.
- Live email-provider implementation/configuration.
- Supabase organization provisioning hooks/triggers.
- Supabase refresh-token and logout behavior.
