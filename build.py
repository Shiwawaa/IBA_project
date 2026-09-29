"""Étape de build Vercel (déclarée dans vercel.json, lancée après l'installation des dépendances).

Base SQLite embarquée (pas de DATABASE_URL) : applique les migrations au fichier db.sqlite3
livré avec ce déploiement. Sans risque : chaque déploiement a sa propre copie.

Base PostgreSQL (DATABASE_URL / POSTGRES_URL) :
- déploiement de production : applique les migrations ;
- prévisualisations (branches, pull requests) : ne touche pas à la base, pour qu'une branche
  en cours de travail ne modifie jamais la base du site en ligne (forcer : IBA_MIGRATE_ON_BUILD=1).

collectstatic n'est pas lancé ici : Vercel le fait automatiquement (STATIC_ROOT est défini).
"""
import os

import django
from django.core.management import call_command


def main():
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    uses_postgres = bool(os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL"))

    if not uses_postgres:
        os.environ["IBA_SQLITE_IN_PLACE"] = "1"   # migrer db.sqlite3 lui-même, pas une copie dans /tmp
        django.setup()
        print("[build] Base SQLite embarquée : application des migrations sur db.sqlite3…")
        call_command("migrate", interactive=False)
        return

    vercel_env = os.environ.get("VERCEL_ENV", "")
    if vercel_env != "production" and os.environ.get("IBA_MIGRATE_ON_BUILD") != "1":
        print(f"[build] Migrations ignorées (VERCEL_ENV={vercel_env or 'non défini'}).")
        return

    # Les migrations passent par la connexion directe quand l'intégration la fournit
    # (le « pooler » utilisé par le site convient moins bien aux changements de structure).
    direct = os.environ.get("POSTGRES_URL_NON_POOLING")
    if direct and not os.environ.get("DATABASE_URL"):
        os.environ["DATABASE_URL"] = direct

    django.setup()
    print("[build] Application des migrations…")
    call_command("migrate", interactive=False)


if __name__ == "__main__":
    main()
