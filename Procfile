web: flask --app app db upgrade && gunicorn --workers 1 --threads 4 --bind 0.0.0.0:$PORT "app:create_app('production')"
