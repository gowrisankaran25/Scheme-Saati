# Deploy to Railway

Railway builds this repo with Nixpacks, runs the commands in `railway.json`, and
gives you an HTTPS domain. The app uses PostgreSQL in production.

## What is already configured

| File | Purpose |
| --- | --- |
| `railpack.json` | Railpack build config and the authoritative start command |
| `Procfile` | Fallback `web:` process if Railpack's config file is ignored |
| `railway.json` | Legacy config-as-code: health check and restart policy |
| `.python-version` | Python 3.12 for the build |
| `requirements.txt` | `gunicorn` + `psycopg[binary]` included |
| `config.py` | Accepts Railway's `postgres://` / `postgresql://` URLs |

Start command (runs on every deploy):

```bash
flask --app run.py init-db
flask --app run.py seed
gunicorn "run:app" --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 120
```

`init-db` and `seed` are idempotent, so restarts do not duplicate schemes.

> Railway's current builder is **Railpack**. It does not read
> `railway.json`'s `deploy.startCommand` (that file is now legacy), so the start
> command lives in `railpack.json` under `deploy.startCommand`, with `Procfile`
> as a fallback. A build that fails with “No start command detected” means
> neither file was uploaded — check `.railwayignore`.

## Option A — Railway dashboard (recommended, no CLI)

1. Sign in at <https://railway.com> with GitHub.
2. **New Project → Deploy from GitHub repo →** choose
   `gowrisankaran25/Scheme-Saati`. Authorize Railway if asked.
3. In the service, open **Settings → Networking → Generate Domain**.
4. Add a database: **New → Database → Add PostgreSQL**.
5. Open the web service → **Variables → New Variable → Add Reference** and
   select the Postgres `DATABASE_URL` (or paste
   `${{Postgres.DATABASE_URL}}`). Name it `DATABASE_URL`.
6. Add the remaining variables:

   | Variable | Value |
   | --- | --- |
   | `FLASK_ENV` | `production` |
   | `SECRET_KEY` | a long random string |
   | `RATE_LIMIT_ENABLED` | `true` |
   | `SEED_ADMIN_EMAIL` | your admin email |
   | `SEED_ADMIN_PASSWORD` | a strong password (12+ chars, mixed case, digit, symbol) |
   | `SEED_DEMO_EMAIL` | `demo@schemesaathi.local` |
   | `SEED_DEMO_PASSWORD` | a strong demo password |

   Generate a secret locally:

   ```bash
   python -c "import secrets; print(secrets.token_urlsafe(48))"
   ```

7. **Deploy**. Wait for the build, then open
   `https://<your-domain>/api/v1/health`. It should return
   `{"ok": true, "schemes": 24, ...}`.
8. Sign in with the admin email/password you set. Change the demo password if you
   shared it.

> Set the seed passwords **before the first deploy**. Seeding only creates the
> accounts once; later changes to `SEED_*` do not reset existing passwords.

## Option B — Railway CLI

```bash
npm install -g @railway/cli
railway login
railway init --name scheme-saathi
railway add --database postgres
railway variables --set "FLASK_ENV=production"
railway variables --set "SECRET_KEY=<generated-value>"
railway variables --set "SEED_ADMIN_EMAIL=<admin-email>"
railway variables --set "SEED_ADMIN_PASSWORD=<strong-password>"
railway variables --set "SEED_DEMO_PASSWORD=<strong-demo-password>"
# Link DATABASE_URL to the Postgres service (name may be "Postgres"):
railway variables --set 'DATABASE_URL=${{Postgres.DATABASE_URL}}'
railway up
railway domain
```

If the CLI asks to link a service, choose the web service created by `railway up`
and the Postgres plugin. `railway variables` shows the effective values; make
sure `DATABASE_URL` resolves to a `postgresql://` URL, not a literal `${...}`.

## Variables reference

| Variable | Required | Notes |
| --- | --- | --- |
| `DATABASE_URL` | yes | Reference to the Postgres service |
| `FLASK_ENV` | yes | `production` (enables secure cookies and the secret guard) |
| `SECRET_KEY` | yes | Long random value; the app refuses the default in production |
| `SEED_*` | recommended | Initial admin/demo credentials |
| `RATE_LIMIT_ENABLED` | optional | `true` by default |
| `LLM_PROVIDER` | optional | `none` = offline reasoner; or `openai`/`openrouter`/`gemini`/`ollama` |
| `LLM_API_KEY` | if LLM | Provider key |
| `MAX_UPLOAD_MB` | optional | Default 8 |
| `TESSERACT_CMD` | optional | Only if the image has Tesseract installed |

Do not set `PORT`; Railway provides it and gunicorn binds it.

## Persistent uploads

Railway's filesystem is ephemeral: uploaded documents disappear on redeploy.
That is acceptable for a demo. To keep them:

1. Create a Railway volume mounted at `/data`.
2. Set `UPLOAD_FOLDER=/data/uploads`.
3. Keep one web replica while using the volume.

## Verify the deployment

```bash
curl -fsS https://<your-domain>/api/v1/health
curl -fsS https://<your-domain>/api/v1/schemes?per_page=1
```

Then in the browser:

1. Register a citizen or sign in with the demo account.
2. Complete the profile, run the eligibility check.
3. Ask the assistant a question and expand **Agent activity**.
4. Sign in as admin, mark a sample scheme verified, then revert it.
5. Open **Admin → Audit** to see the action recorded.

## Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| Build fails at `pip install` | Unsupported Python or missing wheel | Keep `.python-version` at `3.12`; redeploy |
| `SECRET_KEY must be set...` | Production with default key | Add `SECRET_KEY` variable |
| `ModuleNotFoundError: psycopg` | `DATABASE_URL` used the wrong scheme | Ensure the URL starts `postgresql://`; the app rewrites it to `psycopg` |
| 502 / health check fails | Seeding error or DB unreachable | Check deploy logs; verify the `DATABASE_URL` reference |
| Login loops after deploy | Cookie is secure but you use HTTP | Use the Railway HTTPS domain |
| Data disappears after deploy | SQLite fallback or ephemeral uploads | Confirm `DATABASE_URL` is set; mount a volume for uploads |
| Rate limited during judging | Two gunicorn workers each keep counters | Raise limits or set `RATE_LIMIT_ENABLED=false` for the demo |

## Security notes for a public demo

- Change the seeded demo/admin passwords.
- Keep `FLASK_ENV=production` so cookies are `Secure`.
- Never commit `.env`; Railway variables are the only place for secrets.
- The app still never submits government applications and never claims official
  verification.
