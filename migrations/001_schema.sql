-- 001 · Schéma principal
-- Les règles qui protègent l'argent et le planning sont écrites ici, dans la base :
-- elles s'appliquent quel que soit le programme qui écrit (API, poste de réception, script).

CREATE EXTENSION IF NOT EXISTS btree_gist;   -- nécessaire à la contrainte d'exclusion (texte + période)

CREATE TYPE statut_chambre     AS ENUM ('libre', 'occupee', 'a_nettoyer', 'maintenance');
CREATE TYPE statut_reservation AS ENUM ('confirmee', 'en_cours', 'terminee', 'annulee');
CREATE TYPE mode_paiement      AS ENUM ('especes', 'mobile_money', 'carte', 'virement');

-- Catalogue ------------------------------------------------------------------------

CREATE TABLE types_chambre (
    code        text PRIMARY KEY,
    libelle     text    NOT NULL,
    tarif_nuit  integer NOT NULL CHECK (tarif_nuit > 0)          -- en FCFA, sans centimes
);

CREATE TABLE chambres (
    numero  text PRIMARY KEY,
    type    text NOT NULL REFERENCES types_chambre (code),
    statut  statut_chambre NOT NULL DEFAULT 'libre',
    note    text
);

CREATE TABLE clients (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nom        text NOT NULL CHECK (length(trim(nom)) > 0),
    telephone  text,
    cree_le    timestamptz NOT NULL DEFAULT now()
);

-- Réservations : zéro double réservation garanti par la base -------------------------

CREATE TABLE reservations (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    chambre        text      NOT NULL REFERENCES chambres (numero),
    client_id      bigint    NOT NULL REFERENCES clients (id),
    sejour         daterange NOT NULL,                       -- [arrivée, départ[
    tarif_nuit     integer   NOT NULL CHECK (tarif_nuit > 0), -- figé à la réservation
    montant_total  integer   GENERATED ALWAYS AS ((upper(sejour) - lower(sejour)) * tarif_nuit) STORED,
    statut         statut_reservation NOT NULL DEFAULT 'confirmee',
    cree_par       text      NOT NULL,
    cree_le        timestamptz NOT NULL DEFAULT now(),

    CONSTRAINT sejour_valide CHECK (
        NOT isempty(sejour) AND lower_inc(sejour) AND NOT upper_inc(sejour)
        AND NOT lower_inf(sejour) AND NOT upper_inf(sejour)),

    -- Deux réservations actives d'une même chambre ne peuvent pas se chevaucher.
    -- Le départ du 9 et l'arrivée du 9 ne se chevauchent pas : la borne haute est exclue.
    CONSTRAINT pas_de_double_reservation
        EXCLUDE USING gist (chambre WITH =, sejour WITH &&) WHERE (statut <> 'annulee')
);

CREATE INDEX reservations_client ON reservations (client_id);

-- Caisse : un reçu numéroté par paiement, sans trou ni doublon ------------------------

CREATE TABLE compteurs_recus (
    annee   integer PRIMARY KEY,
    dernier integer NOT NULL
);

CREATE TABLE paiements (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    numero_recu     text    NOT NULL UNIQUE,                 -- REC-2026-00058, attribué par trigger
    reservation_id  bigint  REFERENCES reservations (id),
    objet           text    NOT NULL CHECK (length(trim(objet)) > 0),
    montant         integer NOT NULL CHECK (montant > 0),
    mode            mode_paiement NOT NULL,
    somme_remise    integer NOT NULL,
    monnaie_rendue  integer GENERATED ALWAYS AS (somme_remise - montant) STORED,
    encaisse_par    text    NOT NULL,
    encaisse_le     timestamptz NOT NULL DEFAULT now(),

    CONSTRAINT remise_suffisante CHECK (somme_remise >= montant),
    -- La monnaie ne se rend qu'en espèces
    CONSTRAINT remise_exacte_hors_especes CHECK (mode = 'especes' OR somme_remise = montant)
);

CREATE INDEX paiements_reservation ON paiements (reservation_id);
CREATE INDEX paiements_caisse ON paiements (encaisse_par, encaisse_le);

-- Un paiement n'est jamais modifié ni supprimé : on l'annule par une écriture à part.
CREATE TABLE annulations (
    paiement_id   bigint PRIMARY KEY REFERENCES paiements (id),
    motif         text NOT NULL CHECK (length(trim(motif)) > 0),
    autorise_par  text NOT NULL,
    annule_le     timestamptz NOT NULL DEFAULT now()
);

-- Clôture de caisse : l'attendu est calculé par la base, l'écart aussi ---------------

CREATE TABLE clotures_caisse (
    employe     text    NOT NULL,
    jour        date    NOT NULL,
    attendu     integer NOT NULL,
    compte      integer NOT NULL CHECK (compte >= 0),
    ecart       integer GENERATED ALWAYS AS (compte - attendu) STORED,
    cloture_le  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (employe, jour)
);

-- Fonctions et déclencheurs -----------------------------------------------------------

-- Numéro de reçu : la ligne du compteur est verrouillée jusqu'à la fin de la transaction,
-- donc deux caisses simultanées obtiennent deux numéros consécutifs, et un paiement
-- annulé par ROLLBACK ne laisse pas de trou.
CREATE FUNCTION attribuer_numero_recu() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_annee integer := extract(year FROM NEW.encaisse_le)::integer;
    v_n     integer;
BEGIN
    INSERT INTO compteurs_recus AS c (annee, dernier) VALUES (v_annee, 1)
    ON CONFLICT (annee) DO UPDATE SET dernier = c.dernier + 1
    RETURNING dernier INTO v_n;
    NEW.numero_recu := format('REC-%s-%s', v_annee, lpad(v_n::text, 5, '0'));
    RETURN NEW;
END $$;

-- Une caisse clôturée n'accepte plus de paiement pour ce jour-là.
CREATE FUNCTION refuser_si_caisse_cloturee() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM clotures_caisse
               WHERE employe = NEW.encaisse_par AND jour = NEW.encaisse_le::date) THEN
        RAISE EXCEPTION 'La caisse de % est déjà clôturée pour le %',
              NEW.encaisse_par, NEW.encaisse_le::date
              USING ERRCODE = 'HT001';
    END IF;
    RETURN NEW;
END $$;

CREATE FUNCTION interdire_modification() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Les % ne se modifient pas et ne se suppriment pas : passer par une annulation',
          TG_TABLE_NAME USING ERRCODE = 'HT002';
END $$;

CREATE TRIGGER paiements_caisse_ouverte BEFORE INSERT ON paiements
    FOR EACH ROW EXECUTE FUNCTION refuser_si_caisse_cloturee();
CREATE TRIGGER paiements_numero BEFORE INSERT ON paiements
    FOR EACH ROW EXECUTE FUNCTION attribuer_numero_recu();
CREATE TRIGGER paiements_immuables BEFORE UPDATE OR DELETE ON paiements
    FOR EACH ROW EXECUTE FUNCTION interdire_modification();
CREATE TRIGGER clotures_immuables BEFORE UPDATE OR DELETE ON clotures_caisse
    FOR EACH ROW EXECUTE FUNCTION interdire_modification();
