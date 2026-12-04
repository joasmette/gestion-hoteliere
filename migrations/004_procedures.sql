-- 004 · Base documentaire des procédures (pour l'assistant)
-- Recherche en texte intégral en français, insensible aux accents : « reception » trouve « réception »,
-- « réserver » trouve « réservations » (racinisation française).

CREATE EXTENSION IF NOT EXISTS unaccent;

CREATE TEXT SEARCH CONFIGURATION francais (COPY = french);
ALTER TEXT SEARCH CONFIGURATION francais
    ALTER MAPPING FOR hword, hword_part, word WITH unaccent, french_stem;

CREATE TABLE documents (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    titre      text NOT NULL UNIQUE,
    indexe_le  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE extraits (
    id                bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    document_id       bigint  NOT NULL REFERENCES documents (id) ON DELETE CASCADE,
    ordre             integer NOT NULL,
    section           text    NOT NULL,
    texte             text    NOT NULL,
    recherche         tsvector GENERATED ALWAYS AS (
                          setweight(to_tsvector('francais', section), 'A') ||
                          setweight(to_tsvector('francais', texte), 'B')) STORED,
    embedding         real[],                  -- vecteur du modèle d'embeddings, si disponible
    modele_embedding  text,
    UNIQUE (document_id, ordre)
);

CREATE INDEX extraits_recherche ON extraits USING gin (recherche);
