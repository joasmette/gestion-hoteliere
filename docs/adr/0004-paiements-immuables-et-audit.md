# ADR 0004 : Paiements immuables et journal d'audit

**Statut :** accepté

## Contexte
L'objectif « contrôler chaque franc encaissé » suppose qu'un encaissement ne puisse pas être modifié ou effacé après coup, et que chaque action ait un auteur identifié.

## Décision
- Des déclencheurs interdisent `UPDATE` et `DELETE` sur `paiements`, `clotures_caisse` et `journal_audit`. Une erreur se corrige par une ligne dans `annulations`, avec un motif et l'auteur de l'autorisation.
- Un déclencheur `AFTER` copie chaque écriture sensible dans `journal_audit` (données en `jsonb`, auteur, horodatage).
- L'auteur est transmis par l'application au début de chaque transaction : `set_config('app.utilisateur', …, true)`. Il est limité à cette transaction, donc il ne fuit pas d'une requête à l'autre.

## Conséquences
- (+) L'historique est complet et ne se réécrit pas, même par l'application.
- (−) Un administrateur PostgreSQL peut toujours désactiver un déclencheur. En production, l'application se connecterait avec un rôle sans droit `ALTER` ni `TRUNCATE`, distinct du rôle propriétaire du schéma.
