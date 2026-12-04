# ADR 0008 : Serveur MCP en lecture seule pour la direction

**Statut :** accepté

## Contexte
Le propriétaire est souvent absent. Il veut poser des questions en langage naturel (« quel est l'écart de caisse d'hier ? », « combien de chambres sont occupées ? ») depuis un assistant d'IA. Le *Model Context Protocol* (MCP) est le standard qui permet à un assistant d'appeler des outils. Donner à un modèle de langage un accès à la base de gestion crée cependant un risque : une instruction mal comprise, ou malveillante, pourrait modifier des données.

## Décision
- Un serveur MCP (`hotel/mcp/serveur.py`, SDK officiel `mcp` v2, transport stdio) expose **six outils de consultation** : `occupation`, `chambres`, `caisse_du_jour`, `ecarts_de_caisse`, `arrivees_et_departs` et `consulter_procedures` (le RAG, côté recherche).
- **Aucun outil d'écriture** n'est exposé, et chaque outil porte l'annotation `readOnlyHint`.
- **Défense en profondeur :** la composition ouvre ces accès avec des transactions PostgreSQL `READ ONLY`. Même si un outil d'écriture était ajouté par erreur, la base refuserait l'écriture (prouvé par un test d'intégration).
- Les accès sont tracés sous l'utilisateur `direction-mcp`.
- Les erreurs sont renvoyées en français, et les paramètres sont bornés (`jours` entre 1 et 90).
- Pour la question sur les procédures, le serveur fournit les extraits sourcés. C'est le modèle du client MCP qui rédige la réponse : c'est le schéma RAG standard avec MCP.

## Conséquences
- (+) Le propriétaire interroge son hôtel sans formation particulière, sans risque pour les données.
- (−) Avec un client MCP hébergé (Claude Desktop, par exemple), les résultats des outils sont transmis au fournisseur du modèle. Pour une confidentialité totale, il faut utiliser un client MCP relié à un modèle local.
- (−) En production, le serveur se connecterait avec un rôle PostgreSQL limité à `SELECT`, en plus du mode `READ ONLY`.
