"""Les garanties tenues par PostgreSQL, y compris sous accès simultanés."""
import threading
from datetime import date

import psycopg
import pytest

from hotel.adaptateurs.postgres.unite import UnitePostgres
from hotel.application.caisse import ServiceCaisse
from hotel.application.reservations import ServiceReservations
from hotel.domaine.erreurs import CaisseCloturee, ChambreIndisponible, OperationInterdite
from hotel.domaine.modeles import DemandePaiement, ModePaiement


@pytest.fixture
def services(url_base):
    ouvrir = lambda utilisateur: UnitePostgres(url_base, utilisateur)
    return ServiceReservations(ouvrir), ServiceCaisse(ouvrir)


def en_parallele(n: int, action) -> list:
    """Lance n fois `action` au même instant ; renvoie les résultats ou les exceptions."""
    depart, resultats = threading.Barrier(n), [None] * n

    def tache(i):
        depart.wait()
        try:
            resultats[i] = action(i)
        except Exception as e:
            resultats[i] = e

    fils = [threading.Thread(target=tache, args=(i,)) for i in range(n)]
    for f in fils:
        f.start()
    for f in fils:
        f.join()
    return resultats


def test_dix_postes_reservent_la_meme_chambre_au_meme_instant(services):
    resa, _ = services
    resultats = en_parallele(10, lambda i: resa.reserver(
        f"poste{i}", "A102", f"Client {i}", None, date(2027, 1, 10), date(2027, 1, 13)))
    reussites = [r for r in resultats if not isinstance(r, Exception)]
    refus = [r for r in resultats if isinstance(r, ChambreIndisponible)]
    autres = [repr(r) for r in resultats if isinstance(r, Exception) and r not in refus]
    assert (len(reussites), len(refus)) == (1, 9), autres


def test_vingt_paiements_simultanes_donnent_vingt_numeros_consecutifs(services, sql):
    _, caisse = services
    avant = sql.execute("SELECT coalesce(max(dernier), 0) FROM compteurs_recus").fetchone()[0]
    recus = en_parallele(20, lambda i: caisse.encaisser(
        f"caissier{i}", "Bar", 1000, ModePaiement.ESPECES, 1000))
    numeros = sorted(int(r.numero.rsplit("-", 1)[1]) for r in recus)
    assert numeros == list(range(avant + 1, avant + 21))          # ni trou, ni doublon


def test_un_paiement_ne_se_modifie_pas(services, sql):
    _, caisse = services
    recu = caisse.encaisser("caisse-x", "Restaurant", 16000, ModePaiement.ESPECES, 20000)
    with pytest.raises(psycopg.Error, match="ne se modifient pas"):
        sql.execute("UPDATE paiements SET montant = 1 WHERE numero_recu = %s", [recu.numero])
    with pytest.raises(psycopg.Error, match="ne se modifient pas"):
        sql.execute("DELETE FROM paiements WHERE numero_recu = %s", [recu.numero])


def test_la_base_calcule_monnaie_et_montant(services, sql):
    resa, caisse = services
    r = resa.reserver("reception", "B201", "Client", None, date(2027, 2, 1), date(2027, 2, 4))
    recu = caisse.encaisser("reception-y", "Acompte", 20000, ModePaiement.ESPECES, 25000, r.id)
    assert recu.monnaie_rendue == 5000
    assert sql.execute("SELECT montant_total FROM reservations WHERE id = %s",
                       [r.id]).fetchone()[0] == 105000                 # 3 nuits x 35 000


def test_la_base_refuse_la_monnaie_hors_especes(sql):
    with pytest.raises(psycopg.errors.CheckViolation):
        sql.execute("""INSERT INTO paiements (objet, montant, mode, somme_remise, encaisse_par)
                       VALUES ('Test', 1000, 'carte', 5000, 'x')""")


def test_cloture_l_attendu_vient_de_la_base(services):
    _, caisse = services
    caisse.encaisser("caisse-z", "Bar", 16000, ModePaiement.ESPECES, 20000)
    caisse.encaisser("caisse-z", "Bar", 7000, ModePaiement.MOBILE_MONEY)
    c = caisse.cloturer("caisse-z", date.today(), 15500)
    assert (c.attendu, c.ecart) == (16000, -500)
    with pytest.raises(CaisseCloturee):
        caisse.encaisser("caisse-z", "Bar", 1000, ModePaiement.ESPECES)
    with pytest.raises(CaisseCloturee):
        caisse.cloturer("caisse-z", date.today(), 16000)


def test_journal_d_audit_avec_auteur(services, sql):
    resa, _ = services
    r = resa.reserver("reception-audit", "B101", "Client", None, date(2027, 3, 1), date(2027, 3, 2))
    auteur = sql.execute("""SELECT utilisateur FROM journal_audit
                            WHERE table_nom = 'reservations' AND (donnees->>'id')::bigint = %s""",
                         [r.id]).fetchone()[0]
    assert auteur == "reception-audit"


def test_depart_refuse_tant_que_reste_a_payer(services):
    resa, caisse = services
    r = resa.reserver("reception", "B202", "Client", None, date(2027, 4, 1), date(2027, 4, 2))
    resa.accueillir("reception", r.id)
    with pytest.raises(OperationInterdite, match="35000"):
        resa.faire_partir("reception", r.id)
    caisse.encaisser("reception-dep", "Solde", 35000, ModePaiement.CARTE, reservation_id=r.id)
    resa.faire_partir("reception", r.id)


# --- Assistant, rapports et lecture seule -----------------------------------------

from hotel.application.direction import ServiceDirection
from hotel.application.procedures import ServiceProcedures
from tests.doublures import FauxEmbedding

PROCEDURE = """# Procédures de la réception
## Arrivée du client
Le réceptionniste vérifie une pièce d'identité et l'inscrit au registre des voyageurs.
## Annulation
L'annulation est gratuite jusqu'à 48 heures avant l'arrivée.
"""


@pytest.fixture
def procedures(url_base):
    ecriture = ServiceProcedures(lambda u: UnitePostgres(url_base, u), FauxEmbedding())
    ecriture.indexer("indexation", "Procédures de la réception", PROCEDURE)
    return ServiceProcedures(lambda u: UnitePostgres(url_base, u, lecture_seule=True), FauxEmbedding())


def test_recherche_francaise_sans_accents_ni_terminaisons(procedures):
    # « reception », « identite » sans accents ; « annuler » trouve « annulation »
    assert procedures.rechercher("x", "reception identite")[0].section == "Arrivée du client"
    assert procedures.rechercher("x", "annuler une réservation")[0].section == "Annulation"


def test_vecteurs_stockes_dans_postgresql(url_base, procedures, sql):
    n = sql.execute("""SELECT count(*) FROM extraits
                       WHERE modele_embedding = 'faux-embedding' AND array_length(embedding, 1) = 64""").fetchone()[0]
    assert n == 2


def test_une_transaction_en_lecture_seule_refuse_toute_ecriture(url_base):
    with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
        with UnitePostgres(url_base, "direction-mcp", lecture_seule=True) as uow:
            uow.caisse.encaisser(DemandePaiement("Test", 1000, ModePaiement.ESPECES, 1000, "intrus"))


def test_rapports_de_direction(url_base, services):
    resa, caisse = services
    r = resa.reserver("reception", "A201", "Client rapport", None, date(2027, 5, 10), date(2027, 5, 12))
    direction = ServiceDirection(lambda u: UnitePostgres(url_base, u, lecture_seule=True))
    types = {(m.chambre, m.type) for m in direction.mouvements("direction", date(2027, 5, 10))}
    assert ("A201", "arrivée") in types
    caisse.encaisser("caisse-rapport", "Bar", 3000, ModePaiement.MOBILE_MONEY)
    lignes = direction.caisse_du_jour("direction", date.today())
    assert any(l.employe == "caisse-rapport" and l.total == 3000 for l in lignes)
