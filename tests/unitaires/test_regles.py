from datetime import date

import pytest

from hotel.domaine.erreurs import PaiementInvalide, SejourInvalide, TransitionInterdite
from hotel.domaine.modeles import Chambre, ModePaiement, StatutChambre
from hotel.domaine.regles import changer_statut, en_lettres, verifier_paiement, verifier_sejour


def test_sejour_compte_les_nuits():
    assert verifier_sejour(date(2026, 12, 10), date(2026, 12, 13)) == 3


@pytest.mark.parametrize("depart", [date(2026, 12, 10), date(2026, 12, 9)])
def test_sejour_sans_nuit_refuse(depart):
    with pytest.raises(SejourInvalide):
        verifier_sejour(date(2026, 12, 10), depart)


def test_monnaie_seulement_en_especes():
    assert verifier_paiement(16000, ModePaiement.ESPECES, 20000) == 20000
    assert verifier_paiement(16000, ModePaiement.MOBILE_MONEY, None) == 16000
    with pytest.raises(PaiementInvalide):
        verifier_paiement(16000, ModePaiement.CARTE, 20000)


def test_somme_remise_insuffisante():
    with pytest.raises(PaiementInvalide, match="insuffisante"):
        verifier_paiement(16000, ModePaiement.ESPECES, 15000)


def test_cycle_de_vie_chambre():
    ch = Chambre("A101", "standard", 25000)
    changer_statut(ch, StatutChambre.OCCUPEE)
    changer_statut(ch, StatutChambre.A_NETTOYER)
    with pytest.raises(TransitionInterdite):
        changer_statut(ch, StatutChambre.OCCUPEE)      # pas de client dans une chambre sale
    changer_statut(ch, StatutChambre.LIBRE)
    assert ch.statut is StatutChambre.LIBRE


@pytest.mark.parametrize("n, texte", [
    (16000, "seize mille"),
    (71, "soixante et onze"),
    (80, "quatre-vingts"),
    (80000, "quatre-vingt mille"),
    (200000, "deux cent mille"),
    (1091040, "un million quatre-vingt-onze mille quarante"),
    (2500000, "deux millions cinq cent mille"),
])
def test_montant_en_lettres(n, texte):
    assert en_lettres(n) == texte
