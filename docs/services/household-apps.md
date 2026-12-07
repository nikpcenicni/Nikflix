# Recipes, budget, AI chat and IT-Tools

<p class="lead">How Mealie (<code>recipes.nikflix.ca</code>), Actual Budget
(<code>budget.nikflix.ca</code>), Open WebUI (<code>ai.nikflix.ca</code>)
and IT-Tools (<code>tools.lab.pcenicni.dev</code>) run, their sign-in, and
the data that came from the legacy host <code>192.168.50.140</code> on
2026-12-07. For admins.</p>

Users' guide (Help Desk knowledge base): *Recipes, budgets and AI chat*
(category *Home*). The dashboard (`dash.nikflix.ca`) has the three user
apps in the group *Home*.

## Overview

| App | Address | Namespace | Image | Data | Sign-in | Who |
|---|---|---|---|---|---|---|
| Mealie | `recipes.nikflix.ca` | `mealie` | `ghcr.io/mealie-recipes/mealie:v3.32.0` | PostgreSQL 17 (`mealie-postgres`, 5 GiB) and `/app/data` (2 GiB), `local-path` | authentik OIDC only | Every Nikflix user; **Mealie Admins** = admin |
| Actual Budget | `budget.nikflix.ca` | `actual` | `actualbudget/actual-server:26.12.0` | `/data` (2 GiB, SQLite), `local-path` | OpenID through authentik only | Every Nikflix user |
| Open WebUI | `ai.nikflix.ca` | `open-webui` | `ghcr.io/open-webui/open-webui:v0.13.5` | `/app/backend/data` (15 GiB, SQLite), `local-path` | authentik OIDC only | **Open WebUI Users** and **Open WebUI Admins** |
| IT-Tools | `tools.lab.pcenicni.dev` (LAN) | `it-tools` | `corentinth/it-tools:2024.10.22-7ca5933` | none | authentik forward-auth (Media stack outpost) | Lab Admins |

- **Public names** (`recipes`, `budget`, `ai`) go through Nginx Proxy
  Manager, like the other `nikflix.ca` names: each Ingress listens on
  Traefik's `web` entrypoint, with no TLS section. Each name needs a
  Cloudflare `CNAME` to `nikflix.ca` (DNS only), an NPM proxy host to
  `http://192.168.10.240:80` (WebSockets on, Force SSL, HSTS, Let's
  Encrypt) and a Pi-hole record to `192.168.60.20`. These are made by
  hand.
- **Secrets:** `argocd/dev/manifests/secrets/mealie.yaml`, `actual.yaml`,
  `open-webui.yaml`. Each has the OAuth2 client twice: in the `authentik`
  namespace for the blueprint (`!Env`), and in the app's namespace.
- **authentik:** the applications *Mealie* (`mealie`), *Actual Budget*
  (`actual-budget`), *Open WebUI* (`open-webui`) and *IT-Tools*
  (`it-tools`) are in the blueprint in `argocd/dev/values/authentik-values.yaml`.
- **Network:** each namespace denies by default. In: Traefik only (and
  Mealie to its PostgreSQL). Out: Nginx Proxy Manager on 443 (for
  `auth.nikflix.ca`) and the internet on 443 (Mealie also 80, for recipe
  import). IT-Tools has no egress
  (`argocd/dev/manifests/network-policies/<namespace>.yaml`).

## Mealie

- Env vars in `argocd/dev/manifests/mealie/deployment.yaml`.
  `ALLOW_PASSWORD_LOGIN=false` and `ALLOW_SIGNUP=false`: authentik is the
  only way in. `OIDC_AUTO_REDIRECT` sends `/login` straight to authentik.
- Accounts are matched by `preferred_username`, so the 11 legacy accounts
  (made by the legacy authentik, with the same user names) are kept. A
  new user gets an account at the first sign-in.
- **Mealie Admins** (in the blueprint: `akadmin`, `gsdavidp`) are Mealie
  admins at each sign-in. The `profile` scope sends the `groups` claim.
- The redirect URI is a regex, `https://recipes\.nikflix\.ca/login.*`:
  Mealie adds query strings to its callback.
- `OPENAI_API_KEY` (the legacy key) is for recipe import from text and
  photos.

## Actual Budget

- The OpenID settings are **not** env vars. They are a row in Actual's
  database: `server-files/account.sqlite`, table `auth`, method `openid`,
  column `extra_data` (JSON: `issuer`, `client_id`, `client_secret`,
  `server_hostname`). On the copy they were changed to the issuer
  `https://auth.nikflix.ca/application/o/actual-budget/`, the new client
  (the SopsSecret `actual-openid`) and `https://budget.nikflix.ca`.
  Password login is off (method `password`, `active = 0`).
- Users are matched by user name. The 29 legacy accounts keep their
  budget files. A new user gets an account at the first sign-in.
- `enableServiceLinks: false`: the Service env var `ACTUAL_PORT` would
  break Actual's config (it reads every `ACTUAL_*` variable).
- To change the client: change `secrets/actual.yaml`, then the row (a pod
  that mounts `actual-data` and runs `node` with `better-sqlite3`, as on
  the copy).

## Open WebUI

- **Access:** the application has two group bindings (*Open WebUI Users*,
  *Open WebUI Admins*), so authentik lets in only those members. The API
  keys cost money, so it is not open to every user. Users ask in Help
  Desk: *Access to an app*, app **AI chat**. After approval n8n adds them
  to *Open WebUI Users*.
- **Roles:** `ENABLE_OAUTH_ROLE_MANAGEMENT` with `OAUTH_ROLES_CLAIM=groups`:
  *Open WebUI Admins* is admin, *Open WebUI Users* is user, at each
  sign-in.
- **Accounts** are matched by email (`OAUTH_MERGE_ACCOUNTS_BY_EMAIL`).
- **Settings in the database win over env vars.** Open WebUI keeps most
  settings (models, API connections, RAG, images) in `webui.db`, table
  `config`. On the copy these rows were deleted, so the env vars in
  `deployment.yaml` apply: `oauth.client_id`, `oauth.client_secret`,
  `oauth.provider_url`, `oauth.redirect_uri`, `oauth.provider_name`,
  `oauth.scopes`, `oauth.enable_signup`, `oauth.merge_accounts_by_email`,
  `oauth.enable_role_mapping`, `oauth.roles_claim`, `oauth.allowed_roles`,
  `oauth.admin_roles`, `ui.enable_login_form`, `webui.url`. **Do not
  change these in the Admin panel**: that writes the row again and
  hides the env var.
- `WEBUI_SECRET_KEY` is new (in the SopsSecret), so everyone signed in
  again once. Ollama is off (`ENABLE_OLLAMA_API=false`); the models are
  OpenAI and Anthropic, with the keys in the Admin panel's connections.

## IT-Tools

A static web app: the tools run in the browser. Forward-auth through the
*Media stack outpost* (provider *IT-Tools*), Lab Admins only.

## Data from the legacy apps

On 2026-12-07 each legacy container on `192.168.50.140` (Komodo stacks
`mealie`, `actual-budget`, `openweb-ui`, `it-tools`) was stopped, then its
data was copied:

| App | How | Checked |
|---|---|---|
| Mealie | `pg_dump -Fc` of the legacy PostgreSQL 15, `pg_restore` into `mealie-postgres`; `/app/data` with tar | 11 users, 17 recipes, 5 households, same Alembic revision on both sides; 52 files |
| Actual | `/data` with tar; then the OpenID row changed | 16 files, `account.sqlite` checksum the same before the change |
| Open WebUI | `/app/backend/data` with tar (1.9 GB); then the `oauth.*` rows deleted | 321 files, `webui.db` checksum the same before the change |

Open WebUI group members: 6 of the 7 legacy accounts were added to *Open
WebUI Users* by email. The 7th, the legacy admin account, has an email
with no cluster account. **Open WebUI Admins** has `akadmin` (in the
blueprint, which sets the list on every apply: add other admins there).

The legacy containers are stopped with restart policy `no`, not deleted.
Their volumes stay on `192.168.50.140` as a fallback:
`mealie_mealie-data`, `mealie_mealie-pgdata`, `actual-budget_actual-budget`,
`openweb-ui_open-webui`. The legacy names (`mealie.pcenicni.ca`,
`ai.pcenicni.ca`, `actual.pcenicni.ca`) had no NPM host, so there is
nothing to redirect.

## Open items

- Turn on HSTS in the NPM hosts `budget` and `ai.nikflix.ca` (the
  names were published on 2026-12-07; `recipes` has HSTS).
- Rotate the legacy OpenAI key: part of it was shown in a migration
  session (2026-12-07). Change it in the Open WebUI Admin panel
  (connections and image generation) and in `secrets/open-webui.yaml` and
  `secrets/mealie.yaml`.
