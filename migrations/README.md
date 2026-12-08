# Database migrations

This prototype creates its schema with `db.create_all()` through:

```bash
flask init-db
```

That is appropriate for a hackathon and for a fresh SQLite/PostgreSQL database.

## When you need migrations

Once real citizens use the deployment, stop using `create_all` for changes. Add
Flask-Migrate (Alembic):

```bash
pip install Flask-Migrate
```

```python
# app/extensions.py
from flask_migrate import Migrate

migrate = Migrate()

# app/__init__.py
from app.extensions import migrate
migrate.init_app(app, db)
```

Then:

```bash
flask db init          # once, creates migrations/
flask db migrate -m "describe the change"
flask db upgrade
```

## Rules of thumb

- Review every generated migration; Alembic cannot infer data backfills.
- Never edit a migration that has run in production.
- Back up the database and uploads before an upgrade.
- Keep the seed command idempotent (`flask seed --no-reset`) so existing records
  are updated in place, not duplicated.
- SQLite cannot drop/alter many constraints. For schema changes, migrate to
  PostgreSQL or rebuild the table in a controlled maintenance window.

## Baseline for an existing database

If a database was created with `create_all` and you want to adopt migrations:

```bash
flask db init
flask db migrate -m "baseline"
# Mark the baseline as already applied:
flask db stamp head
```

After that, use `flask db migrate` + `flask db upgrade` for every change.
