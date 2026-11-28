# Chamapoa – Django + MySQL

## Run it (Windows, XAMPP)
1. XAMPP Control Panel: Start **MySQL** (create an empty database named `chamapoa_db` in phpMyAdmin).
2. Open this folder in VS Code, then Terminal -> New Terminal, and run:
       python -m venv venv
       venv\Scripts\activate
       pip install -r requirements.txt
       python manage.py migrate
       python manage.py seed_demo
       python manage.py runserver
3. Open http://127.0.0.1:8000

After `migrate`, refresh phpMyAdmin: the tbl_ tables are in chamapoa_db.
If MySQL has a root password, put it in chamapoa/settings.py (DATABASES -> PASSWORD).

## Demo logins (password for all: Chama@2026)
Treasurer `treasurer@chamapoa.co.ke` | Auditor `auditor@chamapoa.co.ke` | Members `wanjiku@chamapoa.co.ke`, `otieno@chamapoa.co.ke`, `achieng@chamapoa.co.ke`
New people can sign up on the login page (they become members).

## Tests
    python manage.py test
