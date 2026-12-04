# ADR 0001 : PostgreSQL garantit les règles qui protègent l'argent et le planning

**Statut :** accepté

## Contexte
Dans un hôtel, plusieurs postes écrivent en même temps : la réception, la caisse du bar, le site de réservation. Une règle vérifiée seulement dans le code de l'application peut être contournée par un autre programme, un script ou un accès direct à la base. Elle peut aussi tomber en défaut quand deux requêtes arrivent au même instant.

## Décision
Les règles critiques sont écrites **dans la base**, sous forme de contraintes, de colonnes générées et de déclencheurs :
- pas de double réservation (contrainte d'exclusion, ADR 0002) ;
- un reçu numéroté sans trou pour chaque paiement (ADR 0003) ;
- monnaie rendue calculée, jamais saisie (`GENERATED ALWAYS AS`) ;
- monnaie interdite hors espèces (`CHECK`) ;
- paiements et clôtures immuables, journal d'audit (ADR 0004) ;
- caisse clôturée fermée aux nouveaux paiements (déclencheur) ;
- montant attendu à la clôture calculé par la base, pas transmis par l'employé.

L'application vérifie aussi ces règles, pour donner un message clair avant l'écriture. La base reste l'arbitre final.

## Conséquences
- (+) Garanties valables quel que soit le programme qui écrit, y compris sous concurrence (prouvé par `tests/integration`).
- (+) Un contrôleur peut auditer les règles en lisant 3 fichiers SQL.
- (−) Une partie de la logique est en SQL et en PL/pgSQL : il faut maîtriser les deux langages. C'est assumé pour les règles financières, et seulement pour elles.
