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

## 5. Create the database tables

```powershell
python manage.py migrate
```

## 6. (Optional) Create an admin / console user

```powershell
python manage.py createsuperuser
```

## 7. Start the server

```powershell
python manage.py runserver
```

## 8. Open in your browser

- Site: http://127.0.0.1:8000/
- Login: http://127.0.0.1:8000/console/login/
- Django admin: http://127.0.0.1:8000/gestion-iba/ (set `IBA_ADMIN_URL` to change it)

## Replace the placeholder assets

The images in `website/static/website/img/` are generated placeholders. Overwrite them with your
real files, **keeping the same file names** (the template references them by name).
Put your hero video at `website/static/website/video/hero-flight.mp4`
(without it the hero simply shows the gradient background).

## Mise en ligne (Vercel)

Voir [DEPLOIEMENT.md](DEPLOIEMENT.md) : base PostgreSQL, stockage des photos, variables d'environnement et transfert des données.
