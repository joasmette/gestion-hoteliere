"""Racine de composition : le seul module qui choisit les implémentations concrètes.

    uvicorn hotel.composition:app      # API REST
    python -m hotel.composition mcp    # serveur MCP de la direction (stdio)
"""
import sys

from .adaptateurs.ollama import EmbeddingOllama, LLMOllama
from .adaptateurs.postgres.unite import UnitePostgres
from .api.app import creer_app
from .application.caisse import ServiceCaisse
from .application.direction import ServiceDirection
from .application.procedures import ServiceProcedures
from .application.reservations import ServiceReservations
from .config import Reglages


def _fabriques(r: Reglages):
    def ouvrir(utilisateur: str) -> UnitePostgres:
        return UnitePostgres(r.database_url, utilisateur)

    def ouvrir_lecture(utilisateur: str) -> UnitePostgres:
        return UnitePostgres(r.database_url, utilisateur, lecture_seule=True)

    return ouvrir, ouvrir_lecture


def service_procedures(reglages: Reglages | None = None, avec_ia: bool = True,
                       lecture_seule: bool = False) -> ServiceProcedures:
    r = reglages or Reglages.depuis_environnement()
    ouvrir, ouvrir_lecture = _fabriques(r)
    emb = EmbeddingOllama(r.ollama_url, r.modele_embedding) if avec_ia and r.modele_embedding else None
    llm = LLMOllama(r.ollama_url, r.modele_llm) if avec_ia and r.modele_llm else None
    return ServiceProcedures(ouvrir_lecture if lecture_seule else ouvrir, emb, llm)


def application_postgres(reglages: Reglages | None = None):
    r = reglages or Reglages.depuis_environnement()
    ouvrir, _ = _fabriques(r)
    return creer_app(ServiceReservations(ouvrir), ServiceCaisse(ouvrir),
                     service_procedures(r, avec_ia=r.ia_active, lecture_seule=True))


def serveur_mcp(reglages: Reglages | None = None):
    from .mcp.serveur import creer_serveur           # dépendance chargée seulement ici
    r = reglages or Reglages.depuis_environnement()
    _, ouvrir_lecture = _fabriques(r)
    # Côté MCP, c'est le client (son propre modèle) qui rédige : on ne fournit que la recherche.
    procedures = ServiceProcedures(
        ouvrir_lecture, EmbeddingOllama(r.ollama_url, r.modele_embedding) if r.ia_active else None)
    return creer_serveur(ServiceDirection(ouvrir_lecture), procedures)


app = application_postgres()

if __name__ == "__main__" and sys.argv[1:] == ["mcp"]:
    serveur_mcp().run("stdio")
