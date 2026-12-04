"""Réglages, lus dans les variables d'environnement (ou un fichier .env à la racine)."""
import os
from dataclasses import dataclass
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent


def _charger_fichier_env() -> None:
    fichier = RACINE / ".env"
    if fichier.exists():
        for ligne in fichier.read_text(encoding="utf-8").splitlines():
            if "=" in ligne and not ligne.lstrip().startswith("#"):
                cle, valeur = ligne.split("=", 1)
                os.environ.setdefault(cle.strip(), valeur.strip())


@dataclass(frozen=True)
class Reglages:
    database_url: str = "postgresql://postgres:postgres@localhost:5432/hotel"
    ollama_url: str = "http://localhost:11434"
    modele_embedding: str = "bge-m3"
    modele_llm: str = "qwen2.5:3b"
    ia_active: bool = True           # False : l'assistant fonctionne en recherche texte seule

    @classmethod
    def depuis_environnement(cls) -> "Reglages":
        _charger_fichier_env()
        env, d = os.environ.get, cls()
        return cls(
            database_url=env("DATABASE_URL", d.database_url),
            ollama_url=env("OLLAMA_URL", d.ollama_url),
            modele_embedding=env("HOTEL_MODELE_EMBEDDING", d.modele_embedding),
            modele_llm=env("HOTEL_MODELE_LLM", d.modele_llm),
            ia_active=env("HOTEL_IA", "oui").lower() not in ("non", "0", "false"),
        )
