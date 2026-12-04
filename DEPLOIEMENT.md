# Déployer le site IBA sur Vercel

Le site Django est détecté automatiquement par Vercel (grâce à `manage.py`).

**La production utilise obligatoirement PostgreSQL (Neon) + un stockage de fichiers (Cloudflare R2).**
L'ancien mode « SQLite embarquée » (fichier `db.sqlite3` commité) est supprimé : les comptes clients,
paiements, factures et documents de visa doivent être conservés de façon permanente, et `db.sqlite3`
contenait des données de clients. Ce fichier n'est plus versionné.

> **Avant de mettre en ligne cette version**, la base Neon, les buckets R2 et les variables ci-dessous doivent
> exister : sans `DATABASE_URL`, le build s'arrête avec un message clair (le site en ligne actuel
> n'est pas touché tant que le build échoue).

---

## Fichiers de déploiement (déjà prêts)

| Fichier | Rôle |
|---|---|
| `vercel.json` | Lance `build.py` pendant le build, durée max d'une requête : 30 s |
| `build.py` | Applique les migrations à la base PostgreSQL de production |
| `.python-version` | Version de Python utilisée par Vercel |
| `requirements.txt` | Dépendances, dont `whitenoise`, `psycopg`, `django-storages`, `django-axes` |
| `.vercelignore` | Exclut `venv/`, les secrets… d'un envoi depuis le PC |
| `.env.example` | Liste des variables d'environnement |
| `config/settings/` | `base.py` (commun), `prod.py` (par défaut, forcé sur Vercel), `dev.py` (seulement avec `DJANGO_ENV=dev` dans le `.env` local) |
| `website/fixtures/site_content.json` | Contenu du site (services) à charger dans une base neuve |

Vercel lance lui-même `collectstatic` et sert le CSS, le JS, les images et la vidéo depuis son CDN.

---

## 1. Variables d'environnement

Vercel → projet → **Settings → Environment Variables**. Cochez **Production** et **Preview** pour chacune.

| Variable | Valeur |
|---|---|
| `IBA_SECRET_KEY` | **Obligatoire.** Une longue clé aléatoire, générée avec : `python -c "import secrets; print(secrets.token_urlsafe(50))"` |
| `IBA_EMAIL` | Adresse qui **reçoit** les messages : `ibatouring@gmail.com` |
| `IBA_SMTP_USER` | Compte Gmail qui **envoie** les messages : `ibatouring@gmail.com` |
| `IBA_SMTP_PASSWORD` | [Mot de passe d'application Gmail](https://myaccount.google.com/apppasswords) (pas le mot de passe du compte) |
| `IBA_ALLOWED_HOSTS` | *(seulement avec un domaine personnalisé)* ex. `iba.cm,www.iba.cm` |
| `IBA_ADMIN_URL` | *(facultatif)* adresse de l'administration, par défaut `gestion-iba` |

> **Les e-mails sont indispensables** : sans `IBA_SMTP_USER` / `IBA_SMTP_PASSWORD`, les clients ne
> reçoivent ni le lien de confirmation de leur inscription, ni les invitations, ni les liens « mot de passe
> oublié » : ils ne peuvent donc pas se connecter.

Ne mettez **jamais** `DJANGO_ENV` sur Vercel (de toute façon, Vercel force la production).
Les variables de la base et du stockage sont décrites aux étapes 2 et 3.

## 2. Créer la base (Neon)

Vercel → projet → **Storage → Create Database → Neon** (Marketplace), reliée au projet pour **Production**
et **Preview**. Région : **Frankfurt (`eu-central-1`)**, la plus proche du Cameroun.
Vercel ajoute automatiquement `DATABASE_URL`, `POSTGRES_URL`, etc. Rien d'autre à faire : le site lit ces variables.

> Neon met la base en veille après quelques minutes sans visite et la **réveille tout seul** (moins d'une
> seconde) à la visite suivante : aucune réactivation manuelle.
>
> Alternative : Supabase (base + fichiers au même endroit). Attention, l'offre gratuite de Supabase **met le
> projet en pause après 7 jours sans activité** ; il faut alors le réactiver à la main.

## 3. Créer le stockage des fichiers (Cloudflare R2)

Le site a besoin de **deux** espaces de fichiers (« buckets ») :

| Bucket | Contenu | Accès |
|---|---|---|
| `media` | Photos envoyées depuis l'administration (services, équipe) | **Public** |
| `prive` | Preuves de paiement, passeports, documents de visa, billets | **Privé** : liens signés valables 2 minutes, donnés seulement après vérification des droits |

Dans [Cloudflare](https://dash.cloudflare.com) (compte gratuit) :

1. **R2 → Create bucket** : `media`, puis une deuxième fois : `prive`.
2. Bucket `media` → **Settings → Public access → r2.dev subdomain → Allow**. Notez l'adresse
   `https://pub-xxxx.r2.dev`.
   Bucket `prive` : **ne touchez pas** à l'accès public (il reste fermé).
3. **R2 → Manage R2 API tokens → Create API token** : permission **Object Read & Write**, limitée aux
   buckets `media` et `prive`. Notez l'**Access Key ID**, la **Secret Access Key** et l'**Account ID**
   (affiché sur la page R2).

Ajoutez dans Vercel (Production + Preview) :

| Variable | Valeur |
|---|---|
| `MEDIA_S3_BUCKET` | `media` |
| `MEDIA_PRIVATE_S3_BUCKET` | `prive` |
| `MEDIA_S3_ENDPOINT` | `https://<account-id>.r2.cloudflarestorage.com` |
| `MEDIA_S3_REGION` | `auto` |
| `MEDIA_S3_ACCESS_KEY` / `MEDIA_S3_SECRET_KEY` | les clés du jeton créé ci-dessus |
| `MEDIA_PUBLIC_URL` | `https://pub-xxxx.r2.dev` (l'adresse de l'étape 2) |

Le bucket privé réutilise les mêmes clés et le même endpoint. Sans lui, le site refuse d'enregistrer les
documents privés (rien n'est jamais écrit sur le disque du serveur).

> L'adresse `r2.dev` convient pour démarrer (Cloudflare la limite en cas de très fort trafic). Avec un nom
> de domaine, reliez plutôt un sous-domaine (ex. `media.iba.cm`) au bucket `media` et mettez-le dans
> `MEDIA_PUBLIC_URL`.

## 4. Remplir la base

Depuis le dossier du projet, venv activé :

```bash
# 1. pointer le terminal vers la base en ligne : chaîne de connexion DIRECTE (« unpooled ») de Neon,
#    dans Neon → Dashboard → Connect (décochez « Connection pooling »)
export DATABASE_URL="postgresql://neondb_owner:MOT_DE_PASSE@ep-xxxx.eu-central-1.aws.neon.tech/neondb?sslmode=require"
#    Windows PowerShell : $env:DATABASE_URL="postgresql://..."
#    (caractères spéciaux du mot de passe : @ → %40, : → %3A, / → %2F)

# 2. créer les tables, charger le contenu du site, les aéroports et les pays, créer l'administrateur
python manage.py migrate
python manage.py loaddata site_content
pip install airportsdata babel && python manage.py seed_airports
python manage.py seed_countries
python manage.py createsuperuser        # identifiant = votre adresse e-mail

# 3. revenir à la base locale (sinon runserver utiliserait la base en ligne)
unset DATABASE_URL
#    Windows PowerShell : Remove-Item Env:DATABASE_URL
```

Puis redéployez. Pendant le build de production, `build.py` applique les migrations ;
les déploiements de prévisualisation (autres branches) ne touchent jamais à la base PostgreSQL.
Pour tester une prévisualisation, remplissez la base une fois (étape 4) : la prévisualisation utilise la même base.

---

## Domaine personnalisé (facultatif)

1. Vercel → **Settings → Domains** : ajoutez `iba.cm` et `www.iba.cm` (exemple), puis suivez les instructions DNS.
2. Ajoutez ces domaines dans `IBA_ALLOWED_HOSTS`, séparés par des virgules.
3. Redéployez.

## Vérifications après la mise en ligne

- [ ] L'accueil s'affiche avec la vidéo, les icônes et les billets.
- [ ] Recherche d'aéroport : des villes sont proposées ; « Chercher » ouvre WhatsApp avec la demande.
- [ ] Formulaire de contact : le message arrive dans la boîte `IBA_EMAIL` (définie dans `config/settings/base.py`).
- [ ] Connexion à l'administration (`/gestion-iba/`), ajout d'une photo → elle s'affiche sur le site.

## En cas de problème

| Symptôme | Cause probable |
|---|---|
| Build en échec : « IBA_SECRET_KEY manquante » | Variable absente, ou pas cochée pour cet environnement (Production / Preview) |
| Build en échec : « DATABASE_URL / POSTGRES_URL manquante » | Base Neon non reliée au projet (étape 2) |
| Page « Bad Request (400) » | Domaine personnalisé absent de `IBA_ALLOWED_HOSTS` |
| Administration introuvable (404) | Elle est à `/gestion-iba/` (ou à l'adresse de `IBA_ADMIN_URL`), pas à `/admin/` |
| Le formulaire de contact n'envoie rien, ou les clients ne reçoivent pas l'e-mail de confirmation | `IBA_SMTP_USER` / `IBA_SMTP_PASSWORD` absents ou mot de passe d'application invalide |
| Erreur 403 « CSRF » à la connexion admin | Domaine absent de `IBA_ALLOWED_HOSTS` |
| Erreur en envoyant une photo | Variables `MEDIA_S3_*` manquantes, jeton R2 sans droit d'écriture, ou accès public `r2.dev` non activé |
| Erreur en envoyant une preuve de paiement / un passeport | `MEDIA_PRIVATE_S3_BUCKET` absente, ou jeton R2 non autorisé sur le bucket `prive` |

Les erreurs du site sont visibles dans Vercel → projet → **Logs**.

## Sécurité des connexions

- L'administration Django n'est **pas** à `/admin/` mais à `/gestion-iba/`. Pour une adresse plus discrète,
  définissez la variable `IBA_ADMIN_URL` (ex. `bureau-7f3k`).
- Après **5 échecs** de connexion pour un même identifiant depuis une même adresse IP, la connexion est
  bloquée **15 minutes**. Débloquer plus tôt : `python manage.py axes_reset_username <identifiant>`.
- Connexions, échecs et actions sur les réservations sont inscrits dans le **journal d'audit**
  (administration → *Sécurité et audit*), qui ne peut être ni modifié ni effacé.

## Comptes clients et entreprises

- Les particuliers créent leur compte sur `/compte/inscription/` et confirment leur adresse e-mail.
- Les **comptes entreprise** se créent dans l'administration : *Comptes → Entreprises clientes*, puis
  ajoutez les membres (rôle *Responsable* ou *Réservations*). Créez l'utilisateur **sans mot de passe**,
  puis action **« Envoyer une invitation »** : le client choisit lui-même son mot de passe.
- Le personnel IBA se connecte à `/console/` ; ajoutez chaque employé à un groupe *Agent*,
  *Comptabilité* ou *Administrateur*.

## Paiements des réservations

1. **Activer les moyens de paiement** : administration → *Paiements → Moyens de paiement*. Pour chacun
   (Orange Money, MTN MoMo, virement, chèque), renseignez les **coordonnées de paiement** (numéro marchand,
   RIB…), relisez les instructions FR/EN, puis cochez **« Proposé aux clients »**. Tant qu'aucun moyen n'est
   actif, la page de paiement invite le client à contacter IBA.
2. **Vérifier les paiements** : `/console/` → *Paiements à vérifier*. Ouvrez la preuve, vérifiez sur le
   relevé OM/MoMo ou bancaire que le **montant exact** est arrivé, puis *Confirmer* (le reçu `RC-2026-000001`
   est émis et envoyé au client) ou *Refuser* avec un motif (le client le voit et peut payer à nouveau).
   Seuls les rôles **Comptabilité** et **Administrateur** peuvent décider.
3. **Paiement à l'agence** (espèces, chèque remis) : `/console/` → *Réservations* → numéro de réservation
   → *Encaisser à l'agence*.
4. **Billet** : une fois la réservation payée, émettez le billet chez la compagnie puis déposez-le dans
   la réservation (console) : le client le reçoit par e-mail et peut le télécharger.

Pendant la vérification d'un paiement, la réservation n'expire pas : traitez les paiements au plus vite.
Les preuves et les billets vont dans le **bucket privé** (`MEDIA_PRIVATE_S3_BUCKET`), obligatoire.

## Entreprises à crédit et factures

1. Dans l'administration, fiche de l'entreprise : renseignez le **plafond de crédit** (0 = pas de crédit),
   la **facturation** (tous les 15 jours ou tous les mois) et le **délai de paiement**.
2. Ses membres voient alors « Facturer à <entreprise> » au moment de réserver, tant que le crédit disponible
   suffit. La réservation est confirmée tout de suite.
3. **Chaque matin** (Vercel Cron, 7 h heure de Douala), les factures des périodes terminées sont émises,
   envoyées par e-mail à l'adresse de facturation et aux responsables de l'entreprise, puis relancées
   3 jours avant l'échéance et chaque semaine en cas de retard.
4. L'entreprise paie depuis « Mes factures » (en une ou plusieurs fois) ; la comptabilité confirme dans la
   console, ou enregistre un chèque / un virement reçu sur la page de la facture.

Variables nécessaires (Vercel → Settings → Environment Variables) :

| Variable | Valeur |
|---|---|
| `CRON_SECRET` | Une longue clé aléatoire (`python -c "import secrets; print(secrets.token_urlsafe(32))"`). Vercel l'envoie automatiquement à la tâche quotidienne ; sans elle, la facturation automatique ne tourne pas. |
| `IBA_SITE_URL` | L'adresse publique du site, ex. `https://www.iba.cm`. **Obligatoire** : les e-mails de factures partent sans visiteur, les liens seraient incomplets sans elle. |

Pour lancer la facturation à la main : `python manage.py billing_daily` (sans risque de doublon).

## Pays, conditions d'entrée et carnet de voyage

1. Une seule fois, chargez la liste des pays (noms FR/EN, monnaie) : `python manage.py seed_countries`.
   Tous les pays arrivent **non publiés** : le site ne devine aucune règle de visa.
2. Pour chaque pays de destination vendu par IBA, dans l'administration (*Travel → Pays*) : vérifiez sur les
   **sources officielles** (ambassade, portail e-Visa), renseignez la validité du passeport, la fièvre jaune,
   les conseils, puis la **condition d'entrée** pour le passeport camerounais (sans visa / e-Visa / à
   l'arrivée / ambassade, durée maximale, site officiel, documents exigés). Cochez enfin « Vérifié et publié ».
3. Tant qu'un pays n'est pas publié, le carnet de voyage des clients affiche « contactez IBA » en rouge.
4. Le client complète son carnet depuis sa réservation ; la console montre l'état de chaque passager et
   les scans envoyés. Les scans sont **supprimés 30 jours après le voyage** (tâche quotidienne).

## Demandes de visa

1. Un visa est proposé en ligne quand le pays est **publié** et que sa condition d'entrée (passeport
   camerounais) est un **e-Visa** ou un **visa d'ambassade** avec des **frais de service IBA** renseignés,
   ainsi que la liste des **documents exigés** (administration → *Conditions d'entrée*).
2. Le client crée sa demande, envoie chaque document (un fichier à la fois, 4 Mo maximum), coche la mention
   « le paiement ne garantit pas l'obtention du visa… frais non remboursables », puis paie les frais.
3. La comptabilité confirme le paiement (*Paiements à vérifier*) ; la demande arrive dans *Visas* de la console.
4. Le personnel traite : documents demandés au client, déposée auprès du pays, visa accordé (déposer le visa :
   le client le télécharge) ou refusé (motif). Chaque étape envoie un e-mail au client.

## Aide WhatsApp

Une bulle « Besoin d'aide ? » propose de discuter avec un conseiller sur WhatsApp (numéro `IBA_WHATSAPP`
dans `config/settings/base.py`) quand le client semble bloqué : recherche sans vol, formulaire refusé deux fois,
ou 90 secondes sans action sur les pages de réservation, paiement, visa, carnet de voyage et inscription.
Le message WhatsApp ne contient que le nom de la page. Rien n'est enregistré sur le serveur. Sans numéro
WhatsApp, la bulle n'apparaît pas.

## Bon à savoir

- **Offre Vercel** : l'offre gratuite *Hobby* est réservée à un usage personnel et non commercial. Pour le site d'une agence, prévoyez l'offre **Pro** (qui permet aussi les tâches planifiées quotidiennes).
- **Offres gratuites Neon et R2** : Neon 0,5 Go de base (largement suffisant au démarrage), R2 10 Go de fichiers sans frais de téléchargement. Neon se réveille tout seul après une période sans visite.
