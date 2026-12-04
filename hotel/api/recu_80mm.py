"""Mise en forme d'un reçu pour imprimante thermique 80 mm (32 caractères par ligne)."""
from ..domaine.modeles import ModePaiement, Recu
from ..domaine.regles import en_lettres

LARGEUR = 32
MODES = {ModePaiement.ESPECES: "Espèces", ModePaiement.MOBILE_MONEY: "Mobile Money",
         ModePaiement.CARTE: "Carte", ModePaiement.VIREMENT: "Virement"}


def _f(n: int) -> str:
    return f"{n:,}".replace(",", " ") + " F"


def _ligne(gauche: str, droite: str) -> str:
    return gauche[: LARGEUR - len(droite) - 1].ljust(LARGEUR - len(droite)) + droite


def recu_texte(recu: Recu, etablissement: str = "HÔTEL DE DÉMONSTRATION") -> str:
    trait = "-" * LARGEUR
    lignes = [etablissement.center(LARGEUR), "REÇU DE PAIEMENT".center(LARGEUR),
              recu.numero.center(LARGEUR),
              recu.encaisse_le.strftime("%d/%m/%Y %H:%M").center(LARGEUR), trait,
              recu.objet[:LARGEUR], trait,
              _ligne("Montant", _f(recu.montant)),
              _ligne("Mode", MODES[recu.mode])]
    if recu.mode is ModePaiement.ESPECES:
        lignes += [_ligne("Somme remise", _f(recu.somme_remise)),
                   _ligne("Monnaie rendue", _f(recu.monnaie_rendue))]
    if recu.reste_a_payer is not None:
        lignes.append(_ligne("Reste à payer", "SOLDÉ" if recu.reste_a_payer == 0 else _f(recu.reste_a_payer)))
    lettres = f"Reçu la somme de {en_lettres(recu.montant)} francs CFA."
    lignes += [trait] + _couper(lettres) + [_ligne("Encaissé par", recu.encaisse_par[:16])]
    return "\n".join(lignes)


def _couper(texte: str) -> list[str]:
    lignes, courante = [], ""
    for mot in texte.split():
        if len(courante) + len(mot) + 1 > LARGEUR:
            lignes.append(courante)
            courante = mot
        else:
            courante = f"{courante} {mot}".strip()
    return lignes + [courante]
