-- 003 · Vues et fonctions de lecture (rapports)

-- Paiements valides = non annulés
CREATE VIEW paiements_valides AS
SELECT p.*
FROM paiements p
WHERE NOT EXISTS (SELECT 1 FROM annulations a WHERE a.paiement_id = p.id);

-- Solde de chaque réservation
CREATE VIEW soldes_reservations AS
SELECT r.id,
       r.chambre,
       r.montant_total,
       coalesce(sum(p.montant), 0)::integer                   AS deja_paye,
       (r.montant_total - coalesce(sum(p.montant), 0))::integer AS reste_a_payer
FROM reservations r
LEFT JOIN paiements_valides p ON p.reservation_id = r.id
GROUP BY r.id;

-- Encaissements par employé, jour et mode de paiement
CREATE VIEW caisse_par_jour AS
SELECT encaisse_par AS employe,
       encaisse_le::date AS jour,
       mode,
       count(*)::integer AS nombre,
       sum(montant)::integer AS total
FROM paiements_valides
GROUP BY encaisse_par, encaisse_le::date, mode;

-- Taux d'occupation d'un jour donné
CREATE FUNCTION occupation(p_jour date)
RETURNS TABLE (chambres integer, occupees integer, taux numeric)
LANGUAGE sql STABLE AS $$
    SELECT c.total,
           o.occupees,
           round(100.0 * o.occupees / nullif(c.total, 0), 1)
    FROM (SELECT count(*)::integer AS total FROM chambres WHERE statut <> 'maintenance') c,
         (SELECT count(*)::integer AS occupees FROM reservations
          WHERE statut IN ('confirmee', 'en_cours') AND sejour @> p_jour) o
$$;
