# Pistagram — Django backend conversion

This package converts the previous custom Python HTTP server to Django and keeps the existing Pistagram HTML/CSS/JavaScript interface and its `/api/...` routes.

## Run on Windows
Open PowerShell in the folder containing `manage.py` and run:

```powershell
& "$env:USERPROFILE\.local\bin\python3.15.exe" -m pip install -r requirements.txt
& "$env:USERPROFILE\.local\bin\python3.15.exe" manage.py makemigrations core
& "$env:USERPROFILE\.local\bin\python3.15.exe" manage.py migrate
& "$env:USERPROFILE\.local\bin\python3.15.exe" manage.py runserver 127.0.0.1:8000
```

Then open http://127.0.0.1:8000

## Included
Django backend, SQLite database, registration/login/logout, profiles, posts, photo/video uploads, likes, comments, follows, stories with music, direct messages, inbox, notifications, unread counts, presence and friends-reels data. The existing static frontend and PWA files are retained.

## Existing data
Django creates a new `db.sqlite3`. It does not import the previous `pistagram.db` automatically. Keep your old database and uploads as a backup; they are not deleted by this conversion.

## Safety and deployment
This is a local development prototype, not a production Instagram clone. Before public deployment, configure a strong secret key, HTTPS, secure cookies, CSRF protection, upload validation, rate limits, privacy controls, moderation, backups and production media storage. Do not use real sensitive data in this development build.
