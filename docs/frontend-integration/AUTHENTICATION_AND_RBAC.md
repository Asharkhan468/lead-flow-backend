# Authentication and RBAC

## Authentication implementation

Supabase Auth provides identities and sessions. LeadFlow verifies JWT claims with Supabase and then resolves the public `users` row for organization and role.

## Registration

`POST /api/v1/auth/register`

- Password policy validates a minimum length plus blank-password rejection. The settings default is 12, but the Pydantic model requires at least 8.
- The organization name is passed to Supabase user metadata. Application organization provisioning behavior is Not Verified by a frontend-usable endpoint.
- If no session is returned, the API returns a verification-required response and the frontend should send the user to sign-in/verification instructions.

## Login

`POST /api/v1/auth/login`

The response contains access token, optional refresh token, token type, expiry, and the trusted public user profile.

Store no secret fields in local storage longer than necessary. An `HttpOnly` secure cookie is preferable when the frontend architecture supports it; otherwise memory plus secure persistence can be used, but that is a frontend recommendation, not an implemented backend mechanism.

## Bearer token

Send:

```http
Authorization: Bearer <access_token>
```

Missing or malformed bearer headers raise `401`.

## Refresh

`POST /api/v1/auth/refresh` receives `{"refresh_token":"..."}` and returns a normal `AuthTokenResponse`. The backend does not expose a cookie refresh mechanism.

## Logout

Logout requires the access token as a bearer header and returns `{"message":"Logout completed"}`. The frontend should clear local auth state even if the request fails, while showing the logout error.

## Current user

`GET /api/v1/auth/me` returns:

```json
{"id":"<uuid>","email":"user@example.com","organization_id":"<uuid>","role":"sales_rep","is_active":true}
```

Use this response for organization context and role-based UI. It is not a substitute for backend authorization.

## Password reset

Not implemented. There is no password-reset or forgot-password endpoint.

## Token expiration

JWT verifier validates:

- Three JWT segments
- Supabase claims
- `sub` UUID
- Supabase issuer
- configured audience
- `exp`
- access token type when present

Expired/malformed/invalid tokens are `401`. Disabled accounts are `403`.

## Roles

| Role | Implementation |
|---|---|
| owner | Implemented in RBAC |
| admin | Implemented |
| manager | Implemented |
| sales_rep | Implemented |
| sales_agent | Legacy-compatible alias |

The database initial migration originally allowed only `admin`, `manager`, `sales_agent`; later RBAC also recognizes `owner` and `sales_rep`. The live database role constraints must be verified through migrations.

## Permission matrix

| Permission | owner | admin | manager | sales_rep | sales_agent |
|---|---:|---:|---:|---:|---:|
| manage_organization | Yes | Yes | No | No | No |
| manage_members | Yes | Yes | Yes | No | No |
| view_all_leads | Yes | Yes | Yes | No | No |
| view_assigned_leads | Yes | Yes | Yes | Yes | Yes |
| create_leads | Yes | Yes | Yes | Yes | Yes |
| qualify_leads | Yes | Yes | Yes | Yes | Yes |
| assign_leads | Yes | Yes | Yes | No | No |
| delete_leads | Yes | Yes | No | No | No |
| view_analytics | Yes | Yes | Yes | Yes | Yes |
| manage_automation | Yes | Yes | Yes | No | No |
| manage_follow_ups | Yes | Yes | Yes | Yes | Yes |

## Endpoint-level enforcement

- Register/login/refresh/logout: authentication rules as described.
- `/leads`: role and assignment checks in `LeadService`.
- Lead delete: owner/admin.
- Sales lead listing/detail/update/duplicate: restricted to assigned leads.
- Qualification: sales assigned visibility; all-role `qualify_leads`.
- Follow-ups: all roles have `manage_follow_ups`.
- Health: public.

The backend does not currently apply a dedicated role dependency on all routes through `require_role_permission`; most routes rely on `get_current_user` plus service-level permission checks.

## Organization isolation

The backend derives `organization_id` from the public profile and compares it with lead organization IDs. Supabase RLS provides an additional database boundary. Frontend organization IDs must not be submitted as authorization data.

