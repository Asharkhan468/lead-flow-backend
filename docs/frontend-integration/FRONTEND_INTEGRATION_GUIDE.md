# Frontend Integration Guide

## Environment configuration

```env
NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000
```

Do not add `SUPABASE_SERVICE_ROLE_KEY`, Gemini key, JWT secret, or database credentials to frontend environment variables.

The backend permits browser origins `http://localhost:3000` and
`http://127.0.0.1:3000`. Add the exact deployed frontend origin to the
backend's CORS allowlist before deploying the frontend. Do not use a wildcard
origin when credentials are enabled.

## API client

```typescript
const BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const accessToken = getAccessToken();
  const headers = new Headers(init.headers);
  headers.set("Content-Type", "application/json");
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);

  const response = await fetch(`${BASE_URL}${path}`, { ...init, headers });
  const text = await response.text();
  const body = text ? JSON.parse(text) : null;

  if (!response.ok) {
    throw { status: response.status, body };
  }
  return body as T;
}
```

FastAPI Pydantic validation errors use `{"detail":[...]}`. Application errors use `{"detail":"..."}`.

## Token storage

Prefer an HttpOnly secure cookie with your frontend framework if it can coordinate with bearer-based APIs. If storing in browser storage, use it only as appropriate for the threat model and never expose it through logs or analytics. Always clear tokens on logout.

## Login

```typescript
const result = await api<{
  access_token: string;
  refresh_token: string | null;
  expires_in: number | null;
  user: { id:string; email:string; organization_id:string; role:string; is_active:boolean };
}>("/api/v1/auth/login", {
  method:"POST",
  body:JSON.stringify({ email:"user@example.com", password:"password" })
});
setAccessToken(result.access_token);
setRefreshToken(result.refresh_token);
```

## Authenticated GET

```typescript
const me = await api<{
  id:string; email:string; organization_id:string; role:string; is_active:boolean;
}>("/api/v1/auth/me");
```

## Lead creation

```typescript
await api("/api/v1/leads", {
  method:"POST",
  body:JSON.stringify({
    full_name:"Jordan Lee",
    email:"jordan@example.com",
    company_name:"Northstar Growth",
    status:"new",
    contact_consent:true
  })
});
```

## AI analysis

```typescript
await api(`/api/v1/leads/${leadId}/qualification/analyze`, { method:"POST" });
```

Then refresh qualification history and lead detail.

## Follow-up generation

```typescript
await api(`/api/v1/leads/${leadId}/follow-ups/generate`, {
  method:"POST",
  body:JSON.stringify({ tone:"professional", purpose:"follow_up" })
});
```

## Approve/reject

```typescript
await api(`/api/v1/leads/follow-ups/${draftId}/approve`, {
  method:"POST",
  body:"{}"
});

await api(`/api/v1/leads/follow-ups/${draftId}/reject`, {
  method:"POST",
  body:JSON.stringify({ reason:"Needs more context" })
});
```

## Dashboard data

```typescript
const stats = await api<{
  total_drafts:number;
  pending_review:number;
  approved:number;
  sent:number;
  simulated:number;
  rejected:number;
  failed:number;
}>("/api/v1/leads/follow-ups/stats");
```

Do not add dashboard metrics that lack endpoints.

## Centralized error handling

```typescript
function getErrorMessage(error: unknown): string {
  const value = error as { status?: number; body?: any };
  if (typeof value.body?.detail === "string") return value.body.detail;
  if (Array.isArray(value.body?.detail)) {
    return value.body.detail.map((item:any) =>
      `${item.loc?.slice(-1)[0] ?? "field"}: ${item.msg}`
    ).join("\n");
  }
  if (value.status === 401) return "Session expired. Please sign in again.";
  return "An unexpected error occurred.";
}
```

## Loading and empty states

- Lead list: skeleton while loading; show `No leads found` when `data=[]`.
- Lead detail: not-found state for `404`.
- Qualification history: empty arrays are valid, not an error.
- Follow-up list: empty `drafts` and `total=0`.
- Stats: zero values are valid.

## Form validation

Match backend constraints:

- Lead full name 1-300 and email valid.
- Phone 7-15 digits.
- Website starts with HTTP/HTTPS.
- Employee count/budget >=0.
- Currency 3 characters.
- Follow-up subject 1-500; body 1-10000; tone <=100; recipient EmailStr.
- Schedule date must be future.

Do not trust frontend validation alone.

## Pagination and filtering

Lead list supports `page`, `page_size`, sorting, search, status, industry, source, company, priority, assignee, and date range. Follow-up list supports status, page, and page size. No cursor pagination is implemented.

## Mutation refresh rules

- Create/update/delete lead: refresh lead list and detail.
- Recalculate/analyze: refresh lead detail, qualification history, and lead list if score/priority may change.
- Generate/edit/approve/reject/send/schedule draft: refresh draft detail/list/stats.
- Delete lead: navigate to a list and remove stale detail state.

## Organization context

Keep `organization_id` in session/display state from `/me`. Never let the user submit it to control access.

## Role UI

Hide delete and organization/member controls unless owner/admin. Hide assignment UI. Sales users should see only assigned lead pages. Still depend on backend enforcement.

## Expired session

On `401`, attempt refresh once. If refresh fails, clear tokens and redirect to login.

