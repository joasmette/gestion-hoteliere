# ADR 0003 : Numérotation des reçus sans trou ni doublon

**Statut :** accepté

## Contexte
Les reçus doivent se suivre (REC-2026-00001, 00002…) pour qu'un contrôleur repère un reçu manquant. Une `SEQUENCE` PostgreSQL ne convient pas : elle n'est pas transactionnelle, et un paiement annulé par `ROLLBACK` laisse un trou dans la numérotation.

## Décision
Une table `compteurs_recus (annee, dernier)` est incrémentée par un déclencheur `BEFORE INSERT` sur `paiements`, avec `INSERT … ON CONFLICT DO UPDATE … RETURNING`. La ligne de l'année reste verrouillée jusqu'à la fin de la transaction :
- deux caisses simultanées obtiennent deux numéros consécutifs ;
- si la transaction échoue, l'incrément est annulé avec elle : il n'y a pas de trou ;
- la numérotation repart à 1 chaque année.

## Conséquences
- (+) Vérifié par un test : 20 paiements simultanés donnent 20 numéros consécutifs.
- (−) Les encaissements sont sérialisés sur cette ligne pendant quelques millisecondes. Pour un hôtel (quelques paiements par minute), c'est sans effet. Pour des milliers de paiements par seconde, il faudrait un compteur par caisse.
