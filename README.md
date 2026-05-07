# Satisfaction — Système d'enquêtes de satisfaction client

Système autonome qui automatise l'envoi et le suivi des enquêtes de satisfaction
client à partir d'exports Odoo et de templates Google Forms.

> Conception complète : voir [`docs/conception.docx`](docs/conception.docx).

## Vue d'ensemble

```
Odoo (XLSX) ──► Ingestion ──► Auto-matching ──► Scheduler ──► Sender
                                                                  │
                                                                  ▼
                                                  E-mail (Resend)
                                                  + pixel tracking
                                                  + lien Google Form pré-rempli
                                                                  │
            ┌─────────────────────────────────────────────────────┤
            ▼                                                     ▼
  Pixel d'ouverture                              Apps Script (onFormSubmit)
  GET /track/{token}.png                         POST /webhook/{template_id}
            │                                                     │
            └────────────────► Dashboard chef de département ◄────┘
```

## Logique métier

Le système prend les exports Odoo (`BD_Client.xlsx`, `Base_Clients_RUN_SERVICES.xlsx`)
et détermine automatiquement, pour chaque client, quelle enquête envoyer :

| Type contrat Odoo                                       | Département     | Template Google Form                        | Cycle      |
|---------------------------------------------------------|-----------------|---------------------------------------------|------------|
| `***Webmastering` / `***Maintenance`                    | Hosting         | TPL_HOST                                    | Annuel     |
| Présence dans `Base_Clients_RUN_SERVICES.xlsx`          | Hosting / RUN   | TPL_RUN                                     | Annuel     |
| `***Community Management` / `***Accompagnement digital` | Marketing       | TPL_DIGI                                    | Annuel     |
| `***Référencement` / `webanalytics`                     | Marketing       | TPL_DIGI                                    | Annuel     |
| Projet sans contrat (livraison ponctuelle)              | Développement   | TPL_PROJ_FR / TPL_PROJ_EN (selon langue)    | One-shot   |
| `Contrat cadre`                                         | (mixte)         | (laissé aux contrats fils)                  | —          |

## Stack

- **Backend** : FastAPI 0.115 + SQLAlchemy 2 + Alembic + APScheduler + asyncpg
- **Database** : PostgreSQL 16
- **Email** : Resend (avec stub local pour le dev)
- **Frontend** : Vite + React 18 + TypeScript + Tailwind + shadcn/ui + Recharts
- **Auth** : JWT (cookies httpOnly + Authorization Bearer)
- **Deploy** : Docker Compose (dev) / Railway / Render (prod)

## Démarrage rapide

### Prérequis

- Docker & Docker Compose
- Node 20+ (pour le frontend en dev)
- Python 3.12+ (si dev backend hors Docker)

### Lancer en local (Docker)

```bash
cp .env.example .env
docker compose up --build
```

Une fois démarré :

- API : http://localhost:8000 (docs : `/docs`)
- Frontend : http://localhost:5173
- Postgres : `localhost:5432` (user `satisfaction` / password `satisfaction`)

Au premier démarrage, les migrations Alembic sont appliquées automatiquement
et un super-admin par défaut est créé (cf. `.env.example` pour les credentials).

## Workflow complet — du premier démarrage au premier envoi

### Étape 1 — Premier boot (~2 minutes)

`docker compose up` exécute en chaîne :

1. **Migrations Alembic** — création des 12 tables Postgres.
2. **Bootstrap (`app/seeds/bootstrap.py`)** :
   - Création de 8 départements (hosting, marketing, developpement, rh, comptabilite, commercial, finance, support).
   - Création de 8 mappings type de contrat → département (Webmastering→hosting, Community Management→marketing, etc.) à partir des vrais types observés dans `BD_Client.xlsx`.
   - Création du super-admin avec les credentials de `.env`.
3. **Démarrage du scheduler** (tick toutes les 60 s — désactivable via `SCHEDULER_ENABLED=false`).

À ce moment-là, la base est prête mais **vide** côté clients/contrats/templates.

### Étape 2 — Configurer les 5 templates Google Forms (une fois pour toutes)

Côté Google : pour chaque Form (TPL_PROJ_FR, TPL_PROJ_EN, TPL_HOST, TPL_DIGI, TPL_RUN) :

1. Ajouter une question cachée intitulée `token` (texte court, non requis).
2. Cliquer sur les 3 points (en haut à droite) → « Get pre-filled link ».
3. Saisir `PLACEHOLDER_TOKEN` comme valeur du champ token, cliquer « Get link ».
4. Copier l'URL pré-remplie générée — elle ressemble à :
   `https://docs.google.com/forms/d/e/<formId>/viewform?usp=pp_url&entry.123456789=PLACEHOLDER_TOKEN`

Côté dashboard (page Templates → Nouveau) :

5. Coller l'URL pré-remplie. Le système extrait automatiquement le `entry.NNNN` du token.
6. Choisir le département + la langue + le code (TPL_HOST, TPL_DIGI, …).
7. Le système génère un `webhook_secret` unique et affiche le code Apps Script à coller.

Côté Google Form (Tools → Script editor) :

8. Coller le code Apps Script (déjà personnalisé avec template_id + secret).
9. Triggers → Add Trigger → fonction `onFormSubmit`, source « From form », type « On form submit ». Autoriser les permissions.

### Étape 3 — Importer les exports Odoo (à refaire chaque mois ~)

C'est ici qu'on alimente la base réelle. **Deux fichiers** :

| Fichier Odoo                         | Source à choisir | Contenu |
|--------------------------------------|------------------|---------|
| `BD_Client.xlsx`                     | `BD_Client`      | Tous les contrats (Webmastering, CM, Maintenance, Référencement, etc.) avec leurs contacts |
| `Base_Clients_RUN_SERVICES.xlsx`     | `RUN_SERVICES`   | Les clients ayant un service RUN actif (déclenche l'enquête RUN annuelle) |

**Côté UI :** page « Imports Odoo » → choisir la source → drag & drop → cliquer Importer.

**Ce qui se passe en interne :**

- Idempotence : SHA256 du fichier vérifié — si déjà importé, abort.
- Forward-fill des colonnes en blocs (Client/Référence/Type de Contrat/Status/Account Manager).
- Normalisation : `email.strip().lower()`, `name.strip()`, accent-fold pour les types de contrat.
- Upsert sur clés naturelles : `clients.name_normalized`, `contacts.email_normalized`, `contracts.external_ref`.
- Liaison n-n contract↔contact selon les rangées.
- **Recompute auto des décisions** : pour chaque contrat actif, le matcher décide quel template envoyer et quand.

> **Tu n'as PAS besoin** d'un autre fichier « clients à enquêter » de la part des chefs de département — `BD_Client.xlsx` EST cette donnée. C'est la source de vérité unique. Le système calcule lui-même qui doit recevoir quoi.

### Étape 4 — Le matcher décide automatiquement (sans intervention humaine)

Pour chaque contrat ingéré, voici la logique d'aiguillage (ordre de priorité strict) :

| # | Condition                                               | Décision               |
|---|---------------------------------------------------------|------------------------|
| 1 | Source = `RUN_SERVICES`                                 | TPL_RUN (annuel, 1er février) |
| 2 | Type ∈ {Webmastering, Maintenance} + statut actif       | TPL_HOST (annuel, 15 janvier) |
| 3 | Type ∈ {CM, Accomp. digital, Référencement, webanalytics} + statut actif | TPL_DIGI (annuel, 15 janvier) |
| 4 | Type = `Contrat cadre`                                  | Pas de décision (laissé aux contrats fils) |
| 5 | Projet sans contrat (livraison) — déclenché manuellement | TPL_PROJ_FR ou TPL_PROJ_EN selon langue (J+7 après livraison) |
| 6 | Statut = Closed avec type connu                         | Marqué `unmatched_closed` (pas d'envoi) |
| 7 | Type inconnu                                            | Marqué `unmatched_unknown_type` |

**Page Décisions :** chaque chef de département voit la liste de SES décisions (filtrées par département) avec leur prochaine date d'envoi. Il peut pauser, déplacer la date, ou laisser tourner.

### Étape 5 — Le scheduler prépare un brouillon (mode manuel par défaut)

Toutes les minutes, le scheduler regarde les décisions dont la date `next_send_at` est passée :

**Mode `manual` (par défaut, `SCHEDULER_MODE=manual` dans `.env`)** :

- Pour chaque décision due, il crée un **cycle en statut `draft`** avec une **invitation par contact en statut `draft`** — *aucun e-mail n'est envoyé*.
- L'admin / chef de département reçoit un brouillon dans la page **Brouillons à valider**.
- Il clique « Prévisualiser » → voit la liste des destinataires + le rendu HTML exact de chaque e-mail (pas de placeholder, c'est le vrai contenu qui sera envoyé).
- Il peut **retirer** un destinataire individuellement (« Retirer du brouillon »).
- Il valide d'un clic « ✓ Approuver et envoyer (N) » — les e-mails partent immédiatement.
- Ou il annule le brouillon → le scheduler en recréera un frais à la prochaine occasion (utile si le matching est faux ou si un import Odoo correctif est en route).

**Mode `auto` (`SCHEDULER_MODE=auto`)** :

- Le scheduler envoie directement sans étape de validation. À utiliser uniquement quand tu es 100 % confiant dans la donnée Odoo + la mapping.

Quel que soit le mode, les **relances** (J+7) et **expirations** (J+14) ne ciblent que les invitations effectivement envoyées.

### Étape 6 — Trois canaux pour récupérer les réponses

Tu choisis ce qui colle le mieux à ton IT MEDIANET. Tous les canaux écrivent dans la même table `survey_responses` — le dashboard ne fait pas la différence.

#### Canal A — Upload XLSX manuel (page « Réponses »)

Tu télécharges depuis Google Sheets le fichier des réponses (« Fichier → Télécharger → Microsoft Excel ») — c'est exactement le format des 5 fichiers du rar que tu m'as fourni au départ. Tu choisis dans le dashboard à quel template ces réponses correspondent (TPL_HOST, TPL_DIGI, …) et tu uploades.

Le parser :

1. Détecte la colonne e-mail (`Adresse e-mail`, `Adresse e-mail 2`, `Email address`) ou `client_id` pour TPL_RUN.
2. Pour chaque ligne, retrouve l'invitation correspondante (même e-mail + même template + cycle le plus récent).
3. Si match : marque l'invitation `responded`, calcule un score 0-10, incrémente le compteur du cycle.
4. Si pas de match : la réponse est quand même stockée (`invitation_id=null`) — utile si tu uploades des données historiques.

Idempotent : ré-uploader le même fichier ne crée pas de doublons.

#### Canal B — Lecture directe Google Sheet (automatique, toutes les 15 min)

Plus puissant et autonome — pas besoin d'upload manuel. Le système lit la Sheet liée au Form via l'API Google Sheets.

Setup (une fois) :

1. Créer un Service Account dans la console GCP (project → IAM → Service Accounts → Create).
2. Générer une clé JSON, la sauver localement.
3. Dans `.env` : `GOOGLE_SERVICE_ACCOUNT_JSON=/chemin/vers/key.json` (ou coller le JSON brut).
4. Pour chaque Google Form, ouvrir la Sheet de réponses (« Voir les réponses » → icône Sheets), puis Partager → ajouter l'e-mail du service account en lecture.
5. Récupérer le Sheet ID (la longue chaîne dans l'URL entre `/d/` et `/edit`) et le rentrer dans le dashboard via `POST /api/templates/{id}/link-sheet` avec `{ "sheet_id": "..." }`.

Ensuite : le scheduler appelle `poll_all_linked_sheets()` toutes les 15 minutes (configurable via `SHEET_POLL_INTERVAL_MINUTES`), même logique de matching que pour l'upload, idempotente.

Pour déclencher un poll immédiat depuis l'UI : page « Réponses » → bouton « Poll Sheet maintenant ».

#### Canal C — Apps Script webhook (instantané, recommandé si IT permet)

Le plus rapide : la réponse arrive en moins de 2 secondes après soumission, sans polling. Le code Apps Script à coller dans chaque Form est dans `docs/apps-script-template.gs` ; le secret HMAC-SHA256 unique par template est généré à la création du template.

Si l'IT MEDIANET bloque les appels HTTP sortants depuis Apps Script (politique de sécurité), bascule sur le canal B ou A.

### Étape 7 — Dashboard et suivi

Le dashboard expose, **scopé par département** pour les chefs de département :

- **Tableau de bord** : KPIs globaux (nombre d'invitations dans le cycle courant, taux d'ouverture, taux de réponse, score moyen) + courbe d'évolution sur N cycles.
- **Clients** : liste des clients du département avec dernier score, date dernière réponse, recherche.
- **Templates** : liste des Google Forms configurés.
- **Décisions** : qui va recevoir quoi quand. Pause/reprise, modification de la date d'envoi.
- **Cycles** (page de détail) : funnel Envoyés → Ouverts → Répondus, tableau invitations + score, **export CSV** des réponses brutes.
- **Imports Odoo** : historique + nouveau drag & drop.

Pour le super-admin : tout ce qui précède + cross-département + santé technique (état du scheduler, taux de bounces).

## Tests

```bash
cd backend
pip install -r requirements.txt
pytest
```

Les tests les plus importants sont ceux du moteur d'auto-matching
(`tests/test_matcher.py`) — ils valident la logique d'aiguillage sur des
fixtures dérivées de vrais contrats Odoo.

## Structure du repo

```
satisfaction/
├── backend/                  # API FastAPI + scheduler
│   ├── app/
│   │   ├── core/             # config, db, security, deps, dept_scope
│   │   ├── models/           # SQLAlchemy models
│   │   ├── schemas/          # Pydantic I/O
│   │   ├── services/         # ingestion, matcher, sender, scheduler, scoring
│   │   ├── routers/          # endpoints
│   │   └── seeds/            # data initiale (départements, types contrat)
│   ├── alembic/              # migrations
│   └── tests/
├── frontend/                 # Vite + React
│   └── src/
│       ├── pages/
│       ├── components/
│       ├── lib/
│       └── types/
├── docs/
│   ├── conception.docx       # document de conception complet
│   ├── apps-script-template.gs  # script à coller dans chaque Google Form
│   └── api.md                # référence API
├── docker-compose.yml
└── .github/workflows/        # CI : lint + tests
```

## Workflow d'intégration d'un nouveau Google Form

1. Créer le Form dans Google Forms (avec une question cachée intitulée « token »).
2. Ouvrir « Get pre-filled link », saisir `PLACEHOLDER_TOKEN` dans le champ token,
   puis cliquer « Get link » et copier l'URL générée.
3. Dans le dashboard, page « Templates », créer un nouveau template :
   - Coller l'URL pré-remplie → le système extrait `entry.X` du champ token.
   - Choisir département + langue + label.
   - Le système génère un `webhook_secret` et fournit le code Apps Script à coller.
4. Dans Google Forms : Tools → Script editor → coller le code, configurer
   le trigger `onFormSubmit`.
5. Tester avec le bouton « Test webhook » dans le dashboard.

## Sécurité

- HMAC-SHA256 pour le webhook (constant-time comparison).
- JWT signé avec rotation refresh/access.
- Tokens d'invitation : 192 bits d'entropie via `secrets.token_urlsafe(24)`.
- Lien désinscription RGPD obligatoire dans chaque e-mail.

## Roadmap

Voir [`docs/conception.docx`](docs/conception.docx) §15 pour le plan d'implémentation
en 8 phases.

## Licence

Propriétaire — usage interne MEDIANET.
