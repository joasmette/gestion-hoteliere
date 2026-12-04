"""Lectures pour la direction : ce que le propriétaire consulte à distance."""
from datetime import date, timedelta

from ..domaine.modeles import Chambre, Cloture, LigneCaisse, Mouvement, Occupation, StatutChambre
from ..domaine.ports import FabriqueUnite


class ServiceDirection:
    """Toutes les méthodes sont en lecture : la fabrique fournie doit ouvrir des
    transactions en lecture seule (voir composition.py)."""

    def __init__(self, ouvrir_lecture: FabriqueUnite):
        self._ouvrir = ouvrir_lecture

    def occupation(self, utilisateur: str, jour: date) -> Occupation:
        with self._ouvrir(utilisateur) as uow:
            return uow.reservations.occupation(jour)

    def chambres(self, utilisateur: str, statut: StatutChambre | None = None) -> list[Chambre]:
        with self._ouvrir(utilisateur) as uow:
            return uow.chambres.lister(statut)

    def caisse_du_jour(self, utilisateur: str, jour: date) -> list[LigneCaisse]:
        with self._ouvrir(utilisateur) as uow:
            return uow.rapports.caisse_du_jour(jour)

    def ecarts_de_caisse(self, utilisateur: str, jours: int, aujourd_hui: date) -> list[Cloture]:
        """Clôtures des N derniers jours dont l'écart n'est pas nul."""
        with self._ouvrir(utilisateur) as uow:
            return [c for c in uow.rapports.clotures(aujourd_hui - timedelta(days=jours))
                    if c.ecart != 0]

    def mouvements(self, utilisateur: str, jour: date) -> list[Mouvement]:
        with self._ouvrir(utilisateur) as uow:
            return uow.rapports.mouvements(jour)
