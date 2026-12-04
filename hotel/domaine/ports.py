"""Ports : ce dont l'application a besoin pour stocker et lire, sans dire comment.

Deux implémentations existent : PostgreSQL (production) et mémoire (tests unitaires).
"""
from datetime import date
from typing import Callable, Protocol

from typing import Sequence

from .modeles import (Chambre, Cloture, DemandePaiement, Extrait, LigneCaisse, Mouvement,
                      Occupation, Recu, Reservation, StatutChambre, StatutReservation)


class DepotChambres(Protocol):
    def lister(self, statut: StatutChambre | None = None) -> list[Chambre]: ...
    def obtenir(self, numero: str, verrouiller: bool = False) -> Chambre: ...
    def enregistrer_statut(self, chambre: Chambre) -> None: ...


class DepotReservations(Protocol):
    def creer(self, chambre: str, client: str, telephone: str | None,
              arrivee: date, depart: date, tarif_nuit: int, cree_par: str) -> Reservation:
        """Lève ChambreIndisponible si le séjour chevauche une réservation active."""
        ...
    def obtenir(self, id: int, verrouiller: bool = False) -> Reservation: ...
    def changer_statut(self, id: int, statut: StatutReservation) -> None: ...
    def deja_paye(self, id: int) -> int: ...
    def occupation(self, jour: date) -> Occupation: ...


class DepotCaisse(Protocol):
    def encaisser(self, demande: DemandePaiement) -> Recu:
        """Attribue le numéro de reçu. Lève CaisseCloturee si la caisse du jour est fermée."""
        ...
    def obtenir_recu(self, numero: str) -> Recu: ...
    def cloturer(self, employe: str, jour: date, compte: int) -> Cloture:
        """L'attendu est calculé par le stockage, pas fourni par l'appelant."""
        ...


class DepotRapports(Protocol):
    """Lectures pour la direction."""
    def caisse_du_jour(self, jour: date) -> list[LigneCaisse]: ...
    def clotures(self, depuis: date) -> list[Cloture]: ...
    def mouvements(self, jour: date) -> list[Mouvement]: ...


class DepotProcedures(Protocol):
    """Base documentaire de l'assistant."""
    def remplacer_document(self, titre: str, extraits: list[tuple[str, str]],
                           vecteurs: list[list[float]] | None, modele: str | None) -> int: ...
    def recherche_texte(self, question: str, n: int) -> list[int]:
        """Identifiants des extraits, du plus au moins pertinent (texte intégral)."""
        ...
    def vecteurs(self, modele: str) -> tuple[list[int], list[list[float]]]: ...
    def extraits(self, ids: Sequence[int]) -> list[Extrait]: ...


class UniteDeTravail(Protocol):
    """Une transaction : tout est validé ensemble, ou rien."""
    chambres: DepotChambres
    reservations: DepotReservations
    caisse: DepotCaisse
    rapports: DepotRapports
    procedures: DepotProcedures

    def __enter__(self) -> "UniteDeTravail": ...
    def __exit__(self, *exc) -> None: ...
    def valider(self) -> None: ...


class ModeleEmbedding(Protocol):
    nom: str
    def vectoriser(self, textes: Sequence[str]) -> list[list[float]]: ...


class ModeleLangage(Protocol):
    nom: str
    def completer(self, messages: list[dict]) -> str: ...


# Ouvre une unité de travail au nom d'un utilisateur (tracé dans le journal d'audit)
FabriqueUnite = Callable[[str], UniteDeTravail]
