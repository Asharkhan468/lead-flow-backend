# Error Handling

## Response formats

FastAPI/Pydantic validation:

```json
{"detail":[{"type":"string_too_short","loc":["body","full_name"],"msg":"String should have at least 1 character","input":""}]}
```

Application handlers:

```json
{"detail":"Lead not found"}
```

## Status codes

| Status | Meaning |
|---|---|
| 200 | Successful normal operation |
| 201 | Created lead/score/analysis/draft |
| 401 | Missing, malformed, expired, or invalid auth |
| 403 | Forbidden role, disabled account, or authorization denial |
| 404 | Resource absent or outside organization/assignment visibility |
| 409 | Duplicate lead or active/conflicting workflow state |
| 422 | Pydantic or application validation |
| 429 | Gemini rate limit |
| 500 | Database/internal/unexpected application failure |
| 503 | External AI/provider/service unavailable |
| 504 | Gemini timeout |

## Authentication

- Missing bearer: `401 Authentication required`
- Invalid/malformed token: `401`
- Expired token: `401`
- Disabled account: `403 Account is disabled`
- Refresh invalid/expired: `401`

## Authorization

Role denial commonly returns `403 {"detail":"Permission denied"}`. Organization or lead visibility often returns `404`, intentionally avoiding resource disclosure.

## Validation

Pydantic validates required fields, types, extra fields, lengths, ranges, enums, and email/phone/website constraints. Application validation returns `422`.

## Duplicate records

Lead conflicts return `409 {"detail":"Lead conflicts with an existing record"}`.

## Database failures

Database operations are mapped to `500 {"detail":"An internal service error occurred"}`. No raw SQL details are returned.

## AI failures

- Gemini rate limit: `429 {"detail":"AI analysis is temporarily rate-limited"}`
- Gemini timeout: `504 {"detail":"AI analysis timed out"}`
- External service unavailable: `503 {"detail":"AI analysis service is unavailable"}`

Follow-up real-provider failures are returned in the `200` send response with `status:"failed"` and `error`, not as an HTTP 503.

## Network failures

The frontend should treat transport failures, aborted requests, and DNS/TLS failures as retryable or offline states. Do not retry mutations automatically unless duplicate protections are verified.

## TypeScript mapping

```typescript
type ApiError = { status:number; body?:{detail?:unknown} };

export function mapApiError(error: ApiError) {
  switch (error.status) {
    case 401: return { code:"UNAUTHENTICATED", message:"Sign in again" };
    case 403: return { code:"FORBIDDEN", message:"You do not have permission" };
    case 404: return { code:"NOT_FOUND", message:"Resource not found" };
    case 409: return { code:"CONFLICT", message:"The operation conflicts with current state" };
    case 422: return { code:"VALIDATION", message:"Check the submitted fields" };
    case 429: return { code:"RATE_LIMITED", message:"AI service is temporarily busy" };
    case 503: return { code:"SERVICE_UNAVAILABLE", message:"AI service unavailable" };
    case 504: return { code:"TIMEOUT", message:"AI service timed out" };
    default: return { code:"INTERNAL", message:"An unexpected server error occurred" };
  }
}
```

