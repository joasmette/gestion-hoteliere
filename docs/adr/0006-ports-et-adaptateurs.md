# ADR 0006 : Ports et adaptateurs, avec deux implémentations du stockage

**Statut :** accepté

## Contexte
Les règles métier (cycle de vie d'une chambre, départ refusé tant qu'il reste à payer, trop-perçu interdit) doivent être testables en quelques millisecondes, sans serveur de base de données. Les garanties de PostgreSQL doivent, elles, être testées sur un vrai serveur.

## Décision
- `hotel/domaine` contient les objets, les règles et les **ports** (`Protocol`) : `DepotChambres`, `DepotReservations`, `DepotCaisse`, `UniteDeTravail`.
- `hotel/application` contient les cas d'usage et ne connaît que les ports.
- Il existe deux adaptateurs : **PostgreSQL** (psycopg 3, une transaction par unité de travail) et **mémoire**, qui reproduit les mêmes garanties pour les tests unitaires.
- `hotel/composition.py` est le seul module qui assemble les implémentations concrètes.
- `tests/test_architecture.py` fait échouer les tests si une couche viole ces règles.

## Conséquences
- (+) 43 tests sans base de données, en moins d'une seconde, et 12 tests d'intégration sur PostgreSQL.
- (+) L'API pourrait être remplacée (interface de bureau, application mobile) sans toucher au métier.
- (−) L'adaptateur mémoire doit rester fidèle à la base. Les tests d'intégration servent de référence en cas de doute.
