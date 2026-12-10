# Module 3: Authentication and Authorization

## Architecture

LeadFlow AI uses Supabase Auth as the identity provider. FastAPI routes validate
Pydantic requests and Supabase SDK responses, cryptographically verify access
tokens, and resolve the public `users` record from the same Supabase project.

Ordinary data operations use a user-scoped Supabase client. Row Level Security
(RLS) remains enabled. The service-role key must not be configured or used for
ordinary user-facing requests.

## API endpoints

- `POST /api/v1/auth/register`
- `POST /api/v1/auth/login`
- `POST /api/v1/auth/logout`
- `POST /api/v1/auth/refresh`
- `GET /api/v1/auth/me`

Registration request:

```json
{
  "email": "owner@example.com",
  "password": "StrongPass123",
  "organization_name": "Example Agency"
}
```

Login request:

```json
{
  "email": "owner@example.com",
  "password": "StrongPass123"
}
```

The login response contains only the access token, optional refresh token,
expiry fields, token type, and trusted public profile. Passwords are never
returned or stored by the application.

## Password policy

Passwords must meet `AUTH_PASSWORD_MIN_LENGTH` (default 12) and include
uppercase, lowercase, and numeric characters. Supabase Auth remains the
password storage and verification authority.

## JWT verification

The verification layer uses Supabase Auth's official `get_claims` flow when
supported, which validates asymmetric or configured signing keys and supports
Supabase key rotation. For legacy symmetric projects, configure
`SUPABASE_JWT_SECRET` and the verifier validates HS256 tokens with issuer and
audience checks.

The decoded `sub` claim is the only identity source used to locate
`public.users`. Organization IDs, roles, and account status are loaded only from
trusted database records.

## Trusted identity

`AuthenticatedUser` contains the authenticated UUID, email, organization UUID,
database role, and active status. Account disabled and missing membership cases
are denied.

## Roles and permissions

Existing Module 2 roles (`admin`, `manager`, `sales_agent`) remain valid.
Migration `006_auth_roles.sql` adds `owner` and `sales_rep` and treats
`sales_agent` as a compatibility alias for sales-representative permissions.

| Capability | Owner | Admin | Manager | Sales Rep |
|---|---|---|---|---|
| Manage organization | Yes | Yes | No | No |
| Manage members | Yes | Yes | Limited | No |
| View all leads | Yes | Yes | Yes | No |
| View assigned leads | Yes | Yes | Yes | Yes |
| Create leads | Yes | Yes | Yes | Yes |
| Assign leads | Yes | Yes | Yes | No |
| Delete leads | Yes | Yes | Limited | No |
| View analytics | Yes | Yes | Yes | Own data |
| Manage automation | Yes | Yes | Limited | No |

Permission checks are centralized in `backend/auth/permissions.py`.

## Tenant isolation

The organization UUID comes only from `public.users`, never from request data.
All protected database operations must filter or scope through the authenticated
context and preserve RLS. Do not create a backend request client with the
service-role key for normal routes.

## Environment variables

```dotenv
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_KEY=your_publishable_or_anon_key
SUPABASE_JWT_AUDIENCE=authenticated
SUPABASE_JWT_SECRET=
AUTH_PASSWORD_MIN_LENGTH=12
```

`SUPABASE_JWT_SECRET` is optional and should be omitted for asymmetric JWKS
projects. Do not add `SUPABASE_SERVICE_ROLE_KEY` to application runtime config
unless a separately reviewed privileged workflow explicitly requires it.

## Manual migration

Run `backend/database/migrations/006_auth_roles.sql` in the Supabase SQL Editor
after taking a database backup and reviewing the SQL. It:

- expands the `public.users.role` constraint;
- adds owner/admin compatibility to relevant RLS policies;
- adds a secure auth-user trigger that creates a personal organization and owner
  public profile for first-time signups.

The trigger does not overwrite an existing public profile.

## Supabase dashboard configuration

1. Enable email/password authentication.
2. Configure the site URL and redirect URLs.
3. Choose email verification according to the deployment policy.
4. Confirm the project signing-key configuration (asymmetric JWKS or legacy
   symmetric JWT secret).
5. Keep RLS enabled on every organization-owned table.
6. Configure password and rate-limit settings in Supabase Auth.

## Logout and refresh

Logout calls the official Supabase sign-out flow. Deployment behavior may be
single-client or global depending on Supabase configuration; this implementation
does not claim guaranteed server-wide revocation.

Refresh uses Supabase's official refresh-session flow. Refresh tokens are
accepted only in the request body and are never logged.

## Testing

Run:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Unit tests cover password and role behavior. Real Supabase verification requires
two auth users in two organizations and their normal access tokens. Execute
cross-organization reads, writes, and deletes with those tokens; never use the
service-role key for RLS validation.

After migration 007, manually review and execute
`backend/database/migrations/008_lead_update_rls.sql`. It restricts lead updates
to owner/admin/manager roles or sales users updating leads assigned to themselves.
The RLS `WITH CHECK` condition prevents sales users from changing or clearing
their assignment.

## Known limitations

- Live Supabase credentials and real JWTs are required for integration tests.
- Membership invitations and organization switching are not yet implemented.
- The registration trigger's secure personal-organization behavior is a
  first-owner workflow; join-an-existing-organization should use a future
  signed-invitation workflow.
