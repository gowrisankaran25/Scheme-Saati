# Architecture

Scheme Saathi is a server-rendered Flask application with a small JSON API and a
custom multi-agent orchestration layer. This document explains how the pieces fit
together and where to extend them.

## High-level view

```
Browser (Bootstrap + vanilla JS)
   │  HTML forms, fetch() chat/search
   ▼
Flask app factory (app/__init__.py)
   ├─ Blueprints: main, auth, schemes, applications, documents,
   │              chatbot, admin, api
   ├─ Services: i18n, llm, rag, ocr, notifications, analytics
   ├─ Agents: 9-node StateGraph (7 agents + routing/synthesis)
   └─ SQLAlchemy models (SQLite / PostgreSQL)
   ▼
Uploads on disk (per-user folders) + audit log + notifications
```

## Request lifecycle

1. `create_app()` loads `config.py`, registers extensions, blueprints, Jinja
   filters/globals, i18n, security headers, error handlers and CLI commands.
2. `before_request` resolves the language from the session, cookie or
   `Accept-Language` and refreshes the CSRF token for forms.
3. Routes validate input (WTForms or explicit checks), call a service, persist
   through SQLAlchemy and render a template or JSON.
4. Sensitive actions call `log_action()` (audit log) and, where relevant,
   `notify_*()` helpers.

## Agent graph

`app/agents/graph.py` implements a minimal LangGraph-compatible `StateGraph`:

- Nodes are plain functions `(state) -> partial_state`.
- Edges are declared with `add_edge` / `add_conditional_edges`.
- The compiled graph runs once per chat turn and appends a step to `state["trace"]`.

Node order for a typical question:

```
language → intent → profile → discovery → eligibility → documents
         → guidance → followup → synthesize
```

The graph is deliberately tolerant: a failing node records an error in
`state["errors"]` and the run continues with the best available answer. The
offline synthesizer never invents scheme facts; it renders retrieved rules,
documents and official links. When `LLM_PROVIDER` is configured, the synthesizer
adds prose on top of the same grounded context and the UI labels it
**AI-enhanced**.

### Why a rule engine for eligibility

Eligibility is the part users will act on, so it must be explainable and
repeatable. `app/schemes/eligibility.py` evaluates JSON criteria from the
database:

- operators: `eq`, `neq`, `in`, `nin`, `gte`, `lte`, `gt`, `lt`, `between`,
  `truthy`, `falsy`, `contains`, `any_of`
- hard vs soft rules (soft failures reduce confidence but do not disqualify)
- missing facts produce `potentially_eligible` plus a targeted follow-up question
- each rule keeps `label`, `expected`, `actual`, `status` and `detail`

The LLM is never allowed to override this verdict.

## Retrieval (RAG)

`app/services/rag.py` builds a lightweight index over scheme name, description,
tags, department and eligibility summary. Embeddings are hashed bag-of-words
vectors with cosine similarity, blended with keyword overlap and boosts for
category/state matches. The retriever cache is tied to the SQLAlchemy session so
admin edits invalidate stale objects safely. No external vector database is
required for the demo; swap in pgvector or a hosted embedding API for scale.

## Documents

`app/services/ocr.py`:

1. Validates the file type by magic bytes (`app/utils/security.py`).
2. PDFs: extracts the text layer with PyMuPDF.
3. Images: uses Tesseract via `pytesseract` when the binary is present.
4. Falls back to `ocr_unavailable` / `needs_review`; the file is still stored for
   the owner to review manually.
5. Extracts advisory fields (document type hints, masked numbers) with regex.

`app/documents/services.py` maps required document names to document types and
matches uploaded files to a scheme checklist. A match is a convenience, not a
verification.

## Data model

Fourteen models in `app/models/`:

| Model | Table | Purpose |
| --- | --- | --- |
| `User` | `users` | Citizens and admins, auth state, preferences |
| `CitizenProfile` | `citizen_profiles` | Eligibility facts and completion % |
| `GovernmentScheme` | `government_schemes` | Curated scheme library + data status |
| `EligibilityCriteria` | `eligibility_criteria` | JSON rules per scheme |
| `RequiredDocument` | `required_documents` | Checklist definitions |
| `UploadedDocument` | `uploaded_documents` | Files, hashes, extraction, review |
| `SavedScheme` | `saved_schemes` | Bookmarks |
| `Application` | `applications` | Personal tracking records |
| `ApplicationStatusHistory` | `application_status_history` | Timeline entries |
| `Notification` | `notifications` | In-app alerts |
| `ChatSession` / `ChatMessage` | `chat_sessions` / `chat_messages` | Conversations + traces |
| `AdminUser` | `admin_users` | Admin metadata / level |
| `EligibilityCheck` | `eligibility_checks` | Analytics for assessments |
| `AuditLog` | `audit_logs` | Append-only sensitive action log |

`docs/schema.json` can be regenerated with `flask export-schema`.

## Internationalisation

`app/services/i18n.py` holds translation keys for English, Tamil and Hindi UI
strings. `t()` is injected into templates. Language is stored in the session and
applied through `/language/<code>`. Scheme descriptions remain in English because
they mirror official text; `name_ta` and `name_hi` exist for curated translations.

## Security boundaries

- Admin routes use `admin_required`; the API uses session or optional `X-API-Key`.
- Documents are looked up with `id + user_id`; a foreign document returns 404.
- Uploads are renamed with UUIDs and stored under `uploads/user_<id>/`.
- CSRF is enforced for browser forms; the API expects a session or API key and is
  read-mostly.
- CSP allows the specific CDNs used by the UI; no inline event handlers are needed
  by the app's own scripts.

## Extension points

- Add a scheme: `flask` shell or Admin → New scheme; supply criteria/documents JSON.
- Add an agent: write a node in `app/agents/nodes.py`, register it in the graph and
  add a trace label in `static/js/app.js`.
- Replace the LLM: implement the OpenAI-compatible client in `app/services/llm.py`.
- Scale retrieval: replace `HashingEmbedder` with a provider-backed embedder.
- Scale rate limits: swap `app/utils/decorators.py` for Flask-Limiter + Redis.
