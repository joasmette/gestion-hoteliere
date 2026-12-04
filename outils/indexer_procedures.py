"""Indexe les procédures Markdown du dossier procedures/ dans PostgreSQL.

    python -m outils.indexer_procedures              # texte intégral + embeddings (Ollama)
    python -m outils.indexer_procedures --sans-ia    # texte intégral seulement
"""
import argparse
import sys
from pathlib import Path

from hotel import composition
from hotel.domaine.erreurs import ErreurMetier

DOSSIER = Path(__file__).resolve().parent.parent / "procedures"

parser = argparse.ArgumentParser()
parser.add_argument("--sans-ia", action="store_true", help="ne pas calculer d'embeddings")
args = parser.parse_args()

service = composition.service_procedures(avec_ia=not args.sans_ia)
try:
    for fichier in sorted(DOSSIER.glob("*.md")):
        texte = fichier.read_text(encoding="utf-8")
        titre = texte.splitlines()[0].lstrip("# ").strip()
        n = service.indexer("indexation", titre, texte)
        print(f"  {titre} : {n} extraits")
except ErreurMetier as e:
    sys.exit(f"Erreur : {e}  (astuce : --sans-ia pour indexer sans Ollama)")
