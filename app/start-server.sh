#!/usr/bin/env bash

./manage.py migrate || exit 1
./manage.py botgard_update_config || exit 1

# ./manage.py cms delete-orphaned-plugins --noinput || exit 1
# ./manage.py compilemessages || exit 1
./manage.py collectstatic --no-input || exit 1

if [[ -z "$NUM_GUNICORN_WORKERS" ]]; then
  NUM_GUNICORN_WORKERS=1
fi

if [[ -z "$NUM_GUNICORN_THREADS" ]]; then
  NUM_GUNICORN_THREADS=8
fi

# check for existence of special env variable to run unittest
if [[ -z "${BOTGARD_RUN_TESTS}" ]]; then
  # or run server
  gunicorn -b 127.0.0.1:8000 --timeout 600 \
    --workers "$NUM_GUNICORN_WORKERS" \
    --threads "$NUM_GUNICORN_THREADS" \
    BotGard.wsgi || exit 1
else
  ./manage.py test || exit 1
fi
