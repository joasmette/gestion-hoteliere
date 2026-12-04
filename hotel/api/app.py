"""API REST (FastAPI). Couche mince : elle traduit HTTP <-> services, sans logique métier.

Documentation interactive : http://localhost:8000/docs
"""
from datetime import date

from fastapi import FastAPI, Header, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field

from ..application.caisse import ServiceCaisse
from ..application.procedures import ServiceProcedures
from ..application.reservations import ServiceReservations
from ..domaine import erreurs
from ..domaine.modeles import ModePaiement, StatutChambre
from .recu_80mm import recu_texte

STATUTS_HTTP = {
    erreurs.Introuvable: 404,
    erreurs.ChambreIndisponible: 409,
    erreurs.CaisseCloturee: 409,
    erreurs.OperationInterdite: 409,
    erreurs.TransitionInterdite: 409,
    erreurs.SejourInvalide: 422,
    erreurs.PaiementInvalide: 422,
}


class NouvelleReservation(BaseModel):
    chambre: str = Field(examples=["A101"])
    client: str = Field(min_length=1, examples=["Client de démonstration"])
    telephone: str | None = None
    arrivee: date
    depart: date


class NouveauPaiement(BaseModel):
    objet: str = Field(min_length=1, examples=["Acompte chambre A101"])
    montant: int = Field(gt=0, examples=[20000])
    mode: ModePaiement
    somme_remise: int | None = Field(default=None, description="Espèces : somme donnée par le client")
    reservation_id: int | None = None


class Question(BaseModel):
    question: str = Field(min_length=3, examples=["Quel est le délai d'annulation gratuite ?"])


class Comptage(BaseModel):
    jour: date
    compte: int = Field(ge=0, description="Espèces réellement comptées dans la caisse")


def creer_app(reservations: ServiceReservations, caisse: ServiceCaisse,
              procedures: ServiceProcedures | None = None) -> FastAPI:
    app = FastAPI(title="Gestion hôtelière", version="1.0",
                  description="Réservations, caisse et contrôle, sur PostgreSQL.")

    @app.exception_handler(erreurs.ErreurMetier)
    async def erreur_metier(_: Request, e: erreurs.ErreurMetier):
        statut = next((s for t, s in STATUTS_HTTP.items() if isinstance(e, t)), 503)
        return JSONResponse(status_code=statut, content={"erreur": str(e)})

    # L'authentification réelle (comptes, mots de passe, rôles) est hors du périmètre de cette
    # version : l'en-tête X-Utilisateur identifie l'employé pour le journal d'audit.
    Utilisateur = Header(alias="X-Utilisateur", min_length=1)

    @app.get("/chambres", tags=["Réception"])
    def lister_chambres(statut: StatutChambre | None = None, utilisateur: str = Utilisateur):
        return reservations.chambres(utilisateur, statut)

    @app.post("/reservations", status_code=201, tags=["Réception"])
    def reserver(corps: NouvelleReservation, utilisateur: str = Utilisateur):
        r = reservations.reserver(utilisateur, corps.chambre, corps.client, corps.telephone,
                                  corps.arrivee, corps.depart)
        return {**r.__dict__, "nuits": r.nuits, "montant_total": r.montant_total}

    @app.post("/reservations/{id}/arrivee", tags=["Réception"])
    def arrivee(id: int, utilisateur: str = Utilisateur):
        return reservations.accueillir(utilisateur, id)

    @app.post("/reservations/{id}/depart", tags=["Réception"])
    def depart(id: int, utilisateur: str = Utilisateur):
        return reservations.faire_partir(utilisateur, id)

    @app.post("/reservations/{id}/annulation", tags=["Réception"])
    def annuler(id: int, utilisateur: str = Utilisateur):
        return reservations.annuler(utilisateur, id)

    @app.post("/chambres/{numero}/menage-termine", status_code=204, tags=["Ménage"])
    def menage(numero: str, utilisateur: str = Utilisateur):
        reservations.menage_termine(utilisateur, numero)

    @app.post("/paiements", status_code=201, tags=["Caisse"])
    def encaisser(corps: NouveauPaiement, utilisateur: str = Utilisateur):
        return caisse.encaisser(utilisateur, corps.objet, corps.montant, corps.mode,
                                corps.somme_remise, corps.reservation_id)

    @app.get("/recus/{numero}", response_class=PlainTextResponse, tags=["Caisse"])
    def recu(numero: str, utilisateur: str = Utilisateur):
        return recu_texte(caisse.recu(utilisateur, numero))

    @app.post("/caisse/cloture", status_code=201, tags=["Caisse"])
    def cloturer(corps: Comptage, utilisateur: str = Utilisateur):
        c = caisse.cloturer(utilisateur, corps.jour, corps.compte)
        return {**c.__dict__, "ecart": c.ecart}

    @app.get("/rapports/occupation", tags=["Direction"])
    def occupation(jour: date, utilisateur: str = Utilisateur):
        o = reservations.occupation(utilisateur, jour)
        return {**o.__dict__, "taux": o.taux}

    if procedures is not None:
        @app.post("/assistant/question", tags=["Assistant"])
        def demander(corps: Question, utilisateur: str = Utilisateur):
            """Réponse tirée des procédures internes, avec ses sources (RAG)."""
            r = procedures.repondre(utilisateur, corps.question)
            return {"question": r.question, "reponse": r.texte,
                    "sources": [{"numero": i, "document": e.document, "section": e.section,
                                 "texte": e.texte} for i, e in enumerate(r.extraits, start=1)]}

    return app
