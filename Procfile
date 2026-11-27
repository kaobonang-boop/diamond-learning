web: gunicorn config.wsgi --bind 0.0.0.0:$PORT --workers ${WEB_CONCURRENCY:-3} --access-logfile -
release: python manage.py migrate --noinput && python manage.py createcachetable
