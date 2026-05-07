# API REST — Référence

Toutes les routes sont préfixées par `/api`. Authentification par cookie (httpOnly)
ou en-tête `Authorization: Bearer <jwt>`.

## Auth

| Méthode | Chemin              | Rôle | Description |
|---------|---------------------|------|-------------|
| POST    | `/api/auth/login`   | —    | Login : `{ email, password }` → set cookies + access/refresh |
| POST    | `/api/auth/refresh` | —    | Rotation des tokens via cookie refresh |
| POST    | `/api/auth/logout`  | —    | Suppression des cookies |
| GET     | `/api/auth/me`      | auth | Détails de l'utilisateur courant |

## Users

| Méthode | Chemin            | Rôle minimum |
|---------|-------------------|--------------|
| GET     | `/api/users`      | admin        |
| POST    | `/api/users`      | super_admin  |
| PATCH   | `/api/users/{id}` | super_admin  |

## Departments

| Méthode | Chemin               | Rôle minimum |
|---------|----------------------|--------------|
| GET     | `/api/departments`   | auth         |
| POST    | `/api/departments`   | admin        |

## Imports Odoo

| Méthode | Chemin                | Rôle minimum |
|---------|-----------------------|--------------|
| POST    | `/api/imports/odoo`   | admin        |
| GET     | `/api/imports`        | admin        |

`POST /api/imports/odoo` accepte un multipart `file` + champ `source` (`BD_Client` ou `RUN_SERVICES`).

## Clients & contacts

| Méthode | Chemin                  | Rôle minimum |
|---------|-------------------------|--------------|
| GET     | `/api/clients`          | auth (scoped) |
| GET     | `/api/clients/{id}`     | auth (scoped) |
| PATCH   | `/api/contacts/{id}`    | auth (scoped) |

## Templates

| Méthode | Chemin                            | Rôle minimum |
|---------|-----------------------------------|--------------|
| GET     | `/api/templates`                  | auth (scoped) |
| POST    | `/api/templates`                  | admin        |
| PATCH   | `/api/templates/{id}`             | admin        |
| POST    | `/api/templates/{id}/rotate-secret` | admin      |

## Décisions & cycles

| Méthode | Chemin                            | Rôle minimum |
|---------|-----------------------------------|--------------|
| GET     | `/api/decisions`                  | auth (scoped) |
| PATCH   | `/api/decisions/{id}`             | auth (scoped) |
| POST    | `/api/decisions/recompute`        | admin        |
| GET     | `/api/cycles/{id}`                | auth (scoped) |
| GET     | `/api/cycles/{id}/export.csv`     | auth (scoped) |
| GET     | `/api/invitations`                | auth (scoped) |

## Endpoints publics (sans auth)

| Méthode | Chemin                          | Sécurité          |
|---------|---------------------------------|-------------------|
| GET     | `/api/track/{token}.png`        | Token (192 bits)  |
| GET     | `/api/unsubscribe/{token}`      | Token             |
| POST    | `/api/webhook/{template_id}`    | HMAC-SHA256       |

Le webhook attend l'en-tête `X-Survey-Signature` avec la signature hex du body.
