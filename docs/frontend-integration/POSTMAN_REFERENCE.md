# Postman Reference

## Environment variables

Create an environment containing:

| Variable | Example |
|---|---|
| `baseUrl` | `http://127.0.0.1:8000` |
| `accessToken` | populated after login/refresh |
| `refreshToken` | populated after login/refresh |
| `leadId` | populated from lead creation |
| `draftId` | populated from draft generation |

Set Authorization on protected requests to:

```text
Bearer {{accessToken}}
```

The refresh endpoint does not need a bearer header.

## Suggested execution order

1. `GET /health`
2. `POST /api/v1/auth/register` or login
3. `POST /api/v1/auth/login`
4. `GET /api/v1/auth/me`
5. `POST /api/v1/leads`
6. `GET /api/v1/leads/check-duplicate`
7. `GET /api/v1/leads`
8. `GET /api/v1/leads/{{leadId}}`
9. `POST /api/v1/leads/{{leadId}}/qualification/score`
10. `POST /api/v1/leads/{{leadId}}/qualification/analyze`
11. `GET /api/v1/leads/{{leadId}}/qualification`
12. `POST /api/v1/leads/{{leadId}}/follow-ups/generate`
13. `GET /api/v1/leads/{{leadId}}/follow-ups`
14. `GET /api/v1/leads/follow-ups/{{draftId}}`
15. `PATCH /api/v1/leads/follow-ups/{{draftId}}`
16. `POST /api/v1/leads/follow-ups/{{draftId}}/approve`
17. `PATCH /api/v1/leads/follow-ups/{{draftId}}/schedule`
18. `POST /api/v1/leads/follow-ups/{{draftId}}/send`
19. `POST /api/v1/leads/follow-ups/{{draftId}}/reject` only for a valid draft/pending draft
20. `GET /api/v1/leads/follow-ups/stats`
21. `POST /api/v1/auth/refresh`
22. `POST /api/v1/auth/logout`

## Request examples

### Login

```json
{"email":"user@example.com","password":"a-strong-password"}
```

### Lead

```json
{
  "full_name":"Jordan Lee",
  "email":"jordan@example.com",
  "company_name":"Northstar Growth",
  "industry":"digital marketing",
  "status":"new",
  "contact_consent":true
}
```

### Generate draft

```json
{"tone":"professional","purpose":"follow_up"}
```

### Edit draft

```json
{"subject":"Updated subject","body":"Updated email body","recipient":"jordan@example.com"}
```

### Reject draft

```json
{"reason":"Needs a more specific call to action"}
```

### Send draft

```json
{"simulated":true}
```

### Schedule draft

```json
{"next_follow_up_date":"2026-12-10T10:00:00Z"}
```

### Refresh

```json
{"refresh_token":"{{refreshToken}}"}
```

## Active endpoint list

Register, login, logout, refresh, me, create/list/get/update/delete/check duplicate lead, qualification history/score/analyze, and all follow-up routes above.

No assignment/routing endpoints are included.

