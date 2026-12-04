"""Cas d'usage de la réception : réserver, accueillir, faire partir, libérer la chambre."""
from datetime import date

from ..domaine.erreurs import ChambreIndisponible, OperationInterdite
from ..domaine.modeles import Occupation, Reservation, StatutChambre, StatutReservation
from ..domaine.ports import FabriqueUnite
from ..domaine.regles import changer_statut, verifier_sejour


class ServiceReservations:
    def __init__(self, ouvrir: FabriqueUnite):
        self._ouvrir = ouvrir

    def reserver(self, utilisateur: str, chambre: str, client: str, telephone: str | None,
                 arrivee: date, depart: date) -> Reservation:
        verifier_sejour(arrivee, depart)
        with self._ouvrir(utilisateur) as uow:
            # Verrouiller la chambre met en file les postes qui réservent la même chambre au
            # même instant. Sans ce verrou, PostgreSQL peut détecter un interblocage
            # (deadlock) entre les insertions concurrentes, au lieu d'un refus clair.
            ch = uow.chambres.obtenir(chambre, verrouiller=True)
            if ch.statut is StatutChambre.MAINTENANCE:
                raise ChambreIndisponible(f"La chambre {chambre} est en maintenance.")
            # Le chevauchement reste refusé par le stockage (contrainte d'exclusion en base) :
            # c'est la garantie finale, quel que soit le chemin d'écriture.
            reservation = uow.reservations.creer(chambre, client, telephone, arrivee, depart,
                                                 ch.tarif_nuit, utilisateur)
            uow.valider()
            return reservation

    def accueillir(self, utilisateur: str, reservation_id: int) -> Reservation:
        with self._ouvrir(utilisateur) as uow:
            r = uow.reservations.obtenir(reservation_id, verrouiller=True)
            if r.statut is not StatutReservation.CONFIRMEE:
                raise OperationInterdite(f"Réservation {r.id} : statut « {r.statut.value} », "
                                         "l'arrivée n'est pas possible.")
            ch = uow.chambres.obtenir(r.chambre, verrouiller=True)
            changer_statut(ch, StatutChambre.OCCUPEE)     # refuse une chambre pas encore nettoyée
            uow.chambres.enregistrer_statut(ch)
            uow.reservations.changer_statut(r.id, StatutReservation.EN_COURS)
            uow.valider()
            r.statut = StatutReservation.EN_COURS
            return r

    def faire_partir(self, utilisateur: str, reservation_id: int) -> Reservation:
        with self._ouvrir(utilisateur) as uow:
            r = uow.reservations.obtenir(reservation_id, verrouiller=True)
            if r.statut is not StatutReservation.EN_COURS:
                raise OperationInterdite(f"Réservation {r.id} : le client n'est pas en séjour.")
            reste = r.montant_total - uow.reservations.deja_paye(r.id)
            if reste > 0:
                raise OperationInterdite(f"Départ impossible : il reste {reste} F à payer.")
            ch = uow.chambres.obtenir(r.chambre, verrouiller=True)
            changer_statut(ch, StatutChambre.A_NETTOYER)
            uow.chambres.enregistrer_statut(ch)
            uow.reservations.changer_statut(r.id, StatutReservation.TERMINEE)
            uow.valider()
            r.statut = StatutReservation.TERMINEE
            return r

    def annuler(self, utilisateur: str, reservation_id: int) -> Reservation:
        with self._ouvrir(utilisateur) as uow:
            r = uow.reservations.obtenir(reservation_id, verrouiller=True)
            if r.statut is not StatutReservation.CONFIRMEE:
                raise OperationInterdite("Seule une réservation confirmée, pas encore commencée, "
                                         "peut être annulée.")
            if uow.reservations.deja_paye(r.id) > 0:
                raise OperationInterdite("Un acompte a été payé : l'annuler d'abord, "
                                         "avec l'accord du gérant.")
            uow.reservations.changer_statut(r.id, StatutReservation.ANNULEE)
            uow.valider()
            r.statut = StatutReservation.ANNULEE
            return r

    def menage_termine(self, utilisateur: str, numero: str) -> None:
        with self._ouvrir(utilisateur) as uow:
            ch = uow.chambres.obtenir(numero, verrouiller=True)
            changer_statut(ch, StatutChambre.LIBRE)
            uow.chambres.enregistrer_statut(ch)
            uow.valider()

    def chambres(self, utilisateur: str, statut: StatutChambre | None = None):
        with self._ouvrir(utilisateur) as uow:
            return uow.chambres.lister(statut)

    def occupation(self, utilisateur: str, jour: date) -> Occupation:
        with self._ouvrir(utilisateur) as uow:
            return uow.reservations.occupation(jour)
