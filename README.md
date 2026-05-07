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

### Tests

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
