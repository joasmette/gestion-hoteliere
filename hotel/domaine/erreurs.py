"""Erreurs métier : leur message est affichable tel quel au personnel."""


class ErreurMetier(Exception):
    pass


class Introuvable(ErreurMetier):
    pass


class ChambreIndisponible(ErreurMetier):
    pass


class SejourInvalide(ErreurMetier):
    pass


class PaiementInvalide(ErreurMetier):
    pass


class TransitionInterdite(ErreurMetier):
    pass


class OperationInterdite(ErreurMetier):
    pass


class CaisseCloturee(ErreurMetier):
    pass
