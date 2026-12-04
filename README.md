# IBA — Django project

Structure:

```
IBA_project/
├── manage.py
├── requirements.txt
├── config/                      # settings, urls
├── website/                     # your landing page
│   ├── templates/website/home.html
│   └── static/website/{css,js,img,video}/
└── console/                     # login page (needed by {% url 'console:login' %})
```

## 1. Open PowerShell in the project folder

```powershell
cd path\to\IBA_project
```

## 2. Create the virtual environment

```powershell
py -m venv venv
```

## 3. Activate it

```powershell
venv\Scripts\Activate.ps1
```

If PowerShell blocks the script, run this once, then repeat step 3:

```powershell
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
```

## 4. Install Django

```powershell
pip install -r requirements.txt
```

## 5. Turn on development mode

The site starts in **production mode by default**. On your PC, copy `.env.example` to `.env`
and uncomment the line `DJANGO_ENV=dev` (the `.env` file is never committed).

## 6. Create the database and load the content

The local database (`db.sqlite3`) is not in git: it may contain customer data.

```powershell
python manage.py migrate
python manage.py loaddata site_content          # services shown on the site
pip install airportsdata babel
python manage.py seed_airports                  # every IATA airport, for the flight search
python manage.py seed_countries                 # every country (names, currency), unpublished
```

## 7. Create your admin account

Accounts log in with their **e-mail address** (there is no username).

```powershell
python manage.py createsuperuser
```

Staff roles are the groups *Agent*, *Comptabilité* and *Administrateur* (created automatically): add a
staff member to one of them in the admin to give access to the console. A superuser has every role.
Only *Comptabilité* and *Administrateur* can confirm or refuse payments.

Payment methods (Orange Money, MoMo, transfer, cheque, cash) are created **inactive**: fill in IBA's
numbers / bank details in the admin (*Paiements → Moyens de paiement*) and tick "Proposé aux clients".
Uploaded proofs and tickets go to `private_media/` locally (git-ignored).

## 8. Start the server

```powershell
python manage.py runserver
```

## 9. Open in your browser

- Site: http://127.0.0.1:8000/
- Customer area ("Mon espace"): http://127.0.0.1:8000/compte/ (sign up, log in, my bookings, profile)
- Staff console: http://127.0.0.1:8000/console/login/ (payments to check, counter payments, e-tickets, invoices)
- Company invoices (managers): http://127.0.0.1:8000/compte/factures/

Daily billing job (issue invoices of finished periods, e-mail them, send reminders):
`python manage.py billing_daily` (safe to run several times).
- Django admin: http://127.0.0.1:8000/gestion-iba/ (set `IBA_ADMIN_URL` to change it)

In development, e-mails (sign-up confirmation, password reset, invitations, payment and ticket
notices) are **printed in the terminal** where `runserver` runs: copy the link from there.

If another local project once ran on port 8000 and installed an offline page in your browser,
use another port: `python manage.py runserver 8001`.

## Replace the placeholder assets

The images in `website/static/website/img/` are generated placeholders. Overwrite them with your
real files, **keeping the same file names** (the template references them by name).
Put your hero video at `website/static/website/video/hero-flight.mp4`
(without it the hero simply shows the gradient background).

## Mise en ligne (Vercel)

Voir [DEPLOIEMENT.md](DEPLOIEMENT.md) : base PostgreSQL, stockage des photos, variables d'environnement et transfert des données.
