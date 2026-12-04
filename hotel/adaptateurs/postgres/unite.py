"""Adaptateur PostgreSQL (psycopg 3) : une unité de travail = une transaction."""
import re
from contextlib import contextmanager
from datetime import date

import psycopg
from psycopg import errors
from psycopg.rows import dict_row
from psycopg.types.range import DateRange

from ...domaine.erreurs import (CaisseCloturee, ChambreIndisponible, ErreurMetier, Introuvable,
                                OperationInterdite, PaiementInvalide)
from ...domaine.modeles import (Chambre, Cloture, DemandePaiement, Extrait, LigneCaisse, ModePaiement,
                                Mouvement, Occupation, Recu, Reservation, StatutChambre,
                                StatutReservation)


@contextmanager
def traduire_erreurs():
    """Les règles vérifiées par la base remontent en erreurs métier lisibles."""
    try:
        yield
    except errors.ExclusionViolation as e:
        raise ChambreIndisponible("La chambre est déjà réservée sur tout ou partie de ces dates.") from e
    except errors.UniqueViolation as e:
        if "clotures_caisse" in str(e):
            raise CaisseCloturee("Cette caisse est déjà clôturée pour ce jour.") from e
        raise
    except errors.CheckViolation as e:
        raise PaiementInvalide(f"Donnée refusée par la base : {e.diag.constraint_name}.") from e
    except psycopg.Error as e:
        code = getattr(e, "sqlstate", None)
        if code == "HT001":
            raise CaisseCloturee(e.diag.message_primary) from e
        if code == "HT002":
            raise OperationInterdite(e.diag.message_primary) from e
        raise


def _reservation(l: dict) -> Reservation:
    return Reservation(id=l["id"], chambre=l["chambre"], client=l["client"],
                       arrivee=l["sejour"].lower, depart=l["sejour"].upper,
                       tarif_nuit=l["tarif_nuit"], statut=StatutReservation(l["statut"]))


def _recu(l: dict) -> Recu:
    return Recu(numero=l["numero_recu"], objet=l["objet"], montant=l["montant"],
                mode=ModePaiement(l["mode"]), somme_remise=l["somme_remise"],
                monnaie_rendue=l["monnaie_rendue"], encaisse_par=l["encaisse_par"],
                encaisse_le=l["encaisse_le"], reservation_id=l["reservation_id"])


class ChambresPostgres:
    def __init__(self, conn: psycopg.Connection):
        self._c = conn

    def lister(self, statut: StatutChambre | None = None) -> list[Chambre]:
        lignes = self._c.execute("""
            SELECT c.numero, c.type, t.tarif_nuit, c.statut::text AS statut
            FROM chambres c JOIN types_chambre t ON t.code = c.type
            WHERE %(s)s::statut_chambre IS NULL OR c.statut = %(s)s::statut_chambre
            ORDER BY c.numero""", {"s": statut.value if statut else None}).fetchall()
        return [Chambre(l["numero"], l["type"], l["tarif_nuit"], StatutChambre(l["statut"]))
                for l in lignes]

    def obtenir(self, numero: str, verrouiller: bool = False) -> Chambre:
        l = self._c.execute(f"""
            SELECT c.numero, c.type, t.tarif_nuit, c.statut::text AS statut
            FROM chambres c JOIN types_chambre t ON t.code = c.type
            WHERE c.numero = %s {'FOR UPDATE OF c' if verrouiller else ''}""", [numero]).fetchone()
        if l is None:
            raise Introuvable(f"Chambre {numero} inconnue.")
        return Chambre(l["numero"], l["type"], l["tarif_nuit"], StatutChambre(l["statut"]))

    def enregistrer_statut(self, chambre: Chambre) -> None:
        self._c.execute("UPDATE chambres SET statut = %s WHERE numero = %s",
                        [chambre.statut.value, chambre.numero])


class ReservationsPostgres:
    def __init__(self, conn: psycopg.Connection):
        self._c = conn

    def creer(self, chambre, client, telephone, arrivee, depart, tarif_nuit, cree_par) -> Reservation:
        client_id = self._c.execute(
            "INSERT INTO clients (nom, telephone) VALUES (%s, %s) RETURNING id",
            [client.strip(), telephone]).fetchone()["id"]
        with traduire_erreurs(), self._c.transaction():    # point de sauvegarde
            l = self._c.execute("""
                INSERT INTO reservations (chambre, client_id, sejour, tarif_nuit, cree_par)
                VALUES (%s, %s, %s, %s, %s)
                RETURNING id""", [chambre, client_id, DateRange(arrivee, depart), tarif_nuit,
                                  cree_par]).fetchone()
        return Reservation(l["id"], chambre, client.strip(), arrivee, depart, tarif_nuit)

    def obtenir(self, id: int, verrouiller: bool = False) -> Reservation:
        l = self._c.execute(f"""
            SELECT r.id, r.chambre, cl.nom AS client, r.sejour, r.tarif_nuit, r.statut::text AS statut
            FROM reservations r JOIN clients cl ON cl.id = r.client_id
            WHERE r.id = %s {'FOR UPDATE OF r' if verrouiller else ''}""", [id]).fetchone()
        if l is None:
            raise Introuvable(f"Réservation {id} inconnue.")
        return _reservation(l)

    def changer_statut(self, id: int, statut: StatutReservation) -> None:
        self._c.execute("UPDATE reservations SET statut = %s WHERE id = %s", [statut.value, id])

    def deja_paye(self, id: int) -> int:
        return self._c.execute("SELECT deja_paye FROM soldes_reservations WHERE id = %s",
                               [id]).fetchone()["deja_paye"]

    def occupation(self, jour: date) -> Occupation:
        l = self._c.execute("SELECT chambres, occupees FROM occupation(%s)", [jour]).fetchone()
        return Occupation(jour, l["chambres"], l["occupees"])


class CaissePostgres:
    def __init__(self, conn: psycopg.Connection):
        self._c = conn

    def encaisser(self, d: DemandePaiement) -> Recu:
        with traduire_erreurs():
            l = self._c.execute("""
                INSERT INTO paiements (reservation_id, objet, montant, mode, somme_remise, encaisse_par)
                VALUES (%s, %s, %s, %s, %s, %s)
                RETURNING *""", [d.reservation_id, d.objet, d.montant, d.mode.value,
                                 d.somme_remise, d.encaisse_par]).fetchone()
        return _recu(l)

    def obtenir_recu(self, numero: str) -> Recu:
        l = self._c.execute("SELECT * FROM paiements WHERE numero_recu = %s", [numero]).fetchone()
        if l is None:
            raise Introuvable(f"Reçu {numero} introuvable.")
        recu = _recu(l)
        if recu.reservation_id is not None:
            recu.reste_a_payer = self._c.execute(
                "SELECT reste_a_payer FROM soldes_reservations WHERE id = %s",
                [recu.reservation_id]).fetchone()["reste_a_payer"]
        return recu

    def cloturer(self, employe: str, jour: date, compte: int) -> Cloture:
        # L'attendu est calculé ici, dans la même transaction : l'employé ne peut pas le choisir.
        with traduire_erreurs():
            l = self._c.execute("""
                INSERT INTO clotures_caisse (employe, jour, attendu, compte)
                SELECT %(e)s, %(j)s, coalesce(sum(total), 0), %(c)s
                FROM caisse_par_jour
                WHERE employe = %(e)s AND jour = %(j)s AND mode = 'especes'
                RETURNING employe, jour, attendu, compte""",
                {"e": employe, "j": jour, "c": compte}).fetchone()
        return Cloture(l["employe"], l["jour"], l["attendu"], l["compte"])


class RapportsPostgres:
    def __init__(self, conn: psycopg.Connection):
        self._c = conn

    def caisse_du_jour(self, jour: date) -> list[LigneCaisse]:
        return [LigneCaisse(l["employe"], ModePaiement(l["mode"]), l["nombre"], l["total"])
                for l in self._c.execute("""
                    SELECT employe, mode::text AS mode, nombre, total FROM caisse_par_jour
                    WHERE jour = %s ORDER BY employe, mode""", [jour])]

    def clotures(self, depuis: date) -> list[Cloture]:
        return [Cloture(l["employe"], l["jour"], l["attendu"], l["compte"])
                for l in self._c.execute("""
                    SELECT employe, jour, attendu, compte FROM clotures_caisse
                    WHERE jour >= %s ORDER BY jour DESC, employe""", [depuis])]

    def mouvements(self, jour: date) -> list[Mouvement]:
        return [Mouvement(l["id"], l["chambre"], l["client"], l["type"], StatutReservation(l["statut"]))
                for l in self._c.execute("""
                    SELECT r.id, r.chambre, cl.nom AS client, r.statut::text AS statut,
                           CASE WHEN lower(r.sejour) = %(j)s THEN 'arrivée' ELSE 'départ' END AS type
                    FROM reservations r JOIN clients cl ON cl.id = r.client_id
                    WHERE r.statut <> 'annulee'
                      AND (lower(r.sejour) = %(j)s OR upper(r.sejour) = %(j)s)
                    ORDER BY type, r.chambre""", {"j": jour})]


class ProceduresPostgres:
    def __init__(self, conn: psycopg.Connection):
        self._c = conn

    def remplacer_document(self, titre, extraits, vecteurs, modele) -> int:
        self._c.execute("DELETE FROM documents WHERE titre = %s", [titre])   # cascade sur extraits
        doc_id = self._c.execute("INSERT INTO documents (titre) VALUES (%s) RETURNING id",
                                 [titre]).fetchone()["id"]
        lignes = [(doc_id, i, section, texte, vecteurs[i] if vecteurs else None, modele)
                  for i, (section, texte) in enumerate(extraits)]
        self._c.cursor().executemany("""
            INSERT INTO extraits (document_id, ordre, section, texte, embedding, modele_embedding)
            VALUES (%s, %s, %s, %s, %s, %s)""", lignes)
        return doc_id

    def recherche_texte(self, question: str, n: int) -> list[int]:
        # Les mots de la question sont reliés par « or » : un extrait qui en contient un seul
        # est candidat, et ts_rank_cd classe en tête ceux qui en contiennent le plus.
        mots = re.findall(r"\w+", question)
        if not mots:
            return []
        return [l["id"] for l in self._c.execute("""
            SELECT e.id FROM extraits e, websearch_to_tsquery('francais', %(q)s) AS q
            WHERE e.recherche @@ q
            ORDER BY ts_rank_cd(e.recherche, q) DESC, e.id
            LIMIT %(n)s""", {"q": " or ".join(mots), "n": n})]

    def vecteurs(self, modele: str):
        lignes = self._c.execute("""
            SELECT id, embedding FROM extraits
            WHERE modele_embedding = %s AND embedding IS NOT NULL ORDER BY id""", [modele]).fetchall()
        return [l["id"] for l in lignes], [l["embedding"] for l in lignes]

    def extraits(self, ids) -> list[Extrait]:
        if not ids:
            return []
        par_id = {l["id"]: Extrait(l["id"], l["titre"], l["section"], l["texte"])
                  for l in self._c.execute("""
                      SELECT e.id, d.titre, e.section, e.texte
                      FROM extraits e JOIN documents d ON d.id = e.document_id
                      WHERE e.id = ANY(%s)""", [list(ids)])}
        return [par_id[i] for i in ids if i in par_id]


class UnitePostgres:
    """Une transaction. En lecture seule, PostgreSQL refuse toute écriture (garantie côté base)."""

    def __init__(self, url: str, utilisateur: str, lecture_seule: bool = False):
        self._url, self._utilisateur, self._lecture_seule = url, utilisateur, lecture_seule
        self._conn: psycopg.Connection | None = None

    def __enter__(self) -> "UnitePostgres":
        try:
            self._conn = psycopg.connect(self._url, row_factory=dict_row)
        except psycopg.OperationalError as e:
            raise ErreurMetier("Base de données injoignable. Vérifiez que PostgreSQL est démarré "
                               "et que DATABASE_URL est correct.") from e
        if self._lecture_seule:
            self._conn.execute("SET TRANSACTION READ ONLY")
        # Auteur des écritures, lu par le journal d'audit ; limité à cette transaction
        self._conn.execute("SELECT set_config('app.utilisateur', %s, true)", [self._utilisateur])
        self.chambres = ChambresPostgres(self._conn)
        self.reservations = ReservationsPostgres(self._conn)
        self.caisse = CaissePostgres(self._conn)
        self.rapports = RapportsPostgres(self._conn)
        self.procedures = ProceduresPostgres(self._conn)
        return self

    def valider(self) -> None:
        with traduire_erreurs():
            self._conn.commit()

    def __exit__(self, *exc) -> None:
        if self._conn is not None:
            self._conn.rollback()           # sans effet si valider() a déjà eu lieu
            self._conn.close()
