"""Assistant des procédures (RAG) et serveur MCP, testés sans base ni Ollama."""
import asyncio
import json
from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient

from hotel.adaptateurs.memoire.unite import BaseMemoire
from hotel.api.app import creer_app
from hotel.application.caisse import ServiceCaisse
from hotel.application.direction import ServiceDirection
from hotel.application.procedures import REPONSE_INCONNUE, ServiceProcedures
from hotel.application.reservations import ServiceReservations
from hotel.domaine.erreurs import ErreurMetier
from hotel.domaine.modeles import Chambre, ModePaiement
from hotel.domaine.procedures import decouper_markdown, fusion_rrf
from hotel.mcp.serveur import creer_serveur
from tests.doublures import FauxEmbedding, FauxLLM

CAISSE = """# Procédures de caisse
## Clôture de la caisse
Un écart supérieur à 5 000 F est signalé au propriétaire le jour même.
## Encaissement
Chaque paiement donne lieu à un reçu numéroté.
"""
RECEPTION = """# Procédures de la réception
## Annulation
L'annulation est gratuite jusqu'à 48 heures avant la date d'arrivée.
"""


def test_decoupage_par_sections_sans_repeter_le_titre():
    assert decouper_markdown(CAISSE) == [
        ("Clôture de la caisse", "Un écart supérieur à 5 000 F est signalé au propriétaire le jour même."),
        ("Encaissement", "Chaque paiement donne lieu à un reçu numéroté.")]


def test_sous_sections_gardent_leur_chemin():
    texte = "# Doc\n## Caisse\nIntro.\n### Clôture\nDétail."
    assert [s for s, _ in decouper_markdown(texte)] == ["Caisse", "Caisse > Clôture"]


def test_fusion_rrf_favorise_le_consensus():
    assert fusion_rrf([[3, 1, 2], [1, 2, 3]], n=1) == [1]


@pytest.fixture
def base():
    return BaseMemoire([Chambre("A101", "standard", 25000)], horloge=lambda: datetime(2026, 12, 4, 9, 0))


@pytest.fixture
def indexe(base):
    service = ServiceProcedures(base.unite, FauxEmbedding())
    service.indexer("indexation", "Procédures de caisse", CAISSE)
    service.indexer("indexation", "Procédures de la réception", RECEPTION)
    return base


def test_recherche_hybride_trouve_la_bonne_section(indexe):
    extraits = ServiceProcedures(indexe.unite, FauxEmbedding()).rechercher("x", "écart de caisse")
    assert extraits[0].section == "Clôture de la caisse"


def test_reindexer_remplace_le_document(indexe):
    service = ServiceProcedures(indexe.unite)
    service.indexer("indexation", "Procédures de caisse", CAISSE)
    assert len(indexe.etat.extraits) == 3                     # pas de doublons


def test_reponse_citee_avec_le_modele_de_langage(indexe):
    llm = FauxLLM("Le délai est de 48 heures [1].")
    r = ServiceProcedures(indexe.unite, llm=llm).repondre("x", "délai d'annulation")
    assert r.sources_citees[0].section == "Annulation"
    assert "[1] (Procédures de la réception · Annulation)" in llm.messages_recus[0][1]["content"]


def test_sans_extrait_pertinent_pas_d_appel_au_modele(indexe):
    llm = FauxLLM()
    r = ServiceProcedures(indexe.unite, llm=llm).repondre("x", "football mondial")
    assert r.texte == REPONSE_INCONNUE and llm.messages_recus == []


def test_si_les_embeddings_tombent_le_texte_integral_suffit(indexe):
    class EmbeddingEnPanne(FauxEmbedding):
        def vectoriser(self, textes):
            raise ErreurMetier("Ollama arrêté")
    extraits = ServiceProcedures(indexe.unite, EmbeddingEnPanne()).rechercher("x", "annulation gratuite")
    assert extraits[0].section == "Annulation"


# --- Serveur MCP ---------------------------------------------------------------------

def appeler(serveur, outil, **arguments) -> dict:
    resultat = asyncio.run(serveur.call_tool(outil, arguments))
    return json.loads(resultat.content[0].text)


@pytest.fixture
def mcp(indexe):
    caisse = ServiceCaisse(indexe.unite)
    caisse.encaisser("bar1", "Bar", 16000, ModePaiement.ESPECES, 20000)
    caisse.encaisser("bar1", "Bar", 4000, ModePaiement.MOBILE_MONEY)
    caisse.cloturer("bar1", date(2026, 12, 4), 15000)
    return creer_serveur(ServiceDirection(indexe.unite), ServiceProcedures(indexe.unite),
                         horloge=lambda: date(2026, 12, 4))


def test_mcp_expose_six_outils_en_lecture_seule(mcp):
    outils = asyncio.run(mcp.list_tools())
    assert len(outils) == 6
    assert all(o.annotations.read_only_hint and not o.annotations.destructive_hint for o in outils)


def test_mcp_caisse_et_ecarts(mcp):
    assert appeler(mcp, "caisse_du_jour")["total_general"] == 20000
    ecart = appeler(mcp, "ecarts_de_caisse", jours=7)["ecarts"][0]
    assert (ecart["employe"], ecart["attendu"], ecart["ecart"]) == ("bar1", 16000, -1000)


def test_mcp_procedures_avec_source(mcp):
    extrait = appeler(mcp, "consulter_procedures", question="écart de caisse")["extraits"][0]
    assert (extrait["document"], extrait["section"]) == ("Procédures de caisse", "Clôture de la caisse")


def test_mcp_erreurs_en_francais(mcp):
    assert "AAAA-MM-JJ" in appeler(mcp, "occupation", jour="hier")["erreur"]
    assert "Valeurs possibles" in appeler(mcp, "chambres", statut="sale")["erreur"]


def test_api_assistant(indexe):
    procedures = ServiceProcedures(indexe.unite, llm=FauxLLM("48 heures [1]."))
    client = TestClient(creer_app(ServiceReservations(indexe.unite), ServiceCaisse(indexe.unite), procedures))
    r = client.post("/assistant/question", headers={"X-Utilisateur": "reception1"},
                    json={"question": "délai d'annulation gratuite"})
    assert r.status_code == 200 and r.json()["sources"][0]["section"] == "Annulation"
