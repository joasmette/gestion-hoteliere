"""Adaptateur en mémoire : mêmes règles que la base, pour des tests unitaires rapides.

Il reproduit les garanties de PostgreSQL (chevauchement interdit, numéros de reçus
consécutifs, caisse clôturée, annulation complète si la transaction n'est pas validée)
afin que les services se comportent de la même façon. Il sert aux tests, pas à la production.
"""
import copy
import re
import unicodedata
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from typing import Callable

from ...domaine.erreurs import CaisseCloturee, ChambreIndisponible, Introuvable
from ...domaine.modeles import (Chambre, Cloture, DemandePaiement, Extrait, LigneCaisse, ModePaiement,
                                Mouvement, Occupation, Recu, Reservation, StatutChambre,
                                StatutReservation)

ACTIVES = (StatutReservation.CONFIRMEE, StatutReservation.EN_COURS)


@dataclass
class Etat:
    chambres: dict[str, Chambre]
    reservations: dict[int, Reservation] = field(default_factory=dict)
    paiements: list[Recu] = field(default_factory=list)
    clotures: dict[tuple[str, date], Cloture] = field(default_factory=dict)
    compteurs: dict[int, int] = field(default_factory=dict)
    journal: list[tuple[str, str]] = field(default_factory=list)
    # extraits : id -> (document, section, texte, vecteur, modèle)
    extraits: dict[int, tuple] = field(default_factory=dict)


class BaseMemoire:
    """Joue le rôle de la base de données : l'état partagé entre les unités de travail."""

    def __init__(self, chambres: list[Chambre], horloge: Callable[[], datetime] = datetime.now):
        self.etat = Etat({c.numero: c for c in chambres})
        self.horloge = horloge

    def unite(self, utilisateur: str) -> "UniteMemoire":
        return UniteMemoire(self, utilisateur)


class _Depot:
    def __init__(self, etat: Etat, utilisateur: str, horloge):
        self._e, self._u, self._horloge = etat, utilisateur, horloge

    def _tracer(self, action: str) -> None:
        self._e.journal.append((self._u, action))


class ChambresMemoire(_Depot):
    def lister(self, statut: StatutChambre | None = None) -> list[Chambre]:
        return [replace(c) for _, c in sorted(self._e.chambres.items())
                if statut is None or c.statut is statut]

    def obtenir(self, numero: str, verrouiller: bool = False) -> Chambre:
        if numero not in self._e.chambres:
            raise Introuvable(f"Chambre {numero} inconnue.")
        return replace(self._e.chambres[numero])

    def enregistrer_statut(self, chambre: Chambre) -> None:
        self._e.chambres[chambre.numero].statut = chambre.statut
        self._tracer(f"chambre {chambre.numero} -> {chambre.statut.value}")


class ReservationsMemoire(_Depot):
    def creer(self, chambre, client, telephone, arrivee, depart, tarif_nuit, cree_par) -> Reservation:
        for r in self._e.reservations.values():
            if r.chambre == chambre and r.statut in ACTIVES and arrivee < r.depart and r.arrivee < depart:
                raise ChambreIndisponible("La chambre est déjà réservée sur tout ou partie de ces dates.")
        r = Reservation(len(self._e.reservations) + 1, chambre, client.strip(), arrivee, depart, tarif_nuit)
        self._e.reservations[r.id] = r
        self._tracer(f"réservation {r.id}")
        return replace(r)

    def obtenir(self, id: int, verrouiller: bool = False) -> Reservation:
        if id not in self._e.reservations:
            raise Introuvable(f"Réservation {id} inconnue.")
        return replace(self._e.reservations[id])

    def changer_statut(self, id: int, statut: StatutReservation) -> None:
        self._e.reservations[id].statut = statut
        self._tracer(f"réservation {id} -> {statut.value}")

    def deja_paye(self, id: int) -> int:
        return sum(p.montant for p in self._e.paiements if p.reservation_id == id)

    def occupation(self, jour: date) -> Occupation:
        total = sum(1 for c in self._e.chambres.values() if c.statut is not StatutChambre.MAINTENANCE)
        occupees = sum(1 for r in self._e.reservations.values()
                       if r.statut in ACTIVES and r.arrivee <= jour < r.depart)
        return Occupation(jour, total, occupees)


class CaisseMemoire(_Depot):
    def encaisser(self, d: DemandePaiement) -> Recu:
        maintenant = self._horloge()
        if (d.encaisse_par, maintenant.date()) in self._e.clotures:
            raise CaisseCloturee(f"La caisse de {d.encaisse_par} est déjà clôturée pour ce jour.")
        n = self._e.compteurs[maintenant.year] = self._e.compteurs.get(maintenant.year, 0) + 1
        recu = Recu(f"REC-{maintenant.year}-{n:05d}", d.objet, d.montant, d.mode, d.somme_remise,
                    d.somme_remise - d.montant, d.encaisse_par, maintenant, d.reservation_id)
        self._e.paiements.append(recu)
        self._tracer(f"paiement {recu.numero}")
        return replace(recu)

    def obtenir_recu(self, numero: str) -> Recu:
        for p in self._e.paiements:
            if p.numero == numero:
                recu = replace(p)
                if recu.reservation_id is not None:
                    r = self._e.reservations[recu.reservation_id]
                    paye = sum(x.montant for x in self._e.paiements if x.reservation_id == r.id)
                    recu.reste_a_payer = r.montant_total - paye
                return recu
        raise Introuvable(f"Reçu {numero} introuvable.")

    def cloturer(self, employe: str, jour: date, compte: int) -> Cloture:
        if (employe, jour) in self._e.clotures:
            raise CaisseCloturee("Cette caisse est déjà clôturée pour ce jour.")
        attendu = sum(p.montant for p in self._e.paiements
                      if p.encaisse_par == employe and p.encaisse_le.date() == jour
                      and p.mode is ModePaiement.ESPECES)
        self._e.clotures[(employe, jour)] = Cloture(employe, jour, attendu, compte)
        return self._e.clotures[(employe, jour)]


class RapportsMemoire(_Depot):
    def caisse_du_jour(self, jour: date) -> list[LigneCaisse]:
        groupes: dict[tuple, list[int]] = {}
        for p in self._e.paiements:
            if p.encaisse_le.date() == jour:
                groupes.setdefault((p.encaisse_par, p.mode), []).append(p.montant)
        return [LigneCaisse(e, m, len(v), sum(v))
                for (e, m), v in sorted(groupes.items(), key=lambda x: (x[0][0], x[0][1].value))]

    def clotures(self, depuis: date) -> list[Cloture]:
        return sorted((c for c in self._e.clotures.values() if c.jour >= depuis),
                      key=lambda c: (c.jour, c.employe), reverse=True)

    def mouvements(self, jour: date) -> list[Mouvement]:
        res = []
        for r in self._e.reservations.values():
            if r.statut is not StatutReservation.ANNULEE and jour in (r.arrivee, r.depart):
                res.append(Mouvement(r.id, r.chambre, r.client,
                                     "arrivée" if r.arrivee == jour else "départ", r.statut))
        return sorted(res, key=lambda m: (m.type, m.chambre))


def _racines(texte: str) -> set[str]:
    """Approximation de la racinisation de PostgreSQL : minuscules, sans accents, 5 lettres."""
    texte = unicodedata.normalize("NFD", texte.lower())
    texte = "".join(c for c in texte if unicodedata.category(c) != "Mn")
    return {m[:5] for m in re.findall(r"[a-z0-9]{3,}", texte)}


class ProceduresMemoire(_Depot):
    def remplacer_document(self, titre, extraits, vecteurs, modele) -> int:
        for i in [i for i, v in self._e.extraits.items() if v[0] == titre]:
            del self._e.extraits[i]
        depart = max(self._e.extraits, default=0) + 1
        for k, (section, texte) in enumerate(extraits):
            self._e.extraits[depart + k] = (titre, section, texte,
                                            vecteurs[k] if vecteurs else None, modele)
        return 1

    def recherche_texte(self, question: str, n: int) -> list[int]:
        q = _racines(question)
        scores = {i: len(q & _racines(v[1] + " " + v[2])) for i, v in self._e.extraits.items()}
        return [i for i, s in sorted(scores.items(), key=lambda x: (-x[1], x[0])) if s > 0][:n]

    def vecteurs(self, modele: str):
        lignes = [(i, v[3]) for i, v in sorted(self._e.extraits.items()) if v[4] == modele and v[3]]
        return [i for i, _ in lignes], [v for _, v in lignes]

    def extraits(self, ids) -> list[Extrait]:
        return [Extrait(i, *self._e.extraits[i][:3]) for i in ids if i in self._e.extraits]


class UniteMemoire:
    def __init__(self, base: BaseMemoire, utilisateur: str):
        self._base, self._utilisateur = base, utilisateur

    def __enter__(self) -> "UniteMemoire":
        self._brouillon = copy.deepcopy(self._base.etat)     # on travaille sur une copie
        args = (self._brouillon, self._utilisateur, self._base.horloge)
        self.chambres = ChambresMemoire(*args)
        self.reservations = ReservationsMemoire(*args)
        self.caisse = CaisseMemoire(*args)
        self.rapports = RapportsMemoire(*args)
        self.procedures = ProceduresMemoire(*args)
        return self

    def valider(self) -> None:
        self._base.etat = self._brouillon                   # la copie devient l'état officiel

    def __exit__(self, *exc) -> None:
        pass                                                # non validé : la copie est abandonnée
