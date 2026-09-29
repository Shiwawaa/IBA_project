# Déployer le site IBA sur Vercel

Ce guide met le site en ligne sur Vercel avec :

- **Vercel** : le site Django (détecté automatiquement grâce à `manage.py`) ;
- **Supabase** : la base de données PostgreSQL **et** le stockage des photos envoyées depuis l'administration (un seul compte pour les deux).

> **Pourquoi pas SQLite ?** Sur Vercel, le disque est en lecture seule et effacé à chaque exécution :
> la base `db.sqlite3` et les photos envoyées seraient perdues. Il faut donc une base et un stockage externes.

Suivez les étapes **dans l'ordre** : le site refuse de démarrer tant que la clé secrète et la base ne sont pas configurées (c'est voulu, pour éviter un site en ligne mal réglé).

---

## Fichiers de déploiement (déjà prêts)

| Fichier | Rôle |
|---|---|
| `vercel.json` | Lance `build.py` pendant le build, durée max d'une requête : 30 s |
| `build.py` | Applique les migrations sur la base **uniquement** pour la production |
| `.python-version` | Python 3.13 (même version qu'en local) |
| `requirements.txt` | Dépendances, dont `whitenoise`, `psycopg` (PostgreSQL) et `django-storages` (photos) |
| `.vercelignore` | Exclut `venv/`, `db.sqlite3`, les secrets… d'un envoi depuis le PC |
| `.env.example` | Liste de toutes les variables d'environnement à définir |
| `config/settings.py` | Passe automatiquement en mode production sur Vercel |

Vercel lance lui-même `collectstatic` et sert le CSS, le JS, les images et la vidéo depuis son CDN.

---

## 1. Envoyer le code sur GitHub

Tous les changements (images optimisées, nouvelle vidéo mobile, fichiers ci-dessus) doivent être commités :

```bash
git add -A
git commit -m "Préparation du déploiement Vercel"
git push
```

Vérifiez avec `git status` que `db.sqlite3` et aucun fichier `.env` n'apparaissent (ils sont ignorés).

## 2. Créer le projet sur Vercel (sans déployer tout de suite)

1. Sur [vercel.com](https://vercel.com) : **Add New… → Project**, puis importez le dépôt GitHub.
2. Le framework doit être détecté comme **Django**. Ne changez pas les réglages de build.
3. Si Vercel lance un premier déploiement, il échouera avec « IBA_SECRET_KEY manquante » : c'est normal, on configure la suite puis on relance.

## 3. Créer la base de données

Dans le projet Vercel : onglet **Storage → Create Database → Supabase** (via le Marketplace), puis reliez-la au projet pour **Production** et **Preview**.

Vercel ajoute alors automatiquement les variables `POSTGRES_URL`, `POSTGRES_URL_NON_POOLING`, etc. Le site les lit tout seul (rien à copier).

> Alternative : créer le projet directement sur [supabase.com](https://supabase.com), puis ajouter à la main
> la variable `DATABASE_URL` = chaîne de connexion **Transaction pooler** (port 6543),
> dans *Project Settings → Database → Connection string*.

## 4. Créer le stockage des photos

Dans le tableau de bord **Supabase** du même projet :

1. **Storage → New bucket** : nom `media`, cochez **Public bucket**.
2. **Storage → Settings → S3 Connection** : notez l'**Endpoint** et la **Region**.
3. Au même endroit, **New access key** : notez l'**Access key ID** et la **Secret access key** (affichée une seule fois).
4. L'identifiant du projet (`<id-projet>`) est la partie `xxxx` de l'adresse `https://xxxx.supabase.co`.

## 5. Ajouter les variables d'environnement

Vercel → projet → **Settings → Environment Variables**. Cochez **Production** et **Preview** pour chacune.

| Variable | Valeur |
|---|---|
| `IBA_SECRET_KEY` | Une longue clé aléatoire. Générez-la avec : `python -c "import secrets; print(secrets.token_urlsafe(50))"` |
| `MEDIA_S3_BUCKET` | `media` |
| `MEDIA_S3_ENDPOINT` | L'endpoint de l'étape 4, ex. `https://<id-projet>.storage.supabase.co/storage/v1/s3` |
| `MEDIA_S3_REGION` | La région de l'étape 4, ex. `eu-west-3` |
| `MEDIA_S3_ACCESS_KEY` | Access key ID de l'étape 4 |
| `MEDIA_S3_SECRET_KEY` | Secret access key de l'étape 4 |
| `MEDIA_PUBLIC_URL` | `https://<id-projet>.supabase.co/storage/v1/object/public/media` |
| `IBA_SMTP_USER` | Adresse Gmail qui **envoie** les messages du formulaire de contact |
| `IBA_SMTP_PASSWORD` | [Mot de passe d'application Gmail](https://myaccount.google.com/apppasswords) (pas le mot de passe du compte) |
| `IBA_ALLOWED_HOSTS` | *(seulement avec un domaine personnalisé, étape 8)* ex. `iba.cm,www.iba.cm` |

Les adresses `*.vercel.app` du projet sont autorisées automatiquement.

## 6. Déployer

Vercel → **Deployments** → sur le dernier déploiement : **⋯ → Redeploy**.
(Ensuite, chaque `git push` sur la branche principale redéploie le site.)

Pendant le build de production, `build.py` crée les tables de la base (`migrate`).
Les déploiements de prévisualisation (autres branches) ne touchent jamais à la base.

## 7. Transférer les données actuelles et créer le compte administrateur

La base en ligne est vide. Pour y copier les données de votre PC (services, aéroports, messages reçus)
et créer votre compte d'administration, lancez ces commandes **depuis le dossier du projet, venv activé**.

**a. Exporter les données locales** (vers `data.json`, ignoré par git) :

```bash
python manage.py dumpdata --natural-foreign --natural-primary -e contenttypes -e auth.permission -e sessions -e admin.logentry --indent 2 -o data.json
```

**b. Pointer temporairement le terminal vers la base en ligne.** Prenez dans Supabase
(*Project Settings → Database → Connection string*) la chaîne **Session pooler** (port 5432), avec votre mot de passe :

```bash
# macOS / Linux
export DATABASE_URL="postgresql://postgres.xxxx:MOT_DE_PASSE@aws-0-....pooler.supabase.com:5432/postgres"
```

```powershell
# Windows PowerShell
$env:DATABASE_URL="postgresql://postgres.xxxx:MOT_DE_PASSE@aws-0-....pooler.supabase.com:5432/postgres"
```

> Si le mot de passe contient `@`, `:` ou `/`, remplacez-les par `%40`, `%3A`, `%2F`.

**c. Importer et créer l'administrateur :**

```bash
python manage.py migrate
python manage.py loaddata data.json
python manage.py createsuperuser
```

**d. Revenir à la base locale** (important : tant que la variable existe, `runserver` utiliserait la base en ligne) :

```bash
unset DATABASE_URL            # macOS / Linux
```

```powershell
Remove-Item Env:DATABASE_URL  # Windows PowerShell
```

Vous pouvez alors vous connecter sur `https://<votre-projet>.vercel.app/admin/`.

## 8. (Facultatif) Domaine personnalisé

1. Vercel → **Settings → Domains** : ajoutez `iba.cm` et `www.iba.cm` (exemple), puis suivez les instructions DNS.
2. Ajoutez ces domaines dans la variable `IBA_ALLOWED_HOSTS` (étape 5), séparés par des virgules.
3. Redéployez.

---

## Vérifications après la mise en ligne

- [ ] L'accueil s'affiche avec la vidéo, les icônes et les billets.
- [ ] La recherche d'aéroport propose des résultats (sinon, l'étape 7 n'a pas été faite).
- [ ] `/admin/` : connexion possible, puis ajout d'une photo à un service ou à un membre de l'équipe → la photo s'affiche sur le site.
- [ ] Formulaire de contact : le message arrive dans la boîte `IBA_EMAIL` (définie dans `config/settings.py`).

## En cas de problème

| Symptôme | Cause probable |
|---|---|
| Build en échec : « IBA_SECRET_KEY manquante » | Variable absente, ou pas cochée pour cet environnement (Production / Preview) |
| Build en échec : « Aucune base de données » | Base non reliée au projet (étape 3) |
| Page « Bad Request (400) » | Domaine personnalisé absent de `IBA_ALLOWED_HOSTS` |
| Erreur 403 « CSRF » en se connectant à l'admin | Même cause : domaine absent de `IBA_ALLOWED_HOSTS` |
| Erreur en envoyant une photo depuis l'admin | Variables `MEDIA_S3_*` manquantes ou bucket non public |
| Photo envoyée mais image cassée | `MEDIA_PUBLIC_URL` incorrecte (vérifier l'id du projet et le nom du bucket) |
| Le formulaire de contact n'envoie rien | `IBA_SMTP_USER` / `IBA_SMTP_PASSWORD` absents ou mot de passe d'application invalide |

Les erreurs du site sont visibles dans Vercel → projet → **Logs**.

## Bon à savoir

- **Offre Vercel** : l'offre gratuite *Hobby* est réservée à un usage personnel et non commercial. Pour le site d'une agence, prévoyez l'offre **Pro**.
- **Offre Supabase gratuite** : un projet sans aucune activité pendant 7 jours est mis en pause (il se réactive depuis le tableau de bord Supabase).
- **Données de test** : tant que la base locale n'a pas de vols (`Flight`), la recherche n'en trouvera pas non plus en ligne. Les vols se saisissent depuis `/admin/`.
