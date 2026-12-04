# ADR 0002 : Zéro double réservation par contrainte d'exclusion

**Statut :** accepté

## Contexte
Vérifier « la chambre est-elle libre ? », puis insérer, laisse une fenêtre où deux postes voient la chambre libre et réservent tous les deux. C'est une *race condition*, et le cahier des charges exige « zéro double réservation ».

## Décision
Le séjour est stocké en `daterange` `[arrivée, départ[`, et une contrainte d'exclusion GiST interdit le chevauchement pour une même chambre :

```sql
EXCLUDE USING gist (chambre WITH =, sejour WITH &&) WHERE (statut <> 'annulee')
```

- La borne haute est exclue : un départ le 13 et une arrivée le 13 sont compatibles.
- Une réservation annulée libère automatiquement ses dates.
- L'extension `btree_gist` permet de combiner l'égalité sur le texte et le chevauchement de périodes.
- L'adaptateur traduit `ExclusionViolation` en `ChambreIndisponible`.

## Conséquences
- (+) Garantie absolue, vérifiée par un test où 10 postes réservent la même chambre au même instant : exactement 1 réussite et 9 refus.
- (+) Pas de verrou applicatif ni de file d'attente à gérer.
- (−) Spécifique à PostgreSQL. C'est assumé : la portabilité vers d'autres bases n'est pas un objectif.
