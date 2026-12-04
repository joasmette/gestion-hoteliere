"""L'API testée sans base : l'adaptateur mémoire est branché à la place de PostgreSQL."""
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from hotel.adaptateurs.memoire.unite import BaseMemoire
from hotel.api.app import creer_app
from hotel.application.caisse import ServiceCaisse
from hotel.application.reservations import ServiceReservations
from hotel.domaine.modeles import Chambre

H = {"X-Utilisateur": "reception1"}


@pytest.fixture
def client():
    base = BaseMemoire([Chambre("A101", "standard", 25000)], horloge=lambda: datetime(2026, 12, 4, 14, 10))
    return TestClient(creer_app(ServiceReservations(base.unite), ServiceCaisse(base.unite)))


def test_parcours_reservation_et_recu(client):
    r = client.post("/reservations", headers=H, json={
        "chambre": "A101", "client": "Client", "arrivee": "2026-12-10", "depart": "2026-12-12"})
    assert r.status_code == 201 and r.json()["montant_total"] == 50000

    p = client.post("/paiements", headers=H, json={
        "objet": "Acompte A101", "montant": 16000, "mode": "especes", "somme_remise": 20000,
        "reservation_id": r.json()["id"]})
    assert p.status_code == 201 and p.json()["monnaie_rendue"] == 4000

    recu = client.get(f"/recus/{p.json()['numero']}", headers=H).text
    assert "REC-2026-00001" in recu and "seize mille francs CFA" in " ".join(recu.split())
    assert "Reste à payer           34 000 F" in recu
    assert all(len(ligne) <= 32 for ligne in recu.splitlines())       # imprimante 80 mm


def test_erreurs_metier_en_codes_http(client):
    corps = {"chambre": "A101", "client": "C", "arrivee": "2026-12-10", "depart": "2026-12-12"}
    client.post("/reservations", headers=H, json=corps)
    assert client.post("/reservations", headers=H, json=corps).status_code == 409
    assert client.post("/reservations/99/arrivee", headers=H).status_code == 404
    assert client.post("/reservations", headers=H, json={**corps, "depart": "2026-12-10"}).status_code == 422


def test_utilisateur_obligatoire(client):
    assert client.get("/chambres").status_code == 422
