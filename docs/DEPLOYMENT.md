# Deployment guide

Scheme Saathi runs anywhere Python 3.11+ runs. SQLite is fine for a demo; use
PostgreSQL and a WSGI server for anything public.

## 1. Prepare the host

- Python 3.11 or newer
- A writable `uploads/` directory and a writable `database/` directory (or a
  PostgreSQL server)
- Optional: the Tesseract binary for image OCR
- Optional: an OpenAI-compatible API key for AI-enhanced answers

## 2. Install

```bash
git clone <repository-url> scheme-saathi
cd scheme-saathi
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## 3. Configure

```bash
cp .env.example .env
```

Edit `.env`:

```ini
FLASK_ENV=production
SECRET_KEY=<long random value>
DATABASE_URL=postgresql+psycopg://scheme_user:password@localhost:5432/scheme_saathi
SESSION_COOKIE_SECURE=true
MAX_UPLOAD_MB=8
RATE_LIMIT_ENABLED=true

# Optional AI provider
LLM_PROVIDER=openai
LLM_API_KEY=sk-...
LLM_MODEL=gpt-4o-mini

# Optional OCR
TESSERACT_CMD=/usr/bin/tesseract
OCR_LANGUAGE=eng
```

Generate a secret:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

`.env` is git-ignored. Never commit it.

## 4. Database

### SQLite (default)

```bash
export FLASK_APP=run.py
flask init-db
flask seed
```

The database file lives in `database/`. It is git-ignored.

### PostgreSQL

```bash
pip install "psycopg[binary]"
createdb scheme_saathi
export FLASK_APP=run.py
flask init-db
flask seed
```

Models use portable SQLAlchemy types. For schema changes in a long-lived
deployment, add Flask-Migrate/Alembic and generate revisions instead of relying on
`create_all`.

## 5. Run with a WSGI server

### Gunicorn (Linux/macOS)

```bash
pip install gunicorn
gunicorn -w 4 -b 0.0.0.0:8000 "run:app"
```

### Windows

Use Waitress:

```powershell
pip install waitress
waitress-serve --listen=0.0.0.0:8000 run:app
```

Run multiple workers only after moving rate limiting to Redis (see below) and
ensuring uploads live on shared storage.

## 6. Reverse proxy and HTTPS

Example nginx server block:

```nginx
server {
    listen 443 ssl;
    server_name schemes.example.org;

    client_max_body_size 10m;

    location /static/ {
        alias /srv/scheme-saathi/static/;
        expires 7d;
        add_header Cache-Control "public";
    }

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

Set `SESSION_COOKIE_SECURE=true` and serve only over HTTPS. Ensure
`ProxyFix` trusts only your proxy if you add it (the app reads
`X-Forwarded-For` through Werkzeug's request object).

## 7. Uploads and privacy

- Keep `uploads/` outside the web root (the app serves files only through an
  ownership-checked download route).
- Back up uploads and the database together.
- Documents contain personal data. Define retention: deleting a document removes
  the file and row; deleting a user cascades their records.
- Do not enable directory listing or static serving of the uploads folder.

## 8. Production hardening

| Item | Action |
| --- | --- |
| Secrets | Strong `SECRET_KEY`; rotate seed passwords |
| Cookies | `SESSION_COOKIE_SECURE=true`, HTTPS only |
| Rate limits | Install Flask-Limiter + Redis; replace the in-process decorator |
| Workers | Shared upload storage (S3/NFS) if running multiple hosts |
| Logs | Ship application logs; audit log stays in the database |
| Backups | Nightly database dump + uploads snapshot |
| Monitoring | Health check `GET /api/v1/health`; alert on 5xx rate |
| OCR | Install Tesseract + language packs, or accept `ocr_unavailable` |
| AI | Set spend limits on the LLM key; the offline path always works |

## 9. Post-deploy checks

```bash
curl -fsS https://schemes.example.org/api/v1/health
flask ocr-status
flask notify-scan --days 7   # schedule daily with cron/Task Scheduler
```

Create your own administrator and disable or change the seeded demo accounts:

```bash
flask create-admin
```

Then update `SEED_DEMO_*`/`SEED_ADMIN_*` or remove the demo user before opening the
site to the public.

## 10. Troubleshooting

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| `RuntimeError: SECRET_KEY must be set` | Production config without a key | Set `SECRET_KEY` in `.env` |
| Uploads return 413 | Reverse proxy limit | Raise `client_max_body_size` and `MAX_UPLOAD_MB` |
| OCR status `ocr_unavailable` | Tesseract missing | Install it and set `TESSERACT_CMD` |
| Login loops | Secure cookie over HTTP | Use HTTPS or set `SESSION_COOKIE_SECURE=false` locally |
| Rate limited during a demo | Shared IP / in-process limiter | Raise limits or set `RATE_LIMIT_ENABLED=false` for the demo |
| Empty scheme list | Seed not run | `flask seed` |
