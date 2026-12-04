# Déployer le site IBA sur Vercel

Le site Django est détecté automatiquement par Vercel (grâce à `manage.py`). Deux façons de gérer la base de données :

| | **A. SQLite embarquée** (par défaut) | **B. PostgreSQL** (Supabase) |
|---|---|---|
| Base utilisée en ligne | votre `db.sqlite3`, livré avec le code | une base PostgreSQL externe |
| Modifier le contenu (services, équipe…) | **sur votre PC**, puis commit + push | directement dans l'administration (`/gestion-iba/`) en ligne |
| Administration (`/gestion-iba/`) et `/console/` en ligne | désactivés | disponibles |
| Photos envoyées depuis l'admin | dossier `media/`, commité | stockage Supabase |



| Mise en place | quelques minutes | un compte Supabase + ~10 variables |

> **Pourquoi l'admin est désactivé en mode A ?** Sur Vercel, le disque est en lecture seule et chaque instance
> du site repart d'une copie neuve de `db.sqlite3`. Tout ce qui serait modifié en ligne disparaîtrait au bout
> de quelques minutes, sans prévenir. Le site lit donc la base, mais on ne la modifie qu'en local.
> Le formulaire de contact fonctionne toujours : les messages partent **par e-mail** (et les demandes de vols par WhatsApp).

---

## Fichiers de déploiement (déjà prêts)

| Fichier | Rôle |
|---|---|
| `vercel.json` | Lance `build.py` pendant le build, durée max d'une requête : 30 s |
| `build.py` | Applique les migrations (au fichier `db.sqlite3` livré, ou à la base PostgreSQL de production) |
| `.python-version` | Python 3.13 (même version qu'en local) |
| `requirements.txt` | Dépendances, dont `whitenoise`, `psycopg` et `django-storages` (mode B) |
| `.vercelignore` | Exclut `venv/`, les secrets… d'un envoi depuis le PC |
| `.env.example` | Liste des variables d'environnement |
| `config/settings/` | `base.py` (commun), `prod.py` (par défaut, forcé sur Vercel, choisit le mode A ou B), `dev.py` (seulement avec `DJANGO_ENV=dev` dans le `.env` local) |

Vercel lance lui-même `collectstatic` et sert le CSS, le JS, les images et la vidéo depuis son CDN.

---

## A. Mise en ligne avec SQLite embarquée

### 1. Variables d'environnement

Vercel → projet → **Settings → Environment Variables**. Cochez **Production** et **Preview** pour chacune.

| Variable | Valeur |
|---|---|
| `IBA_SECRET_KEY` | **Obligatoire.** Une longue clé aléatoire, générée avec : `python -c "import secrets; print(secrets.token_urlsafe(50))"` |
| `IBA_EMAIL` | Adresse qui **reçoit** les messages : `ibatouring@gmail.com` |
| `IBA_SMTP_USER` | Compte Gmail qui **envoie** les messages : `ibatouring@gmail.com` |
| `IBA_SMTP_PASSWORD` | [Mot de passe d'application Gmail](https://myaccount.google.com/apppasswords) (pas le mot de passe du compte) |
| `IBA_ALLOWED_HOSTS` | *(seulement avec un domaine personnalisé)* ex. `iba.cm,www.iba.cm` |

Ne définissez **pas** `DATABASE_URL` (sa présence active le mode B).
Sans `IBA_SMTP_USER` / `IBA_SMTP_PASSWORD`, les messages du formulaire de contact sont perdus.

### 2. Commiter la base et les photos

```bash
git add -A
git add db.sqlite3
git add media   # seulement si le dossier existe (photos envoyées depuis l'admin local)
git commit -m "Déploiement Vercel avec la base SQLite"
git push
```

> ⚠️ `db.sqlite3` contient tout le contenu de la base, y compris les **messages reçus via le formulaire de contact**
> (noms, e-mails, téléphones). Gardez le dépôt GitHub **privé**.

### 3. Déployer

Chaque `git push` redéploie le site. Pour relancer le dernier déploiement (par exemple après avoir ajouté une variable) :
Vercel → **Deployments** → **⋯ → Redeploy**.

### 4. Modifier le contenu ensuite

1. Sur votre PC : `python manage.py runserver`, puis `http://127.0.0.1:8000/gestion-iba/` (services, équipe, aéroports…).
2. Commitez et poussez la base :

   ```bash
   git add db.sqlite3 media
   git commit -m "Mise à jour du contenu"
   git push
   ```

3. Vercel redéploie : le site en ligne affiche le nouveau contenu.

---

## B. (Plus tard) Passer à PostgreSQL pour administrer en ligne

À faire si l'agence doit modifier le site depuis l'administration en ligne, sans passer par un PC.
Il suffit d'ajouter une base : le site bascule tout seul dès que `DATABASE_URL` (ou `POSTGRES_URL`) existe.

### B1. Créer la base

Vercel → projet → **Storage → Create Database → Supabase** (Marketplace), reliée au projet pour **Production** et **Preview**.
Vercel ajoute automatiquement `POSTGRES_URL`, `POSTGRES_URL_NON_POOLING`, etc.

> Alternative : projet créé sur [supabase.com](https://supabase.com), puis variable `DATABASE_URL` =
> chaîne de connexion **Transaction pooler** (port 6543), dans *Project Settings → Database → Connection string*.

### B2. Créer le stockage des photos

Dans Supabase :

1. **Storage → New bucket** : nom `media`, cochez **Public bucket**.
2. **Storage → Settings → S3 Connection** : notez l'**Endpoint** et la **Region**, puis **New access key** (Access key ID + Secret access key).
3. L'identifiant du projet (`<id-projet>`) est la partie `xxxx` de `https://xxxx.supabase.co`.

Ajoutez dans Vercel (Production + Preview) :

| Variable | Valeur |
|---|---|
| `MEDIA_S3_BUCKET` | `media` |
| `MEDIA_S3_ENDPOINT` | ex. `https://<id-projet>.storage.supabase.co/storage/v1/s3` |
| `MEDIA_S3_REGION` | ex. `eu-west-3` |
| `MEDIA_S3_ACCESS_KEY` / `MEDIA_S3_SECRET_KEY` | les clés créées ci-dessus |
| `MEDIA_PUBLIC_URL` | `https://<id-projet>.supabase.co/storage/v1/object/public/media` |

### B3. Copier les données de `db.sqlite3` vers PostgreSQL

Depuis le dossier du projet, venv activé :

```bash
# 1. exporter la base locale (data.json est ignoré par git)
python manage.py dumpdata --natural-foreign --natural-primary -e contenttypes -e auth.permission -e sessions -e admin.logentry --indent 2 -o data.json

# 2. pointer le terminal vers la base en ligne : chaîne « Session pooler » (port 5432) de Supabase
export DATABASE_URL="postgresql://postgres.xxxx:MOT_DE_PASSE@aws-0-....pooler.supabase.com:5432/postgres"
#    Windows PowerShell : $env:DATABASE_URL="postgresql://..."
#    (caractères spéciaux du mot de passe : @ → %40, : → %3A, / → %2F)

# 3. importer, créer l'administrateur
python manage.py migrate
python manage.py loaddata data.json
python manage.py createsuperuser

# 4. revenir à la base locale (sinon runserver utiliserait la base en ligne)
unset DATABASE_URL
#    Windows PowerShell : Remove-Item Env:DATABASE_URL
```

Puis redéployez. Pendant le build de production, `build.py` applique les migrations ;
les déploiements de prévisualisation (autres branches) ne touchent jamais à la base PostgreSQL.

---

## Domaine personnalisé (facultatif)

1. Vercel → **Settings → Domains** : ajoutez `iba.cm` et `www.iba.cm` (exemple), puis suivez les instructions DNS.
2. Ajoutez ces domaines dans `IBA_ALLOWED_HOSTS`, séparés par des virgules.
3. Redéployez.

## Vérifications après la mise en ligne

- [ ] L'accueil s'affiche avec la vidéo, les icônes et les billets.
- [ ] Recherche d'aéroport : des villes sont proposées ; « Chercher » ouvre WhatsApp avec la demande.
- [ ] Formulaire de contact : le message arrive dans la boîte `IBA_EMAIL` (définie dans `config/settings/base.py`).
- [ ] Mode B uniquement : connexion à l'administration, ajout d'une photo → elle s'affiche sur le site.

## En cas de problème

| Symptôme | Cause probable |
|---|---|
| Build en échec : « IBA_SECRET_KEY manquante » | Variable absente, ou pas cochée pour cet environnement (Production / Preview) |
| Build en échec : « db.sqlite3 introuvable » | La base n'est pas commitée : `git add db.sqlite3` puis push |
| Page « Bad Request (400) » | Domaine personnalisé absent de `IBA_ALLOWED_HOSTS` |
| Administration introuvable (404) en ligne | Normal en mode A : l'administration se fait en local |
| Contenu en ligne pas à jour | `db.sqlite3` modifié mais pas commité / poussé |
| Le formulaire de contact n'envoie rien | `IBA_SMTP_USER` / `IBA_SMTP_PASSWORD` absents ou mot de passe d'application invalide |
| Mode B : erreur 403 « CSRF » à la connexion admin | Domaine absent de `IBA_ALLOWED_HOSTS` |
| Mode B : erreur en envoyant une photo | Variables `MEDIA_S3_*` manquantes ou bucket non public |

Les erreurs du site sont visibles dans Vercel → projet → **Logs**.

## Sécurité des connexions

- L'administration Django n'est **pas** à `/admin/` mais à `/gestion-iba/`. Pour une adresse plus discrète,
  définissez la variable `IBA_ADMIN_URL` (ex. `bureau-7f3k`).
- Après **5 échecs** de connexion pour un même identifiant depuis une même adresse IP, la connexion est
  bloquée **15 minutes**. Débloquer plus tôt : `python manage.py axes_reset_username <identifiant>`.
- Connexions, échecs et actions sur les réservations sont inscrits dans le **journal d'audit**
  (administration → *Sécurité et audit*), qui ne peut être ni modifié ni effacé.

## Bon à savoir

- **Offre Vercel** : l'offre gratuite *Hobby* est réservée à un usage personnel et non commercial. Pour le site d'une agence, prévoyez l'offre **Pro**.
- **Offre Supabase gratuite** (mode B) : un projet sans activité pendant 7 jours est mis en pause (réactivation depuis le tableau de bord Supabase).
