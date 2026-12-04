# Architecture

## 1. Contexte et contraintes

Le système vise un établissement hôtelier en Afrique centrale. Ses contraintes sont celles du terrain :

| Contrainte | Conséquence |
|---|---|
| Connexion Internet irrégulière | Serveur PostgreSQL **local**, sur le réseau de l'hôtel. Aucune dépendance à un service en ligne. |
| Plusieurs postes simultanés (réception, bar, restaurant, site) | Règles critiques garanties par la base, y compris sous concurrence ([ADR 0001](adr/0001-postgresql-garant-des-regles.md)). |
| Pertes de recettes à éviter | Reçus numérotés sans trou, paiements immuables, clôture de caisse avec écart calculé ([ADR 0003](adr/0003-numerotation-des-recus.md), [ADR 0004](adr/0004-paiements-immuables-et-audit.md)). |
| Personnel peu formé à l'informatique | Messages d'erreur métier en français ; assistant qui répond sur les procédures, avec sources ([ADR 0007](adr/0007-rag-dans-postgresql.md)). |
| Propriétaire souvent absent | Serveur MCP en lecture seule : il interroge l'hôtel en langage naturel ([ADR 0008](adr/0008-serveur-mcp-lecture-seule.md)). |

```mermaid
flowchart LR
    R([Réception]) --> API
    B([Bar / restaurant]) --> API
    D([Propriétaire]) --> C[Client MCP<br>assistant d'IA]
    C -->|MCP stdio · lecture seule| M
    subgraph Serveur local de l'hôtel
      API[API FastAPI] --> PG[(PostgreSQL 16<br>gestion + procédures)]
      M[Serveur MCP] -->|READ ONLY| PG
      API --> O[Ollama<br>bge-m3 · qwen2.5]
      M --> O
    end
```

## 2. Couches

```mermaid
flowchart TB
    subgraph Interfaces
      API[api/app.py · FastAPI]
      MCP[mcp/serveur.py · MCP]
    end
    COMP[composition.py]
    subgraph Application
      SR[ServiceReservations]
      SC[ServiceCaisse]
      SD[ServiceDirection]
      SP[ServiceProcedures · RAG]
    end
    subgraph Domaine
      M[modeles · regles · procedures · erreurs]
      P[ports : dépôts, UniteDeTravail,<br>ModeleEmbedding, ModeleLangage]
    end
    subgraph Adaptateurs
      PGA[postgres/unite.py · psycopg 3]
      MEM[memoire/unite.py · tests]
      OL[ollama.py]
    end
    API --> SR & SC & SP
    MCP --> SD & SP
    COMP --> API & MCP & PGA & OL
    SR & SC & SD & SP --> M & P
    PGA & MEM & OL -.implémentent.-> P
```

Les dépendances vont toujours vers le domaine, et `tests/test_architecture.py` le vérifie automatiquement.

| Couche | Ce qu'elle contient | Ce qu'elle ne connaît pas |
|---|---|---|
| Domaine | Objets, règles pures (séjour, paiement, cycle de vie d'une chambre, montant en lettres), contrats | Python standard uniquement |
| Application | Cas d'usage : réserver, accueillir, faire partir, encaisser, clôturer | PostgreSQL, HTTP |
| Adaptateurs | SQL, transactions, traduction des erreurs SQL en erreurs métier | HTTP |
| Interfaces | Routes HTTP, outils MCP, validation des entrées, mise en forme du reçu | SQL |

## 3. Modèle de données

```mermaid
erDiagram
    types_chambre ||--o{ chambres : "tarif"
    chambres ||--o{ reservations : "réservée par"
    clients ||--o{ reservations : "fait"
    reservations ||--o{ paiements : "réglée par"
    paiements ||--o| annulations : "annulé par"
    compteurs_recus ||..o{ paiements : "numérote"
    paiements }o..|| clotures_caisse : "contrôlés par"

    reservations {
        daterange sejour "[arrivée, départ["
        integer tarif_nuit "figé à la réservation"
        integer montant_total "GENERATED"
        enum statut
    }
    paiements {
        text numero_recu "REC-AAAA-NNNNN, trigger"
        integer montant
        enum mode
        integer somme_remise
        integer monnaie_rendue "GENERATED"
        text encaisse_par
    }
    clotures_caisse {
        integer attendu "calculé par la base"
        integer compte
        integer ecart "GENERATED"
    }
```

Le journal d'audit (`journal_audit`) reçoit chaque écriture sur les tables sensibles, avec son auteur.

| Garantie | Mécanisme PostgreSQL | Preuve |
|---|---|---|
| Pas de double réservation | `EXCLUDE USING gist (chambre WITH =, sejour WITH &&)` | 10 réservations simultanées : 1 réussite, 9 refus |
| Reçus consécutifs | Compteur verrouillé dans la transaction | 20 paiements simultanés : 20 numéros consécutifs |
| Monnaie exacte | `GENERATED ALWAYS AS (somme_remise - montant)` et `CHECK` | Test d'intégration |
| Pas de monnaie hors espèces | `CHECK (mode = 'especes' OR somme_remise = montant)` | Test d'intégration |
| Pas de retouche des encaissements | Déclencheur `BEFORE UPDATE OR DELETE` | Test d'intégration |
| Caisse fermée après clôture | Déclencheur `BEFORE INSERT` | Test d'intégration |
| Traçabilité | Déclencheur `AFTER` et `set_config('app.utilisateur')` | Test d'intégration |

## 4. Déroulement d'un encaissement

```mermaid
sequenceDiagram
    actor C as Caissier
    participant API
    participant S as ServiceCaisse
    participant U as UnitePostgres
    participant PG as PostgreSQL
    C->>API: POST /paiements (X-Utilisateur: bar1)
    API->>S: encaisser(...)
    S->>S: verifier_paiement (montant, mode, somme remise)
    S->>U: ouvrir la transaction
    U->>PG: BEGIN · set_config('app.utilisateur', 'bar1', true)
    S->>U: reservations.obtenir(id, verrouiller) · deja_paye
    S->>S: refuser un trop-perçu
    S->>U: caisse.encaisser(demande)
    U->>PG: INSERT INTO paiements ... RETURNING *
    Note over PG: déclencheurs : caisse ouverte ?<br>numéro de reçu · audit<br>colonne générée : monnaie
    S->>U: valider()
    U->>PG: COMMIT
    API-->>C: 201 + reçu (numéro, monnaie, reste à payer)
```

Si une étape échoue, la transaction est annulée en entier : pas de paiement à moitié enregistré, et pas de numéro de reçu consommé.

## 5. Déroulement d'une question à l'assistant (RAG)

```mermaid
sequenceDiagram
    actor U as Employé
    participant SP as ServiceProcedures
    participant PG as PostgreSQL
    participant O as Ollama
    U->>SP: « Quel est le délai d'annulation gratuite ? »
    SP->>PG: recherche texte intégral (français, sans accents)
    PG-->>SP: classement A
    SP->>PG: vecteurs des extraits
    SP->>O: embedding de la question
    SP->>SP: similarité cosinus → classement B · fusion RRF
    SP->>PG: 4 meilleurs extraits (document, section, texte)
    alt aucun extrait pertinent
        SP-->>U: « Je ne trouve pas… » (le modèle n'est pas appelé)
    else
        SP->>O: consignes + extraits numérotés
        O-->>SP: réponse avec citations [n]
        SP-->>U: réponse + sources
    end
```

Via MCP, le serveur s'arrête après la fusion : il renvoie les extraits sourcés, et c'est le modèle du client MCP qui rédige.

## 6. Évolutions prévues

| Besoin | Où l'ajouter |
|---|---|
| Comptes, mots de passe, rôles (réception, gérant, direction) | Couche interfaces (authentification) et rôles PostgreSQL distincts |
| Annulation d'un paiement avec accord du gérant | Nouveau cas d'usage sur la table `annulations`, déjà prête |
| Restaurant, bar, stock des boissons | Nouveaux ports et nouvelles tables, sur le même modèle que la caisse |
| Reçus et factures en PDF | Adaptateur de mise en forme, à côté de `recu_80mm.py` |
| Pool de connexions | `psycopg_pool` dans l'adaptateur PostgreSQL, sans changer les services |
