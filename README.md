# ChamaPoa (Django)

Django runs by itself. You do NOT need XAMPP, Apache or MySQL (it uses a built-in SQLite database file).
MySQL is optional, see the bottom.

## Run it (Windows, in the VS Code terminal, inside this folder)
```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python manage.py makemigrations chama
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```
Open http://127.0.0.1:8000/   (Mac/Linux: `source venv/bin/activate`)
Next times you only need: `venv\Scripts\activate` then `python manage.py runserver`.

## Logins created by `seed_demo`
| Role | Login | Password |
|---|---|---|
| Treasurer | treasurer@chama.com | ChangeMe123! |
| Committee / Auditor | committee@chama.com | ChangeMe123! |
| Members | john@chama.com, aisha@chama.com, brian@chama.com, grace@chama.com | Member123! |

Anyone who signs up becomes a member. Treasurer/committee accounts are made by `seed_staff` or in the admin site.
Use `python manage.py seed_staff` instead of `seed_demo` if you want staff accounts only (no sample data).

## Promoting someone to treasurer / committee
```
python manage.py createsuperuser
```
Then open http://127.0.0.1:8000/admin/ , Users, pick the person, set **Role**, Save.
The role is read from the database on every request.

## What is enforced
- Passwords are hashed by Django (PBKDF2-SHA256 with salt). Plain passwords are never stored. Minimum 8 characters.
- Every page and action checks the user's role on the server. The auditor/committee cannot record money.
- Idle timeout: after 10 minutes with no mouse/keyboard activity the user is signed out and the browser
  goes to the login page. A warning shows for the last minute. Change it: `set IDLE_TIMEOUT_SECONDS=60`
  (before `runserver`) to demo it quickly.
- Flagging engine (chama/flags.py), thresholds editable in admin under "Rule settings":
  loan above limit (limit = 3 x contributions), no contribution in 35 days before a loan request,
  loan unpaid 7 days after its due date. Flags are never duplicated.
- Tables are named as in your Chapter 4: tbl_users, tbl_contributions, tbl_loans, tbl_flagged_cases,
  plus tbl_repayments, tbl_rules, tbl_audit_log.

## Charts
The committee charts load Chart.js from the internet. Without internet the charts show a message instead.

## Using MySQL instead of SQLite (optional)
1. Install MySQL Server (or use the MySQL module of XAMPP only, Apache is not needed).
2. `CREATE DATABASE chama_db CHARACTER SET utf8mb4;`
3. `pip install mysqlclient`
4. Before running, set: `set DB_ENGINE=mysql`, `set DB_NAME=chama_db`, `set DB_USER=root`, `set DB_PASSWORD=yourpassword`
5. `python manage.py migrate` and `python manage.py seed_demo` again.

## Before a real deployment
Set DJANGO_SECRET_KEY, DJANGO_DEBUG=0 and DJANGO_ALLOWED_HOSTS, and serve over HTTPS.
