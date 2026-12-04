"""Adaptateurs vers un serveur Ollama local (embeddings et génération). Rien ne sort de l'hôtel."""
import logging
import time
from typing import Sequence

import requests

from ..domaine.erreurs import ErreurMetier

log = logging.getLogger("hotel")


class OllamaIndisponible(ErreurMetier):
    pass


class _Client:
    def __init__(self, url: str, delai: int = 300):
        self.url, self.delai = url.rstrip("/"), delai

    def post(self, route: str, donnees: dict) -> dict:
        try:
            r = requests.post(f"{self.url}{route}", json=donnees, timeout=self.delai)
        except requests.ConnectionError as e:
            raise OllamaIndisponible("Ollama ne répond pas : lancez l'application Ollama.") from e
        if r.status_code == 404:
            raise OllamaIndisponible(f"Modèle absent : ollama pull {donnees.get('model')}")
        if r.status_code >= 400:
            raise OllamaIndisponible(f"Ollama a renvoyé l'erreur {r.status_code} : {r.text[:200]}")
        return r.json()


class EmbeddingOllama:
    """Vectorise par petits lots, avec une nouvelle tentative si le modèle est en cours de chargement."""

    def __init__(self, url: str, nom: str, taille_lot: int = 8, pauses: Sequence[float] = (3, 10)):
        self._client, self.nom, self._lot, self._pauses = _Client(url), nom, taille_lot, list(pauses)

    def _lot_avec_reessais(self, textes: list[str]) -> list[list[float]]:
        for i, pause in enumerate([0] + self._pauses):
            if pause:
                log.info("Ollama occupé, nouvel essai dans %s s", pause)
                time.sleep(pause)
            try:
                return self._client.post("/api/embed", {"model": self.nom, "input": textes})["embeddings"]
            except OllamaIndisponible:
                if i == len(self._pauses):
                    raise

    def vectoriser(self, textes: Sequence[str]) -> list[list[float]]:
        vecteurs: list[list[float]] = []
        for i in range(0, len(textes), self._lot):
            vecteurs += self._lot_avec_reessais(list(textes[i:i + self._lot]))
        return vecteurs


class LLMOllama:
    def __init__(self, url: str, nom: str, temperature: float = 0.1, contexte: int = 4096):
        self._client, self.nom = _Client(url), nom
        self._options = {"temperature": temperature, "num_ctx": contexte}

    def completer(self, messages: list[dict]) -> str:
        r = self._client.post("/api/chat", {"model": self.nom, "messages": messages,
                                            "stream": False, "options": self._options})
        return r["message"]["content"].strip()
