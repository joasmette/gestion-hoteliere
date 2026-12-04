# ADR 0005 : Montants en entiers (FCFA)

**Statut :** accepté

## Contexte
Le franc CFA n'a pas de subdivision en usage. Les nombres à virgule flottante (`float`) produisent des erreurs d'arrondi, inacceptables pour une caisse.

## Décision
Tous les montants sont des `integer` en base et des `int` en Python. Les montants dérivés (total d'un séjour, monnaie rendue, écart de caisse) sont calculés par la base dans des colonnes générées.

## Conséquences
- (+) Aucune erreur d'arrondi ; les comparaisons de caisse sont exactes.
- (−) Les devises (euro, dollar) demandées pour l'affichage du site nécessiteront une table de taux et une conversion au moment de l'encaissement, avec le montant en FCFA comme référence.
