"""Doublures de test : implémentent les ports du domaine sans Ollama."""
import hashlib
import re


class FauxEmbedding:
    """Sac de mots haché : deux textes qui partagent des mots ont des vecteurs proches."""
    nom = "faux-embedding"

    def vectoriser(self, textes):
        vecteurs = []
        for t in textes:
            v = [0.0] * 64
            for mot in re.findall(r"\w{3,}", t.lower()):
                v[int(hashlib.md5(mot[:5].encode()).hexdigest(), 16) % 64] += 1
            vecteurs.append(v)
        return vecteurs


class FauxLLM:
    """Renvoie une réponse prévue à l'avance et garde les messages reçus pour inspection."""
    nom = "faux-llm"

    def __init__(self, reponse="Réponse [1]."):
        self.reponse, self.messages_recus = reponse, []

    def completer(self, messages):
        self.messages_recus.append(messages)
        return self.reponse
