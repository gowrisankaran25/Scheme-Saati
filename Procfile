web: flask --app run.py init-db && flask --app run.py seed && gunicorn run:app --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 120
