"""Applique les migrations SQL du dossier migrations/, dans l'ordre, une seule fois chacune.

    python -m outils.migrer
"""
from pathlib import Path

import psycopg

from hotel.config import Reglages

DOSSIER = Path(__file__).resolve().parent.parent / "migrations"


def migrer(url: str) -> list[str]:
    appliquees = []
    with psycopg.connect(url) as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS schema_migrations (
                            version text PRIMARY KEY,
                            appliquee_le timestamptz NOT NULL DEFAULT now())""")
        conn.commit()
        deja = {v for (v,) in conn.execute("SELECT version FROM schema_migrations")}
        for fichier in sorted(DOSSIER.glob("*.sql")):
            if fichier.name in deja:
                continue
            with conn.transaction():          # chaque migration est tout ou rien
                conn.execute(fichier.read_text(encoding="utf-8"))
                conn.execute("INSERT INTO schema_migrations (version) VALUES (%s)", [fichier.name])
            appliquees.append(fichier.name)
    return appliquees


if __name__ == "__main__":
    faites = migrer(Reglages.depuis_environnement().database_url)
    print("\n".join(f"  appliquée : {m}" for m in faites) or "  Base déjà à jour.")
