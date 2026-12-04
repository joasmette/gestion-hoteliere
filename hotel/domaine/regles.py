"""Règles métier pures : aucune dépendance, testables en isolation."""
from datetime import date

from .erreurs import PaiementInvalide, SejourInvalide, TransitionInterdite
from .modeles import Chambre, ModePaiement, StatutChambre

DUREE_MAX_NUITS = 90

# Cycle de vie d'une chambre : ce qui est autorisé depuis chaque statut
TRANSITIONS = {
    StatutChambre.LIBRE:       {StatutChambre.OCCUPEE, StatutChambre.MAINTENANCE},
    StatutChambre.OCCUPEE:     {StatutChambre.A_NETTOYER},
    StatutChambre.A_NETTOYER:  {StatutChambre.LIBRE, StatutChambre.MAINTENANCE},
    StatutChambre.MAINTENANCE: {StatutChambre.LIBRE},
}


def verifier_sejour(arrivee: date, depart: date) -> int:
    """Renvoie le nombre de nuits, ou lève SejourInvalide."""
    nuits = (depart - arrivee).days
    if nuits < 1:
        raise SejourInvalide("Le départ doit être au moins le lendemain de l'arrivée.")
    if nuits > DUREE_MAX_NUITS:
        raise SejourInvalide(f"Séjour limité à {DUREE_MAX_NUITS} nuits par réservation.")
    return nuits


def verifier_paiement(montant: int, mode: ModePaiement, somme_remise: int | None) -> int:
    """Renvoie la somme remise effective. La monnaie ne se rend qu'en espèces."""
    if montant <= 0:
        raise PaiementInvalide("Le montant doit être positif.")
    if somme_remise is None:
        somme_remise = montant
    if mode is not ModePaiement.ESPECES and somme_remise != montant:
        raise PaiementInvalide("Hors espèces, la somme remise est égale au montant.")
    if somme_remise < montant:
        raise PaiementInvalide(
            f"Somme remise insuffisante : {somme_remise} F pour {montant} F à payer.")
    return somme_remise


def changer_statut(chambre: Chambre, nouveau: StatutChambre) -> None:
    if nouveau not in TRANSITIONS[chambre.statut]:
        raise TransitionInterdite(
            f"Chambre {chambre.numero} : passage de « {chambre.statut.value} » "
            f"à « {nouveau.value} » impossible.")
    chambre.statut = nouveau


# --- Montant en lettres, pour le reçu ---------------------------------------------

_UNITES = ["zéro", "un", "deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf",
           "dix", "onze", "douze", "treize", "quatorze", "quinze", "seize", "dix-sept",
           "dix-huit", "dix-neuf"]
_DIZAINES = {2: "vingt", 3: "trente", 4: "quarante", 5: "cinquante", 6: "soixante"}


def _moins_de_cent(n: int) -> str:
    if n < 20:
        return _UNITES[n]
    d, u = divmod(n, 10)
    if d in (7, 9):                                   # 70-79 et 90-99 : soixante-dix, quatre-vingt-dix
        base = "soixante" if d == 7 else "quatre-vingt"
        liaison = " et " if (d == 7 and u == 1) else "-"
        return base + liaison + _UNITES[10 + u]
    if d == 8:
        return "quatre-vingts" if u == 0 else "quatre-vingt-" + _UNITES[u]
    if u == 0:
        return _DIZAINES[d]
    return _DIZAINES[d] + (" et un" if u == 1 else "-" + _UNITES[u])


def _moins_de_mille(n: int) -> str:
    c, r = divmod(n, 100)
    if c == 0:
        return _moins_de_cent(r)
    tete = "cent" if c == 1 else _UNITES[c] + " cent" + ("s" if r == 0 else "")
    return tete if r == 0 else f"{tete} {_moins_de_cent(r)}"


def en_lettres(n: int) -> str:
    """1 091 040 -> « un million quatre-vingt-onze mille quarante »."""
    if n == 0:
        return "zéro"
    morceaux = []
    millions, reste = divmod(n, 1_000_000)
    milliers, unites = divmod(reste, 1000)
    if millions:
        morceaux.append(f"{_moins_de_mille(millions)} million{'s' if millions > 1 else ''}")
    if milliers:
        texte = _moins_de_mille(milliers)
        if texte.endswith(("cents", "vingts")):       # « deux cent mille », « quatre-vingt mille »
            texte = texte[:-1]
        morceaux.append("mille" if milliers == 1 else f"{texte} mille")
    if unites:
        morceaux.append(_moins_de_mille(unites))
    return " ".join(morceaux)
