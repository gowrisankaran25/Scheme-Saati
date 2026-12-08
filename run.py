"""Development entry point.

    python run.py

For production use a WSGI server, e.g.
    gunicorn -w 4 -b 0.0.0.0:8000 "run:app"
"""
from __future__ import annotations

import os

from app import create_app

app = create_app(os.environ.get("FLASK_ENV", "development"))

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=app.config.get("DEBUG", False))
