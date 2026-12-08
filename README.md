# Scheme Saathi

**A multi-agent AI companion for Indian government scheme discovery, eligibility
explanation, document preparation and application guidance.**

Scheme Saathi was built for **GENISYS '27 Agentic AI Hackathon**. It is a working
Flask application — not a mock-up — with a real database, a deterministic
eligibility engine, a nine-node agent graph, OCR-ready document handling and a
versioned JSON API.

**Live demo:** <https://scheme-saathi-production.up.railway.app> ·
**Project site:** <https://gowrisankaran25.github.io/Scheme-Saati/>

> Demo accounts: `demo@schemesaathi.local / Demo@12345` (citizen) and
> `admin@schemesaathi.local / Admin@12345` (administrator). These are seed
> credentials for the hackathon build — change them before any real deployment.

> **Data honesty:** every seeded scheme is marked **sample data** until an
> administrator compares it with the official source. Scheme Saathi is not a
> government portal. It never submits an application, never claims official
> verification and always links back to the department source.

---

## What it does

| Area | Capability |
| --- | --- |
| Discovery | Search and filter 24 curated schemes by category, state, level and free text; semantic suggestions while typing |
| Eligibility | Explainable, rule-by-rule assessment with `eligible`, `potentially_eligible` and `ineligible` verdicts and follow-up questions for missing facts |
| Documents | Upload PDF/JPG/PNG/WEBP with consent, extract text, build per-scheme checklists, owner review with a clear "not official verification" notice |
| Guidance | Step-by-step application paths, official links, fees/deadline reminders and "what to bring" lists |
| Assistant | Multilingual (English / தமிழ் / हिन्दी) chat that routes to specialised agents and shows an agent trace; optional voice input and read-aloud |
| Tracking | Personal application diary with status history, progress percentage and withdrawals |
| Notifications | Saved-scheme, document, application and follow-up alerts stored per citizen |
| Admin | Scheme library management, sample→verified review workflow, citizen directory, analytics and an append-only audit log |
| API | Read-mostly `/api/v1` JSON API for schemes, eligibility, checklists, chat and a citizen's own records |

## The seven agents

The agent layer is a custom LangGraph-compatible `StateGraph` in
`app/agents/graph.py`. A run is traced node by node and the trace is returned to
the UI and stored with the chat message.

1. **User Profiling** — loads the citizen profile and identifies missing facts.
2. **Scheme Discovery** — hybrid retrieval (RAG) over the curated library.
3. **Eligibility Assessment** — deterministic rule engine, no hallucinated rules.
4. **Document Verification** — maps uploaded files to required documents (advisory only).
5. **Application Guidance** — official process steps and links; never submits.
6. **Multilingual Voice** — language detection and translation of response scaffolding.
7. **Follow-up** — reminders, next questions and stale-application nudges.

Supporting nodes: language detection, intent routing and response synthesis.
If an OpenAI-compatible LLM is configured, synthesis is AI-enhanced; otherwise a
fully deterministic offline response is produced and clearly labelled
**Offline reasoning** in the UI.

## Technology

- Python 3.11+ (developed on 3.14), Flask 3, Flask-SQLAlchemy, Flask-Login, Flask-WTF
- SQLite by default (PostgreSQL-compatible models); SQLAlchemy 2
- Bootstrap 5, Bootstrap Icons, Chart.js, vanilla JS, Web Speech API
- PyMuPDF for PDF text layers, Pillow for image validation, optional Tesseract OCR
- Custom hashed embeddings + keyword overlap for RAG (no external vector service)
- pytest suite covering auth, eligibility, agents, documents, API and admin

## Quick start (Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
$env:FLASK_APP = "run.py"
flask init-db
flask seed
python run.py
```

Open <http://127.0.0.1:5000>.

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
export FLASK_APP=run.py
flask init-db
flask seed
python run.py
```

### Demo accounts

| Role | Email | Password |
| --- | --- | --- |
| Citizen | `demo@schemesaathi.local` | `Demo@12345` |
| Administrator | `admin@schemesaathi.local` | `Admin@12345` |

Change these (and `SECRET_KEY`) before any public deployment. Seed credentials
come from `SEED_ADMIN_*` / `SEED_DEMO_*` in `.env`.

## CLI commands

```bash
flask init-db                 # create tables + upload folder
flask seed [--reset]          # load 24 schemes and demo accounts
flask reset-demo              # rebuild demo saves/applications/notifications
flask create-admin            # create or promote an administrator
flask notify-scan --days 7    # generate follow-up reminders
flask ocr-status              # check PDF/OCR backends
flask export-schema           # write docs/schema.json
flask routes                  # list every URL rule
```

## Project structure

```
Scheme Saati/
├─ app/
│  ├─ __init__.py            app factory, filters, security headers, errors
│  ├─ agents/                state, graph, language, nodes, responses, orchestrator
│  ├─ api/                   /api/v1 JSON API
│  ├─ admin/                 admin blueprint (RBAC via admin_required)
│  ├─ applications/          citizen application tracking
│  ├─ auth/                  registration, login, profile, password
│  ├─ chatbot/               assistant UI + chat service + persistence
│  ├─ documents/             upload, extraction, checklists, review
│  ├─ main/                  landing, dashboard, notifications, language
│  ├─ models/                14 SQLAlchemy models
│  ├─ schemes/               browse, detail, eligibility engine, services
│  ├─ services/              analytics, i18n, llm, rag, ocr, notifications
│  └─ utils/                 decorators, security, validators, audit, seed
├─ database/schemes_seed.json  curated sample library (24 schemes)
├─ docs/                     API, architecture, deployment, demo, schema
├─ static/{css,js}           design system, app.js, charts.js, voice.js
├─ templates/                Jinja templates (public, citizen, admin, errors)
├─ tests/                    pytest suite
├─ config.py                 environment-driven configuration
├─ requirements.txt
├─ run.py                    development entry point
└─ .env.example
```

## Data quality workflow

1. New or imported schemes are stored as `data_status = "sample"`.
2. The public UI labels every sample record and shows a "verify on the official
   portal" notice.
3. An administrator reviews the record against the official source and marks it
   `verified` from **Admin → Data freshness** (or the scheme list).
4. "Verified" means *an administrator checked this record*. It is **not** a
   government certification and does not make Scheme Saathi an official channel.
5. Every verify/unverify/toggle action is written to the audit log.

Sample schemes use real, well-known official portals (for example
`https://pmkisan.gov.in`), but benefit amounts, rules and document lists must
still be confirmed on those portals before relying on them.

## Security

- Passwords hashed with Werkzeug (`generate_password_hash`), strength policy enforced
- Role-based access control for admin routes; per-user ownership checks on documents
- CSRF protection on every mutating browser form (Flask-WTF)
- SQLAlchemy parameterised queries (no string-built SQL)
- Upload restrictions: extension allow-list, magic-byte sniffing, size/quota limits,
  randomised stored filenames, per-user folders
- Document consent required before processing; owner-only download
- Security headers and a restrictive Content-Security-Policy
- In-process rate limiting on login, registration, upload, chat and API routes
  (swap for Flask-Limiter + Redis in production)
- Append-only audit log for sensitive actions

## Tests

```bash
.\.venv\Scripts\python.exe -m pytest tests -q
```

53 tests cover authentication, the eligibility engine, the agent graph, chat
persistence, document upload/ownership/checklists, the JSON API and admin
workflows.

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [API reference](docs/API.md)
- [Deployment guide](docs/DEPLOYMENT.md)
- [Railway deployment](docs/RAILWAY.md)
- [Demo workflow](docs/DEMO.md)
- [Database schema](docs/schema.json) (generate with `flask export-schema`)

## Configuration

Copy `.env.example` to `.env`. The important switches:

| Variable | Purpose |
| --- | --- |
| `SECRET_KEY` | Session signing key — set a long random value |
| `DATABASE_URL` | Empty = SQLite in `database/`; or a PostgreSQL URL |
| `LLM_PROVIDER` | `none` (offline, default), `openai`, `openrouter`, `gemini`, `ollama` |
| `LLM_API_KEY`, `LLM_MODEL`, `LLM_BASE_URL` | Provider credentials |
| `TESSERACT_CMD` | Path to the Tesseract binary (optional) |
| `MAX_UPLOAD_MB` | Upload size limit |
| `RATE_LIMIT_ENABLED` | In-process rate limiting (disable for a local demo) |
| `SEED_*` | Demo/admin seed credentials |

## Known limitations

- **Tesseract is optional.** Without it, image OCR returns `ocr_unavailable` and
  the file is kept for manual review; PDF text layers still extract via PyMuPDF.
- The offline assistant is intentionally deterministic. Configure an
  OpenAI-compatible provider for free-form AI synthesis.
- Sample scheme text is English only; UI chrome is translated to Tamil and Hindi.
  Scheme names have optional `name_ta` / `name_hi` fields for future curation.
- Rate limiting is in-process and resets on restart.
- The prototype tracks applications manually; it cannot read government portals.

## License / hackathon note

Built as a hackathon prototype. Government scheme names and links belong to their
respective departments. Always verify eligibility, benefits and deadlines on the
official portal before applying.
