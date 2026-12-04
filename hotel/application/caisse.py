"""Cas d'usage de la caisse : encaisser avec reçu, retrouver un reçu, clôturer la journée."""
from datetime import date

from ..domaine.erreurs import OperationInterdite, PaiementInvalide
from ..domaine.modeles import Cloture, DemandePaiement, ModePaiement, Recu, StatutReservation
from ..domaine.ports import FabriqueUnite
from ..domaine.regles import verifier_paiement


class ServiceCaisse:
    def __init__(self, ouvrir: FabriqueUnite):
        self._ouvrir = ouvrir

    def encaisser(self, utilisateur: str, objet: str, montant: int, mode: ModePaiement,
                  somme_remise: int | None = None, reservation_id: int | None = None) -> Recu:
        somme_remise = verifier_paiement(montant, mode, somme_remise)
        with self._ouvrir(utilisateur) as uow:
            reste = None
            if reservation_id is not None:
                r = uow.reservations.obtenir(reservation_id, verrouiller=True)
                if r.statut in (StatutReservation.ANNULEE, StatutReservation.TERMINEE):
                    raise OperationInterdite(f"Réservation {r.id} : statut « {r.statut.value} ».")
                reste = r.montant_total - uow.reservations.deja_paye(r.id)
                if montant > reste:
                    raise PaiementInvalide(f"Le montant dépasse le reste à payer ({reste} F).")
            recu = uow.caisse.encaisser(DemandePaiement(
                objet=objet.strip(), montant=montant, mode=mode, somme_remise=somme_remise,
                encaisse_par=utilisateur, reservation_id=reservation_id))
            uow.valider()
            if reste is not None:
                recu.reste_a_payer = reste - montant
            return recu

    def recu(self, utilisateur: str, numero: str) -> Recu:
        with self._ouvrir(utilisateur) as uow:
            return uow.caisse.obtenir_recu(numero)

    def cloturer(self, utilisateur: str, jour: date, compte: int) -> Cloture:
        if compte < 0:
            raise PaiementInvalide("Le montant compté ne peut pas être négatif.")
        with self._ouvrir(utilisateur) as uow:
            cloture = uow.caisse.cloturer(utilisateur, jour, compte)
            uow.valider()
            return cloture
