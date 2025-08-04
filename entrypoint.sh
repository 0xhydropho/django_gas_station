#!/usr/bin/env bash

python ./backend/manage.py makemigrations --noinput
python ./backend/manage.py migrate --noinput
cd ./backend
python -m gunicorn --bind 0.0.0.0:8000 --workers 3 geodjango.wsgi:application