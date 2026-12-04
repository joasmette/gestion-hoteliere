"""Les services testés sans base de données, grâce à l'adaptateur en mémoire."""
from datetime import date, datetime

import pytest

from hotel.adaptateurs.memoire.unite import BaseMemoire
from hotel.application.caisse import ServiceCaisse
from hotel.application.reservations import ServiceReservations
from hotel.domaine.erreurs import (CaisseCloturee, ChambreIndisponible, OperationInterdite,
                                   PaiementInvalide, TransitionInterdite)
from hotel.domaine.modeles import Chambre, ModePaiement, StatutChambre, StatutReservation

AUJOURDHUI = datetime(2026, 12, 4, 10, 0)
ESPECES, MOMO = ModePaiement.ESPECES, ModePaiement.MOBILE_MONEY


@pytest.fixture
def base():
    return BaseMemoire([Chambre("A101", "standard", 25000), Chambre("A102", "standard", 25000),
                        Chambre("B301", "suite", 60000, StatutChambre.MAINTENANCE)],
                       horloge=lambda: AUJOURDHUI)


@pytest.fixture
def resa(base):
    return ServiceReservations(base.unite)


@pytest.fixture
def caisse(base):
    return ServiceCaisse(base.unite)


def test_reservation_calcule_le_montant(resa):
    r = resa.reserver("reception", "A101", "Client", None, date(2026, 12, 10), date(2026, 12, 13))
    assert (r.nuits, r.montant_total) == (3, 75000)


def test_chevauchement_refuse_mais_depart_et_arrivee_le_meme_jour_acceptes(resa):
    resa.reserver("reception", "A101", "Client 1", None, date(2026, 12, 10), date(2026, 12, 13))
    with pytest.raises(ChambreIndisponible):
        resa.reserver("reception", "A101", "Client 2", None, date(2026, 12, 12), date(2026, 12, 14))
    resa.reserver("reception", "A101", "Client 3", None, date(2026, 12, 13), date(2026, 12, 15))


def test_chambre_en_maintenance_non_reservable(resa):
    with pytest.raises(ChambreIndisponible, match="maintenance"):
        resa.reserver("reception", "B301", "Client", None, date(2026, 12, 10), date(2026, 12, 11))


def test_une_reservation_annulee_libere_les_dates(resa):
    r = resa.reserver("reception", "A101", "Client 1", None, date(2026, 12, 10), date(2026, 12, 13))
    resa.annuler("reception", r.id)
    resa.reserver("reception", "A101", "Client 2", None, date(2026, 12, 10), date(2026, 12, 13))


def test_sejour_complet_avec_paiements(resa, caisse, base):
    r = resa.reserver("reception", "A101", "Client", None, date(2026, 12, 10), date(2026, 12, 12))
    acompte = caisse.encaisser("reception", "Acompte", 20000, ESPECES, 25000, r.id)
    assert (acompte.numero, acompte.monnaie_rendue, acompte.reste_a_payer) == ("REC-2026-00001", 5000, 30000)

    resa.accueillir("reception", r.id)
    with pytest.raises(OperationInterdite, match="30000"):
        resa.faire_partir("reception", r.id)          # on ne part pas sans avoir payé

    solde = caisse.encaisser("reception", "Solde", 30000, MOMO, reservation_id=r.id)
    assert (solde.numero, solde.reste_a_payer) == ("REC-2026-00002", 0)
    resa.faire_partir("reception", r.id)
    assert base.etat.chambres["A101"].statut is StatutChambre.A_NETTOYER
    assert base.etat.reservations[r.id].statut is StatutReservation.TERMINEE


def test_arrivee_refusee_tant_que_la_chambre_n_est_pas_nettoyee(resa, base):
    base.etat.chambres["A101"].statut = StatutChambre.A_NETTOYER
    r = resa.reserver("reception", "A101", "Client", None, date(2026, 12, 10), date(2026, 12, 11))
    with pytest.raises(TransitionInterdite):
        resa.accueillir("reception", r.id)
    resa.menage_termine("menage", "A101")
    resa.accueillir("reception", r.id)


def test_trop_percu_refuse(resa, caisse):
    r = resa.reserver("reception", "A101", "Client", None, date(2026, 12, 10), date(2026, 12, 11))
    with pytest.raises(PaiementInvalide, match="reste à payer"):
        caisse.encaisser("reception", "Paiement", 30000, MOMO, reservation_id=r.id)


def test_cloture_calcule_l_ecart_et_ferme_la_caisse(caisse):
    caisse.encaisser("bar", "Bar", 16000, ESPECES, 20000)
    caisse.encaisser("bar", "Bar", 5000, MOMO)                 # hors espèces : pas dans le tiroir
    cloture = caisse.cloturer("bar", AUJOURDHUI.date(), 15000)
    assert (cloture.attendu, cloture.ecart) == (16000, -1000)
    with pytest.raises(CaisseCloturee):
        caisse.encaisser("bar", "Bar", 1000, ESPECES)


def test_une_erreur_annule_toute_l_operation(resa, base):
    avant = len(base.etat.reservations)
    with pytest.raises(ChambreIndisponible):
        resa.reserver("reception", "B301", "Client", None, date(2026, 12, 10), date(2026, 12, 11))
    assert len(base.etat.reservations) == avant


def test_chaque_ecriture_porte_son_auteur(resa, base):
    resa.reserver("reception1", "A101", "Client", None, date(2026, 12, 10), date(2026, 12, 11))
    assert base.etat.journal[-1] == ("reception1", "réservation 1")
