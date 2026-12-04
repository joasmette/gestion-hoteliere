"""Charge un jeu de données fictif : 3 types de chambres, 12 chambres sur 2 blocs.

    python -m outils.donnees_demo
"""
import psycopg

from hotel.config import Reglages

TYPES = [("standard", "Chambre standard", 25000),
         ("confort", "Chambre confort", 35000),
         ("suite", "Suite", 60000)]

CHAMBRES = [(f"{bloc}{niveau}0{n}", t) for bloc in "AB" for niveau, t in
            ((1, "standard"), (2, "confort")) for n in (1, 2)] + \
           [("A301", "suite"), ("A302", "suite"), ("B301", "suite"), ("B302", "suite")]


def charger(url: str) -> None:
    with psycopg.connect(url) as conn:
        conn.execute("SELECT set_config('app.utilisateur', 'installation', true)")
        conn.cursor().executemany(
            "INSERT INTO types_chambre VALUES (%s, %s, %s) ON CONFLICT (code) DO NOTHING", TYPES)
        conn.cursor().executemany(
            "INSERT INTO chambres (numero, type) VALUES (%s, %s) ON CONFLICT (numero) DO NOTHING",
            CHAMBRES)


if __name__ == "__main__":
    charger(Reglages.depuis_environnement().database_url)
    print(f"  {len(TYPES)} types et {len(CHAMBRES)} chambres chargés (données fictives).")
