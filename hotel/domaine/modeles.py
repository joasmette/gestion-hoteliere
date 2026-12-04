"""Objets métier. Les montants sont des entiers en FCFA (pas de centimes, pas de float)."""
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from enum import Enum


class StatutChambre(str, Enum):
    LIBRE = "libre"
    OCCUPEE = "occupee"
    A_NETTOYER = "a_nettoyer"
    MAINTENANCE = "maintenance"


class StatutReservation(str, Enum):
    CONFIRMEE = "confirmee"
    EN_COURS = "en_cours"
    TERMINEE = "terminee"
    ANNULEE = "annulee"


class ModePaiement(str, Enum):
    ESPECES = "especes"
    MOBILE_MONEY = "mobile_money"
    CARTE = "carte"
    VIREMENT = "virement"


@dataclass
class Chambre:
    numero: str
    type: str
    tarif_nuit: int
    statut: StatutChambre = StatutChambre.LIBRE


@dataclass
class Reservation:
    id: int
    chambre: str
    client: str
    arrivee: date
    depart: date                      # jour du départ, non facturé
    tarif_nuit: int
    statut: StatutReservation = StatutReservation.CONFIRMEE

    @property
    def nuits(self) -> int:
        return (self.depart - self.arrivee).days

    @property
    def montant_total(self) -> int:
        return self.nuits * self.tarif_nuit


@dataclass(frozen=True)
class DemandePaiement:
    objet: str
    montant: int
    mode: ModePaiement
    somme_remise: int
    encaisse_par: str
    reservation_id: int | None = None


@dataclass
class Recu:
    numero: str
    objet: str
    montant: int
    mode: ModePaiement
    somme_remise: int
    monnaie_rendue: int
    encaisse_par: str
    encaisse_le: datetime
    reservation_id: int | None = None
    reste_a_payer: int | None = None   # renseigné quand le paiement concerne une réservation


@dataclass(frozen=True)
class Cloture:
    employe: str
    jour: date
    attendu: int
    compte: int

    @property
    def ecart(self) -> int:
        return self.compte - self.attendu


@dataclass(frozen=True)
class Occupation:
    jour: date
    chambres: int
    occupees: int

    @property
    def taux(self) -> float:
        return round(100 * self.occupees / self.chambres, 1) if self.chambres else 0.0


# --- Assistant des procédures (RAG) ----------------------------------------------------

@dataclass(frozen=True)
class Extrait:
    id: int
    document: str
    section: str
    texte: str


@dataclass
class ReponseAssistant:
    question: str
    texte: str | None              # None si aucun modèle de langage n'est configuré
    extraits: list[Extrait]

    @property
    def sources_citees(self) -> list[Extrait]:
        numeros = {int(n) for n in re.findall(r"\[(\d+)\]", self.texte or "")}
        return [e for i, e in enumerate(self.extraits, start=1) if i in numeros]


# --- Rapports de direction ------------------------------------------------------------

@dataclass(frozen=True)
class LigneCaisse:
    employe: str
    mode: ModePaiement
    nombre: int
    total: int


@dataclass(frozen=True)
class Mouvement:
    reservation_id: int
    chambre: str
    client: str
    type: str                      # « arrivée » ou « départ »
    statut: StatutReservation
