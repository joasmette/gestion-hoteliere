"""Assistant des procédures (RAG) : retrouver les bons passages, puis répondre en les citant."""
import logging

import numpy as np

from ..domaine.erreurs import ErreurMetier
from ..domaine.modeles import Extrait, ReponseAssistant
from ..domaine.ports import FabriqueUnite, ModeleEmbedding, ModeleLangage
from ..domaine.procedures import decouper_markdown, fusion_rrf

log = logging.getLogger("hotel")

REPONSE_INCONNUE = "Je ne trouve pas cette information dans les procédures de l'hôtel."

CONSIGNES = f"""Tu es l'assistant interne d'un hôtel. Tu réponds au personnel et à la direction.
Règles strictes :
- Réponds uniquement à partir des extraits fournis, jamais de mémoire.
- Après chaque information, indique l'extrait utilisé entre crochets, par exemple [2].
- Recopie les montants, délais et seuils exactement comme dans l'extrait.
- Si les extraits ne contiennent pas la réponse, réponds exactement : « {REPONSE_INCONNUE} »
- Réponds en français, en quatre phrases au maximum."""


class ServiceProcedures:
    def __init__(self, ouvrir: FabriqueUnite, embedding: ModeleEmbedding | None = None,
                 llm: ModeleLangage | None = None, nb_extraits: int = 4):
        self._ouvrir, self._emb, self._llm, self._n = ouvrir, embedding, llm, nb_extraits

    # --- Indexation ---------------------------------------------------------------
    def indexer(self, utilisateur: str, titre: str, markdown: str) -> int:
        """Remplace le document s'il existe déjà. Renvoie le nombre d'extraits."""
        extraits = decouper_markdown(markdown)
        vecteurs = None
        if self._emb is not None:
            vecteurs = self._emb.vectoriser([f"{s}\n{t}" for s, t in extraits])
        with self._ouvrir(utilisateur) as uow:
            uow.procedures.remplacer_document(titre, extraits, vecteurs,
                                              self._emb.nom if self._emb else None)
            uow.valider()
        return len(extraits)

    # --- Recherche hybride ---------------------------------------------------------
    def rechercher(self, utilisateur: str, question: str) -> list[Extrait]:
        with self._ouvrir(utilisateur) as uow:
            classements = [uow.procedures.recherche_texte(question, self._n * 5)]
            if self._emb is not None:
                ids, vecteurs = uow.procedures.vecteurs(self._emb.nom)
                if ids:
                    try:
                        classements.append(self._classement_semantique(question, ids, vecteurs))
                    except ErreurMetier as e:          # Ollama arrêté : on garde le texte intégral
                        log.warning("Recherche sémantique indisponible (%s)", e)
            meilleurs = fusion_rrf(classements, self._n)
            return uow.procedures.extraits(meilleurs)

    def _classement_semantique(self, question, ids, vecteurs) -> list[int]:
        m = np.asarray(vecteurs, dtype=np.float32)
        m /= np.clip(np.linalg.norm(m, axis=1, keepdims=True), 1e-9, None)
        q = np.asarray(self._emb.vectoriser([question])[0], dtype=np.float32)
        q /= max(float(np.linalg.norm(q)), 1e-9)
        ordre = np.argsort(m @ q)[::-1][: self._n * 5]
        return [ids[i] for i in ordre]

    # --- Réponse ------------------------------------------------------------------
    def repondre(self, utilisateur: str, question: str) -> ReponseAssistant:
        extraits = self.rechercher(utilisateur, question)
        if not extraits:
            return ReponseAssistant(question, REPONSE_INCONNUE, [])
        if self._llm is None:                       # mode recherche seule
            return ReponseAssistant(question, None, extraits)
        contexte = "\n\n".join(f"[{i}] ({e.document} · {e.section})\n{e.texte}"
                               for i, e in enumerate(extraits, start=1))
        texte = self._llm.completer([
            {"role": "system", "content": CONSIGNES},
            {"role": "user", "content": f"Extraits :\n\n{contexte}\n\nQuestion : {question}"}])
        return ReponseAssistant(question, texte, extraits)
