"""Règles pures de l'assistant : découpage des documents et fusion des classements."""
import re
from typing import Iterable, Sequence

TAILLE_MAX = 1200          # caractères par extrait


def decouper_markdown(texte: str) -> list[tuple[str, str]]:
    """Découpe un document Markdown par titres. Renvoie des paires (section, texte).

    La section est le chemin des sous-titres (« Clôture » ou « Caisse > Clôture »), pour que
    chaque extrait reste compréhensible seul et que la citation soit précise. Le titre principal
    (niveau 1) est celui du document : il n'est pas répété dans chaque section.
    """
    morceaux, chemin, lignes = [], [], []

    def vider():
        corps = "\n".join(lignes).strip()
        if corps:
            section = " > ".join(chemin) or "Introduction"
            for i in range(0, len(corps), TAILLE_MAX):
                morceaux.append((section, corps[i:i + TAILLE_MAX].strip()))
        lignes.clear()

    for ligne in texte.splitlines():
        titre = re.match(r"^(#{1,4})\s+(.*)", ligne)
        if titre:
            vider()
            niveau = len(titre.group(1))
            if niveau > 1:
                chemin[:] = chemin[:niveau - 2] + [titre.group(2).strip()]
        else:
            lignes.append(ligne)
    vider()
    return morceaux


def fusion_rrf(classements: Iterable[Sequence[int]], n: int, k: int = 60) -> list[int]:
    """Reciprocal Rank Fusion : combine plusieurs classements sans comparer leurs scores."""
    scores: dict[int, float] = {}
    for classement in classements:
        for rang, ident in enumerate(classement):
            scores[ident] = scores.get(ident, 0.0) + 1.0 / (k + rang)
    return sorted(scores, key=lambda i: (-scores[i], i))[:n]
