#!/usr/bin/env bash
cd "$(dirname "$0")"
[ -f .env ] || touch .env   # add your keys to .env (see README, "Settings")
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
