-- 002 · Journal d'audit
-- Chaque écriture sur les tables sensibles est tracée avec son auteur.
-- L'application déclare l'utilisateur au début de chaque transaction :
--     SELECT set_config('app.utilisateur', 'reception1', true);

CREATE TABLE journal_audit (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    table_nom    text NOT NULL,
    operation    text NOT NULL,
    donnees      jsonb NOT NULL,
    utilisateur  text NOT NULL,
    horodatage   timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX journal_audit_table ON journal_audit (table_nom, horodatage);

CREATE FUNCTION tracer() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO journal_audit (table_nom, operation, donnees, utilisateur)
    VALUES (TG_TABLE_NAME, TG_OP,
            to_jsonb(CASE WHEN TG_OP = 'DELETE' THEN OLD ELSE NEW END),
            coalesce(nullif(current_setting('app.utilisateur', true), ''), session_user));
    RETURN NULL;
END $$;

CREATE TRIGGER audit_chambres     AFTER INSERT OR UPDATE OR DELETE ON chambres
    FOR EACH ROW EXECUTE FUNCTION tracer();
CREATE TRIGGER audit_reservations AFTER INSERT OR UPDATE OR DELETE ON reservations
    FOR EACH ROW EXECUTE FUNCTION tracer();
CREATE TRIGGER audit_paiements    AFTER INSERT ON paiements
    FOR EACH ROW EXECUTE FUNCTION tracer();
CREATE TRIGGER audit_annulations  AFTER INSERT ON annulations
    FOR EACH ROW EXECUTE FUNCTION tracer();
CREATE TRIGGER audit_clotures     AFTER INSERT ON clotures_caisse
    FOR EACH ROW EXECUTE FUNCTION tracer();

-- Le journal lui-même ne se réécrit pas.
CREATE TRIGGER journal_immuable BEFORE UPDATE OR DELETE ON journal_audit
    FOR EACH ROW EXECUTE FUNCTION interdire_modification();
