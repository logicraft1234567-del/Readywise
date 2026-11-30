@echo off
cd /d "%~dp0"
if not exist .env type nul > .env   & rem add your keys to .env (see README, "Settings")
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
