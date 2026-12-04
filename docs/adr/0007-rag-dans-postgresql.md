# ADR 0007 : Assistant des procédures (RAG) stocké dans PostgreSQL

**Statut :** accepté

## Contexte
Le personnel pose des questions répétitives : délai d'annulation, seuil d'écart de caisse, horaires… Les réponses existent dans les procédures internes, mais personne ne les relit. Il faut une réponse exacte, avec sa source, sur un serveur local, sans Internet. On ne veut pas non plus ajouter une base de données de plus à maintenir.

## Décision
- Les procédures sont écrites en Markdown, puis **découpées par section**. Chaque extrait garde son chemin de titres (« Clôture de la caisse »), ce qui rend la citation précise.
- Les extraits sont stockés **dans PostgreSQL**, avec deux index :
  - une **recherche en texte intégral en français** (`tsvector` en colonne générée, configuration `francais` = racinisation française + `unaccent`) : « reception » trouve « réception », « annuler » trouve « annulation » ;
  - un **embedding** (`real[]`, modèle `bge-m3` via Ollama), pour les questions formulées autrement que le texte.
- Les deux classements sont fusionnés par **Reciprocal Rank Fusion**.
- La réponse est rédigée par un **modèle local** (`qwen2.5:3b`), qui doit citer `[n]` et répondre « Je ne trouve pas… » quand l'information manque. S'il n'y a aucun extrait pertinent, le modèle n'est même pas appelé.
- Si Ollama est arrêté, la recherche en texte intégral continue de fonctionner : c'est le mode dégradé.

## Alternatives écartées
- **pgvector** : c'est la bonne solution pour des centaines de milliers d'extraits, mais il demande une extension à compiler ou à installer à part sous Windows. Pour quelques centaines d'extraits, le calcul de similarité en NumPy prend moins d'une milliseconde. Passer à pgvector ne changerait que l'adaptateur.
- **Une base vectorielle séparée** : ce serait un service de plus à installer, sauvegarder et surveiller, sans gain à cette échelle.

## Conséquences
- (+) Une seule base à sauvegarder pour la gestion et les documents.
- (+) L'assistant reste utile sans IA (recherche texte), et précis avec.
- (−) Les procédures doivent être tenues à jour en Markdown, puis réindexées (`python -m outils.indexer_procedures`).
