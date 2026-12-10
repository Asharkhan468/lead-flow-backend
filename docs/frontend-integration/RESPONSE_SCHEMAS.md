# Response Schemas

## AuthTokenResponse

```json
{
  "access_token":"<jwt>",
  "refresh_token":"<refresh-token-or-null>",
  "token_type":"bearer",
  "expires_in":3600,
  "expires_at":"2026-12-07T12:00:00Z",
  "user":{
    "id":"<uuid>",
    "email":"user@example.com",
    "organization_id":"<uuid>",
    "role":"sales_rep",
    "is_active":true
  }
}
```

All token values are strings; expiry fields can be null. `expires_at` is a datetime.

## RegistrationResponse

```json
{"message":"Registration submitted. Verify your email before signing in.","email_verification_required":true}
```

## LeadResponse

```json
{
  "id":"<uuid>",
  "organization_id":"<uuid>",
  "full_name":"Jordan Lee",
  "email":"jordan@example.com",
  "phone":"+1 555 010 2000",
  "company_name":"Northstar Growth",
  "website":"https://northstar.example",
  "industry":"digital marketing",
  "employee_count":12,
  "service_required":"Google Ads",
  "monthly_budget":"5000.00",
  "currency":"USD",
  "requirements":"Improve lead generation",
  "urgency":"high",
  "lead_source":"website",
  "qualification_status":"pending",
  "lead_score":0,
  "priority":"unclassified",
  "status":"new",
  "assigned_to":"<uuid-or-null>",
  "contact_consent":true,
  "icp_evidence":{
    "service_fit":{"value":null,"evidence":null,"source_field":null},
    "industry_fit":{"value":null,"evidence":null,"source_field":null},
    "active_campaign_count":{"value":null,"evidence":null,"source_field":null},
    "website_lead_capture":{"value":null,"evidence":null,"source_field":null},
    "decision_maker_involved":{"value":null,"evidence":null,"source_field":null},
    "verified_tools":{"value":null,"evidence":null,"source_field":null},
    "workflow_automation_gap":{"value":null,"evidence":null,"source_field":null}
  },
  "created_at":"2026-12-07T10:00:00Z",
  "updated_at":"2026-12-07T10:00:00Z"
}
```

- `monthly_budget` serializes as a JSON decimal string in Pydantic JSON mode.
- Enum values are strings.
- `LeadResponse.model_config(extra="allow")`, so database-added fields may appear even though not listed. Do not rely on undocumented fields.

## LeadListResponse

```json
{
  "success":true,
  "data":[{"id":"<uuid>"}],
  "pagination":{"page":1,"page_size":20,"total":1,"total_pages":1}
}
```

The example `data` element is shortened; actual elements use the complete `LeadResponse` shape.

## Duplicate response

```json
{"is_duplicate":true,"matches":[{"id":"<uuid>"}]}
```

Matches use complete `LeadResponse` values.

## LeadScore

```json
{
  "id":"<uuid>",
  "organization_id":"<uuid>",
  "lead_id":"<uuid>",
  "total_score":80,
  "priority":"high",
  "criteria_breakdown":{
    "_score_metadata":{"fit_classification":"excellent"}
  },
  "scoring_version":"icp-v1",
  "is_complete":true,
  "created_at":"2026-12-07T10:00:00Z",
  "fit_classification":"excellent"
}
```

Allowed fit: excellent, good, moderate, poor, insufficient_data.

## LeadAnalysis

```json
{
  "id":"<uuid>",
  "organization_id":"<uuid>",
  "lead_id":"<uuid>",
  "provider":"gemini",
  "model":"gemini-3.5-flash-lite",
  "summary":"A concise qualification summary.",
  "extracted_requirements":{},
  "intent_indicators":{},
  "missing_information":[],
  "suggested_next_action":"Schedule a discovery call.",
  "confidence":"0.9000",
  "analysis_status":"completed",
  "qualification":"qualified",
  "buying_intent":"high",
  "recommended_priority":"high",
  "identified_problems":["Low lead volume"],
  "workflow_gaps":["No automated routing"],
  "icp_score_snapshot":{},
  "error_code":null,
  "raw_result":{},
  "created_at":"2026-12-07T10:00:00Z"
}
```

Actual numeric confidence may serialize as a decimal string in JSON mode.

## Qualification history

```json
{"lead_id":"<uuid>","scores":[],"analyses":[]}
```

## EmailDraft

```json
{
  "id":"<uuid>",
  "organization_id":"<uuid>",
  "lead_id":"<uuid>",
  "recipient":"jordan@example.com",
  "subject":"Following up on Google Ads",
  "body":"Email body",
  "tone":"professional",
  "status":"draft",
  "created_by":"<uuid>",
  "approved_by":null,
  "approved_at":null,
  "sent_at":null,
  "provider_message_id":null,
  "error_details":{},
  "next_follow_up_date":"2026-12-10T10:00:00Z",
  "created_at":"2026-12-07T10:00:00Z",
  "updated_at":"2026-12-07T10:00:00Z"
}
```

Status allowed: draft, pending_review, approved, rejected, manually_sent, sent, simulated, failed.

## Follow-up send

```json
{
  "draft_id":"<uuid>",
  "status":"simulated",
  "sent_at":null,
  "provider_message_id":null,
  "simulated":true,
  "error":null
}
```

## Follow-up list and stats

```json
{"drafts":[],"total":0}
```

```json
{"total_drafts":0,"pending_review":0,"approved":0,"sent":0,"simulated":0,"rejected":0,"failed":0}
```

