# Demo workflow

A 6–8 minute script for judges. Everything below works offline with the seeded
data; no external API key is required.

## Before you start

```bash
flask init-db
flask seed
python run.py
```

Open <http://127.0.0.1:5000>. Keep two browser profiles or one normal + one private
window so you can stay signed in as both the citizen and the administrator.

| Role | Email | Password |
| --- | --- | --- |
| Citizen | `demo@schemesaathi.local` | `Demo@12345` |
| Administrator | `admin@schemesaathi.local` | `Admin@12345` |

## 1. The problem, in one screen (30 s)

Start on the public landing page.

Say: *"Most eligible citizens never claim benefits because schemes are scattered
across departments, eligibility wording is dense, and document lists are unclear.
Scheme Saathi turns that into a short, explainable, multilingual path."*

Point out the honesty banner: all seeded schemes are **sample data** and link to
the official portal.

## 2. Discover and verify (60 s)

1. Click **Browse schemes**.
2. Show filters (category, state, level) and type `farmer` in search.
3. Open **PM-KISAN Samman Nidhi**.
4. Scroll the detail page:
   - benefit summary and eligibility summary,
   - **rule-by-rule** criteria,
   - required documents and official source link,
   - the "sample data — verify on the official portal" flag.

Say: *"We never invent a rule. Every claim points back to the department source."*

## 3. Explainable eligibility (90 s)

1. Sign in as the demo citizen.
2. Open **Check eligibility** (or the dashboard CTA).
3. Show the summary counts: eligible, needs more info, not eligible.
4. Filter to **Potentially eligible** and open one.
5. Point at the failed/missing rule, its expected vs actual value and the follow-up
   question.

Say: *"The rule engine is deterministic. The AI explains the result; it cannot
override it. Missing data becomes a question, not a guess."*

If time allows, edit the profile (income or landholding) and re-run to show the
verdict change.

## 4. The assistant and its agent trace (90 s)

1. Open **Assistant**.
2. Ask: `Which schemes can help a farmer in Tamil Nadu?`
3. Expand **Agent activity** under the answer: language → intent → profile →
   discovery → eligibility → synthesis.
4. Ask: `What documents do I need for PM Kisan?`
5. Ask in Tamil: `எனக்கு என்ன திட்டங்கள் கிடைக்கும்?`
   The reply switches to Tamil and the detected language chip shows `ta`.
6. Optional: click the microphone (Chrome/Edge) and speak, or the speaker icon to
   hear the answer.

Say: *"The trace is the audit trail of the agents. The badge shows whether this
answer came from the configured model or the deterministic offline reasoner."*

## 5. Documents and checklists (75 s)

1. Open **Documents**.
2. Upload a PDF or a small image as *Aadhaar card*, tick consent.
3. Open the document:
   - extracted text (advisory),
   - document type and status,
   - the "not official verification" notice,
   - owner review action.
4. Return to a scheme detail page and show the checklist progress.

Say: *"Consent is required. Files are private to the owner, stored under a random
name, and a match is a convenience — never an official verification. If Tesseract
is not installed, image OCR degrades gracefully and the file waits for manual
review; PDF text layers still extract."*

Delete the test upload afterwards if you want a clean demo.

## 6. Application tracking (45 s)

1. Open **Applications** → the seeded PM-KISAN record.
2. Show the timeline, progress bar and status history.
3. Add a status update with a note (for example `submitted`).
4. Point at the wording: this is the citizen's own diary, not an official tracker.

Say: *"We do not submit applications. We prepare people to submit correctly and
keep their own record."*

## 7. Admin data-quality loop (60 s)

Switch to the administrator window.

1. Open **Admin** → show totals, activity chart, verdict mix and system health.
2. Open **Data freshness** → a sample scheme.
3. Mark one scheme **Verified**, then show:
   - the public page flag changes,
   - the audit log entry under **Audit**.
4. Mark it back to **Sample** so the demo stays honest.
5. Open **Users** → a citizen summary (profile completeness, counts; no document
   contents).

Say: *"'Verified' means an administrator checked the record against the official
source. It is not a government certification, and every change is audited."*

## 8. Close (30 s)

Three sentences:

1. **Grounded:** curated schemes + deterministic rules + source links; the LLM
   never invents eligibility.
2. **Agentic:** seven specialised agents with a visible, stored trace.
3. **Inclusive and honest:** Tamil/Hindi/English, voice, consent-based documents,
   and a clear line between guidance and official government action.

## Backup questions and answers

- **"What if the LLM is down?"** The offline reasoner answers from the same
  grounded context; the UI labels it *Offline reasoning*.
- **"How do you stop hallucinated schemes?"** Discovery only retrieves rows from
  the database; eligibility only runs stored rules; links come from the record.
- **"Can it apply for me?"** No. It gives steps, documents and links and tracks
  what the citizen reports. No government submission exists in the code.
- **"Is the data official?"** No. Seeded records are sample data with real
  department links; the admin review workflow marks records verified only after a
  human check.
- **"How is privacy handled?"** Per-user ownership checks, random stored
  filenames, consent before processing, masked identifiers in the API, and an
  audit log for sensitive actions.
- **"What is not finished?"** Image OCR needs the Tesseract binary (optional).
  The prototype uses an in-process rate limiter and manual application tracking.

## Reset between rehearsals

```bash
flask reset-demo
```

This rebuilds the demo citizen's saves, applications and notifications without
touching the scheme library or admin accounts.
