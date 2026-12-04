# Gestion hôtelière : PostgreSQL, assistant RAG et serveur MCP

**Présentation du projet :** [joasmette.github.io/gestion-hoteliere.html](https://joasmette.github.io/gestion-hoteliere.html) · **Auteur :** [Joas METTE](https://joasmette.github.io)

`55 tests automatisés` · `10 réservations simultanées : 1 acceptée, 9 refusées` · `20 reçus simultanés sans trou` · `100 % local`

Le cœur d'un logiciel de gestion d'hôtel, conçu pour un établissement où plusieurs postes travaillent en même temps, où chaque franc doit être tracé et où Internet n'est pas garanti :

- **réservations et caisse**, avec des règles garanties par **PostgreSQL** lui-même (zéro double réservation, reçus numérotés sans trou, paiements immuables, audit) ;
- **un assistant RAG** qui répond au personnel à partir des procédures internes, en citant la section, avec une recherche en texte intégral française et des embeddings stockés dans PostgreSQL, et un modèle local (Ollama) ;
- **un serveur MCP en lecture seule**, qui permet au propriétaire d'interroger son hôtel en langage naturel depuis un assistant d'IA.

Tout fonctionne sur un serveur local, sans service en ligne.

**Architecture :** [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · **Décisions :** [docs/adr/](docs/adr/)

> **Contexte.** Ce noyau a été développé dans le cadre de la réalisation du système de gestion du Yama Palace (Boali, République centrafricaine), cité avec l'accord de son propriétaire. Le code publié ici est générique : il ne contient ni les données, ni les tarifs, ni les paramètres de l'établissement. Les chambres et les procédures fournies sont fictives.

## Ce que le système garantit

| Règle | Comment | Vérifié par |
|---|---|---|
| Une chambre n'est jamais réservée deux fois sur les mêmes nuits | Contrainte d'exclusion GiST sur une période `daterange`, chambre verrouillée pendant la réservation | 10 réservations simultanées : 1 acceptée, 9 refusées |
| Chaque paiement a un reçu numéroté, sans trou ni doublon | Compteur annuel verrouillé dans la transaction | 20 paiements simultanés : 20 numéros consécutifs |
| La monnaie rendue est toujours juste | Colonne calculée par la base ; monnaie interdite hors espèces | Tests d'intégration |
| Un encaissement ne se modifie ni ne s'efface | Déclencheurs ; correction par une annulation séparée | Tests d'intégration |
| La clôture de caisse ne se triche pas | Montant attendu calculé par la base, caisse fermée ensuite | Tests d'intégration |
| Chaque écriture a un auteur | Journal d'audit alimenté par déclencheurs | Tests d'intégration |
| L'assistant ne répond qu'à partir des procédures, avec la source | RAG : recherche hybride, consignes strictes, refus si rien de pertinent | Tests unitaires |
| L'IA ne peut rien modifier via MCP | Outils de consultation uniquement et transactions `READ ONLY` | Test d'intégration : écriture refusée par PostgreSQL |

## L'assistant des procédures (RAG)

Les procédures internes (`procedures/*.md` : réception, caisse, ménage, règlement) sont découpées par section et indexées dans PostgreSQL :

- **texte intégral en français** : racinisation française et suppression des accents (« reception identite » trouve « réception… pièce d'identité ») ;
- **embeddings** `bge-m3`, calculés par Ollama et stockés dans la même base ;
- **fusion des deux classements** (*Reciprocal Rank Fusion*), puis réponse du modèle local `qwen2.5:3b`, qui doit citer `[n]`.

```
POST /assistant/question   {"question": "Quel est le délai d'annulation gratuite ?"}
→ réponse attendue : « L'annulation est gratuite jusqu'à 48 heures avant la date d'arrivée [1]. »
  sources : [1] Procédures de la réception · Annulation
```

Si Ollama est arrêté, la recherche en texte intégral continue de fonctionner (mode dégradé).

## Le serveur MCP de la direction

Six outils, tous en lecture seule : `occupation`, `chambres`, `caisse_du_jour`, `ecarts_de_caisse`, `arrivees_et_departs`, `consulter_procedures`.

Exemples de questions du propriétaire à son assistant :
- « Quel est le taux d'occupation aujourd'hui ? »
- « Y a-t-il eu des écarts de caisse cette semaine ? »
- « Que dit la procédure quand l'écart dépasse le seuil ? »

Configuration pour Claude Desktop (`claude_desktop_config.json`) ou tout autre client MCP :

```json
{
  "mcpServers": {
    "hotel": {
      "command": "C:\\chemin\\vers\\gestion-hoteliere\\.venv\\Scripts\\python.exe",
      "args": ["-m", "hotel.composition", "mcp"],
      "cwd": "C:\\chemin\\vers\\gestion-hoteliere"
    }
  }
}
```

Avec un client hébergé, les résultats des outils sont transmis au fournisseur du modèle. Pour une confidentialité totale, utilisez un client MCP relié à un modèle local (voir [ADR 0008](docs/adr/0008-serveur-mcp-lecture-seule.md)).

## Architecture

```
interfaces : API (FastAPI) · serveur MCP
      → application : réservations · caisse · direction · procédures (RAG)
            → domaine : objets, règles pures, ports
      adaptateurs : PostgreSQL (psycopg 3) · mémoire (tests) · Ollama
```

- Le **domaine** ne dépend que de la bibliothèque standard.
- L'**application** ne connaît ni PostgreSQL, ni HTTP, ni MCP, ni Ollama.
- La **composition** (`hotel/composition.py`) est le seul endroit où l'on assemble les implémentations.
- `tests/test_architecture.py` fait échouer les tests si une couche viole ces règles.

| ADR | Décision |
|---|---|
| [0001](docs/adr/0001-postgresql-garant-des-regles.md) | PostgreSQL garantit les règles critiques |
| [0002](docs/adr/0002-contrainte-exclusion-reservations.md) | Zéro double réservation par contrainte d'exclusion |
| [0003](docs/adr/0003-numerotation-des-recus.md) | Numérotation des reçus sans trou ni doublon |
| [0004](docs/adr/0004-paiements-immuables-et-audit.md) | Paiements immuables et journal d'audit |
| [0005](docs/adr/0005-montants-en-entiers.md) | Montants en entiers (FCFA) |
| [0006](docs/adr/0006-ports-et-adaptateurs.md) | Ports et adaptateurs, deux implémentations du stockage |
| [0007](docs/adr/0007-rag-dans-postgresql.md) | Assistant RAG stocké dans PostgreSQL |
| [0008](docs/adr/0008-serveur-mcp-lecture-seule.md) | Serveur MCP en lecture seule |

## Installation (Windows)

Il faut Python 3.10+, PostgreSQL 16 ou plus récent, et Ollama pour l'assistant (facultatif).

1. Installez PostgreSQL depuis [postgresql.org/download/windows](https://www.postgresql.org/download/windows/) et notez le mot de passe de l'utilisateur `postgres`.
2. Créez la base, dans « SQL Shell (psql) » ou pgAdmin : `CREATE DATABASE hotel;`
3. Pour l'assistant, installez [Ollama](https://ollama.com), puis lancez `ollama pull qwen2.5:3b` et `ollama pull bge-m3`.
4. Dans le dossier du projet :
   ```bash
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   copy .env.exemple .env                 # puis mettez votre mot de passe dans .env
   python -m outils.migrer                # tables, contraintes, déclencheurs, vues, recherche
   python -m outils.donnees_demo          # 12 chambres fictives
   python -m outils.indexer_procedures    # procédures (ajouter --sans-ia sans Ollama)
   uvicorn hotel.composition:app
   ```
5. Ouvrez **http://localhost:8000/docs** : l'API est documentée et testable depuis le navigateur. Renseignez l'en-tête `X-Utilisateur` (par exemple `reception1`).

Sous Linux ou macOS, `docker compose up -d` fournit un PostgreSQL prêt à l'emploi.

## API

| Méthode | Route | Rôle |
|---|---|---|
| GET | `/chambres?statut=libre` | Planning des chambres |
| POST | `/reservations` | Réserver (409 si la chambre est déjà prise) |
| POST | `/reservations/{id}/arrivee` | Accueillir le client (chambre propre exigée) |
| POST | `/reservations/{id}/depart` | Faire partir (refusé s'il reste à payer) |
| POST | `/reservations/{id}/annulation` | Annuler une réservation sans acompte |
| POST | `/chambres/{numero}/menage-termine` | Remettre la chambre en service |
| POST | `/paiements` | Encaisser : reçu, monnaie, reste à payer |
| GET | `/recus/{numero}` | Reçu au format 80 mm, montant en lettres |
| POST | `/caisse/cloture` | Clôturer sa caisse : attendu, compté, écart |
| GET | `/rapports/occupation?jour=` | Taux d'occupation |
| POST | `/assistant/question` | Question sur les procédures, réponse sourcée |

Exemple de reçu (`/recus/REC-2026-00001`) :

```
     HÔTEL DE DÉMONSTRATION
        REÇU DE PAIEMENT
         REC-2026-00001
        04/12/2026 01:31
--------------------------------
Acompte A101
--------------------------------
Montant                 20 000 F
Mode                     Espèces
Somme remise            25 000 F
Monnaie rendue           5 000 F
Reste à payer           55 000 F
--------------------------------
Reçu la somme de vingt mille
francs CFA.
Encaissé par          reception1
```

## Tests

```bash
python -m pytest -q
```

- **43 tests sans base de données** (règles, cas d'usage, RAG, serveur MCP, API, architecture), en moins d'une seconde.
- **12 tests d'intégration sur un vrai PostgreSQL** : concurrence, déclencheurs, recherche française, lecture seule. Pour les activer :
  ```bash
  set HOTEL_TEST_ADMIN_URL=postgresql://postgres:VOTRE_MOT_DE_PASSE@localhost:5432/postgres
  python -m pytest -q
  ```

Résultat attendu avec PostgreSQL : `55 passed`.

**Accès simultanés.** Des insertions concurrentes vérifiées par une contrainte d'exclusion peuvent s'attendre mutuellement : PostgreSQL détecte alors un interblocage (*deadlock*) au lieu du refus attendu. Le service verrouille donc la ligne de la chambre (`SELECT … FOR UPDATE`) avant d'insérer : les postes passent l'un après l'autre et reçoivent un refus clair. La contrainte reste la garantie finale.

## Limites de cette version

- **Pas d'authentification** : l'en-tête `X-Utilisateur` identifie l'employé pour l'audit. Les comptes et les rôles sont la prochaine étape.
- Le cas d'usage « annuler un paiement avec l'accord du gérant » n'est pas encore exposé (la table `annulations` est prête).
- Les dates d'arrivée et de départ ne sont pas contrôlées par rapport au jour courant.
- Une connexion par requête : un pool (`psycopg_pool`) s'ajouterait dans l'adaptateur.
- Le restaurant, le bar et le stock ne sont pas couverts ici.

## Structure

```
migrations/          001_schema · 002_audit · 003_vues · 004_procedures (.sql)
procedures/          procédures internes fictives (Markdown) indexées par l'assistant
hotel/
  domaine/           modeles · regles · procedures · erreurs · ports
  application/       reservations · caisse · direction · procedures
  adaptateurs/       postgres/ · memoire/ · ollama.py
  api/               app.py · recu_80mm.py
  mcp/               serveur.py
  composition.py     config.py
outils/              migrer · donnees_demo · indexer_procedures
tests/               unitaires/ · integration/ · test_architecture.py
docs/                ARCHITECTURE.md · adr/
```

---
Joas METTE · [joasmette.github.io](https://joasmette.github.io)
