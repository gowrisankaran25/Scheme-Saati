# API reference (`/api/v1`)

The API is **read-mostly** and intentionally conservative. It exposes the curated
scheme library, the deterministic eligibility engine, the assistant and the
signed-in citizen's own records. It never submits a government application and
never claims official verification.

## Conventions

- Base URL: `http://127.0.0.1:5000/api/v1`
- Responses are JSON. Successful payloads include `"ok": true`.
- Errors use:

```json
{
  "ok": false,
  "error": "not_found",
  "message": "Scheme not found.",
  "status": 404
}
```

- Auth: a browser session (Flask-Login) **or** an `X-API-Key` header when
  `PUBLIC_API_KEY` is set. Key auth is intended for server-to-server reads; it has
  no citizen identity, so user-scoped endpoints still require a session.
- Browser `POST`/`PUT`/`DELETE` calls must send the CSRF token from
  `window.SS.csrfToken` as `X-CSRFToken`.
- Rate limits apply per IP: scheme reads 120/min, eligibility 60/min, chat 20/min.
  Testing config disables them.

## Discovery

### `GET /health`

```json
{
  "ok": true,
  "app": "Scheme Saathi",
  "time": "2026-12-08T04:59:15.019019Z",
  "data_status": "sample",
  "llm_provider": "none",
  "schemes": 24
}
```

### `GET /stats`

Public aggregate counts: `totals`, `by_category`, `by_level`, `verdicts`.
No personal data.

### `GET /categories`

Returns `categories[]` (`slug`, `label`, `icon`, `description`, `count`) and
`states[]` for filter controls.

### `GET /schemes`

Query parameters:

| Name | Type | Notes |
| --- | --- | --- |
| `q` | string | Free-text search across name, department, tags |
| `category` | string | Category slug |
| `state` | string | State name, or `central` |
| `level` | string | `central` or `state` |
| `page` | int | default 1 |
| `per_page` | int | default 20, max 50 |

Response fields: `items`, `page`, `pages`, `per_page`, `total`, `has_next`,
`has_prev`, plus `data_status_note`.

### `GET /schemes/<slug>`

Returns `scheme` with `eligibility_rules`, `required_documents`,
`application_process`, source metadata and `data_status`.

### `GET /schemes/<slug>/checklist` 🔒

Session required. Returns the checklist with the citizen's matches:
`items`, `total`, `done`, `percent`, `mandatory_total`, `mandatory_done`.

## Eligibility

### `GET|POST /eligibility` 🔒

Uses the saved profile. `POST` may include a `profile` object whose keys are
limited to `FIELD_SPECS`; unknown keys are ignored.

```json
{
  "profile": {
    "occupation": "farmer",
    "state": "Tamil Nadu",
    "annual_income": 96000,
    "landholding_acres": 1.5
  }
}
```

Query parameters: `verdict` (`eligible|potentially_eligible|ineligible`) and
`limit` (default 50, max 100).

Response:

```json
{
  "ok": true,
  "verdicts": ["eligible", "potentially_eligible", "ineligible"],
  "summary": {"total": 24, "counts": {...}, "actionable": 7},
  "missing_fields": [{"field": "landholding_acres", "label": "...", "question": "..."}],
  "applied_overrides": ["occupation", "state"],
  "results": [
    {
      "slug": "pm-kisan",
      "verdict": "eligible",
      "score": 100,
      "confidence": 100,
      "rules": [{"label": "...", "status": "passed", "expected": "...", "actual": "..."}],
      "scheme": {"id": 1, "slug": "pm-kisan", "data_status": "sample", "official_url": "..."}
    }
  ],
  "disclaimer": "Rule-based guidance only. Verify on the official portal."
}
```

### `GET /eligibility/<slug>` 🔒

Single-scheme assessment using the saved profile: `{ "ok": true, "result": {...} }`.

## Citizen records 🔒

All endpoints require a session and are scoped to the signed-in user.

| Endpoint | Returns |
| --- | --- |
| `GET /me` | User summary (phone masked), profile facts + completion, counts |
| `GET /saved-schemes` | Bookmarked schemes |
| `PUT /saved-schemes/<slug>` | Save a scheme (`201` when newly saved) |
| `DELETE /saved-schemes/<slug>` | Remove a bookmark |
| `GET /applications` | Personal application records and status labels |
| `GET /documents` | Uploaded documents (no file bytes) |
| `GET /notifications` | Last 100 notifications |

## Assistant

### `POST /chat` 🔒

```json
{
  "message": "What documents do I need for PM Kisan?",
  "language": "en",
  "session_id": 12
}
```

- `language` is optional; script detection fills it in.
- Omit `session_id` to start a new conversation.
- Response: `answer`, `sources[]`, `suggestions[]`, `trace[]`, `provider`
  (`offline` or the configured provider), `intent`, `language`, `session_id`.

`trace[]` steps have `agent`, `node`, `summary` and `status`.

### `GET /chat/sessions` 🔒

Returns the 25 most recent sessions with `id`, `title`, `language`,
`message_count`, `updated_at`.

## Reference

### `GET /field-specs`

Machine-readable rule vocabulary: `fields` (type, choices, label, question) and
`verdicts`. Useful for building matching forms without hard-coding field names.

## Status codes

| Code | Meaning |
| --- | --- |
| 200 | Success |
| 201 | Created (new saved scheme) |
| 400 | Malformed request |
| 401 | Authentication required |
| 403 | Wrong role (admin endpoints) |
| 404 | Unknown endpoint or record |
| 405 | Method not allowed |
| 422 | Validation error / missing profile |
| 429 | Rate limited (`Retry-After` header) |

## Non-goals

- No government application submission.
- No official verification claims.
- No access to another citizen's documents or records.
