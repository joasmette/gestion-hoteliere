"""Serveur MCP de la direction : le propriétaire interroge son hôtel en langage naturel.

Un client MCP (Claude Desktop, ou tout autre client compatible) appelle ces outils.
Tous sont en LECTURE SEULE : les transactions sont ouvertes en READ ONLY par la composition,
donc PostgreSQL refuserait toute écriture, même en cas de bogue ou d'instruction malveillante.
"""
from dataclasses import asdict
from datetime import date
from typing import Callable

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from ..application.direction import ServiceDirection
from ..application.procedures import ServiceProcedures
from ..domaine.erreurs import ErreurMetier
from ..domaine.modeles import StatutChambre

LECTURE = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True,
                          openWorldHint=False)
UTILISATEUR = "direction-mcp"          # auteur inscrit dans les journaux PostgreSQL

INSTRUCTIONS = """Outils de consultation d'un hôtel (montants en francs CFA, F).
Pour une question sur une règle ou une procédure interne, utiliser consulter_procedures et citer
le document et la section. Pour les chiffres du jour, utiliser les autres outils. Aucun outil ne
modifie les données."""


def _jour(texte: str | None, aujourd_hui: date) -> date:
    return date.fromisoformat(texte) if texte else aujourd_hui


def creer_serveur(direction: ServiceDirection, procedures: ServiceProcedures,
                  horloge: Callable[[], date] = date.today) -> MCPServer:
    serveur = MCPServer("gestion-hoteliere", instructions=INSTRUCTIONS)

    def protege(appel):
        try:
            return appel()
        except ErreurMetier as e:
            return {"erreur": str(e)}
        except ValueError:
            return {"erreur": "Date invalide : utiliser le format AAAA-MM-JJ, par exemple 2026-12-04."}

    @serveur.tool(annotations=LECTURE)
    def occupation(jour: str | None = None) -> dict:
        """Taux d'occupation des chambres pour un jour (AAAA-MM-JJ, aujourd'hui par défaut)."""
        def f():
            o = direction.occupation(UTILISATEUR, _jour(jour, horloge()))
            return {"jour": o.jour.isoformat(), "chambres": o.chambres, "occupees": o.occupees,
                    "taux_pourcent": o.taux}
        return protege(f)

    @serveur.tool(annotations=LECTURE)
    def chambres(statut: str | None = None) -> dict:
        """Liste des chambres, filtrable par statut : libre, occupee, a_nettoyer, maintenance."""
        def f():
            valides = [s.value for s in StatutChambre]
            if statut and statut not in valides:
                return {"erreur": f"Statut inconnu « {statut} ». Valeurs possibles : {', '.join(valides)}."}
            liste = direction.chambres(UTILISATEUR, StatutChambre(statut) if statut else None)
            return {"chambres": [{"numero": c.numero, "type": c.type, "statut": c.statut.value,
                                  "tarif_nuit": c.tarif_nuit} for c in liste]}
        return protege(f)

    @serveur.tool(annotations=LECTURE)
    def caisse_du_jour(jour: str | None = None) -> dict:
        """Encaissements d'un jour par employé et par mode de paiement, avec le total général."""
        def f():
            lignes = direction.caisse_du_jour(UTILISATEUR, _jour(jour, horloge()))
            return {"lignes": [{"employe": l.employe, "mode": l.mode.value, "nombre": l.nombre,
                                "total": l.total} for l in lignes],
                    "total_general": sum(l.total for l in lignes)}
        return protege(f)

    @serveur.tool(annotations=LECTURE)
    def ecarts_de_caisse(jours: int = 7) -> dict:
        """Clôtures de caisse présentant un écart (manque ou excédent) sur les N derniers jours."""
        def f():
            clotures = direction.ecarts_de_caisse(UTILISATEUR, max(1, min(jours, 90)), horloge())
            return {"ecarts": [{"employe": c.employe, "jour": c.jour.isoformat(), "attendu": c.attendu,
                                "compte": c.compte, "ecart": c.ecart} for c in clotures]}
        return protege(f)

    @serveur.tool(annotations=LECTURE)
    def arrivees_et_departs(jour: str | None = None) -> dict:
        """Arrivées et départs prévus pour un jour (aujourd'hui par défaut)."""
        def f():
            return {"mouvements": [{**asdict(m), "statut": m.statut.value}
                                   for m in direction.mouvements(UTILISATEUR, _jour(jour, horloge()))]}
        return protege(f)

    @serveur.tool(annotations=LECTURE)
    def consulter_procedures(question: str) -> dict:
        """Recherche dans les procédures internes (réception, caisse, ménage, règlement).
        Renvoie les passages les plus pertinents avec leur document et leur section."""
        def f():
            extraits = procedures.rechercher(UTILISATEUR, question)
            return {"extraits": [{"document": e.document, "section": e.section, "texte": e.texte}
                                 for e in extraits]}
        return protege(f)

    return serveur
