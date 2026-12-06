# Books (BookOrbit)

<p class="lead">How the Books service runs: BookOrbit, its read-only NAS
library, the authentik sign-in, and the first-time setup that is done in
BookOrbit's own UI. For admins.</p>

## Architecture

```mermaid
flowchart LR
  U["Users: browser, Kobo, KOReader, OPDS apps"] --> NPM["Nginx Proxy Manager<br/>books.nikflix.ca"]
  NPM --> T["Traefik"] --> B["BookOrbit"]
  B --> DB[("PostgreSQL + pgvector")]
  B --> D[("/data: covers, cache<br/>local-path")]
  B -->|"read-only NFS"| NAS["NAS media/books"]
  B -->|"OIDC"| AK["authentik (auth.nikflix.ca)"]
```

- **BookOrbit** runs in the `bookorbit` namespace with its own PostgreSQL
  (`argocd/dev/manifests/bookorbit/`). The image is pinned
  (`ghcr.io/bookorbit/bookorbit:3.12.0`).
- **Address:** `books.nikflix.ca`, public, through Nginx Proxy Manager.
  It replaces the legacy `books.pcenicni.ca`.
- **Library:** the NAS folder `media/books`
  (`192.168.50.105:/export/media/books`), mounted **read-only** at
  `/books`. BookOrbit supports a network library only when it is
  read-only. Thus, metadata and cover changes stay in BookOrbit's
  database. BookOrbit does not write them into the files.
- **App data:** `/data` (covers, thumbnails) on a 5 Gi `local-path`
  volume. PostgreSQL has its own 5 Gi volume.
- **Secrets:** `argocd/dev/manifests/secrets/bookorbit.yaml`. It holds
  the database password, the JWT secret, the setup token, the keys that
  encrypt credentials in BookOrbit's database, and the OAuth2 client.
  Do not change the `*_ENCRYPTION_KEY` values: BookOrbit cannot read
  what it encrypted with the old keys.

## Sign-in

BookOrbit signs users in with authentik (application **Books**, slug
`bookorbit`). Every Nikflix user can sign in, as for Help Desk and
Notifications. There is no policy binding. BookOrbit makes the account
at the first sign-in.

The OIDC provider is a setting in BookOrbit's database, not in git. If
you rebuild BookOrbit, set it again (see [First-time setup](#first-time-setup)).
Admins are made by hand, not from authentik groups.

## First-time setup

Done on 2026-12-06, through BookOrbit's API (the settings are in its
database, not in git):

- **Setup wizard:** done. It made the local superuser `admin`
  (`admin@books.nikflix.ca`). Its password is `BOOKORBIT_ADMIN_PASSWORD`
  in `argocd/dev/manifests/secrets/bookorbit.yaml`. Keep it as the way in
  if authentik is not available. Do not set `DISABLE_LOCAL_AUTH`.
- **OIDC provider** (Settings → Authentication):

    | Field | Value |
    |---|---|
    | Slug, name | `nikflix`, `Nikflix` |
    | Issuer URI | `https://auth.nikflix.ca/application/o/bookorbit/` |
    | Client ID, secret | `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET` from the secrets file |
    | Scopes | `openid profile email` |
    | Claims | username `preferred_username`, name, email, groups |
    | Auto-provision | On. Local linking off |
    | Permissions of new users | Download, Kobo sync, KOReader sync, OPDS, Hardcover, Readwise and StoryGraph sync, send by email, notifications |

- **No group mappings.** In BookOrbit 3.12, one group can map to only one
  permission (unique index on provider + group), so a mapping cannot make
  an admin. To make an admin: the person signs in with **Nikflix** one
  time, then the `admin` account sets them as superuser (**Admin →
  Users**, or `PUT /api/v1/users/<id>/superuser`).

To set this up again after a rebuild, use the same values.

### Still to do by hand

1. In Nginx Proxy Manager, add a proxy host for `books.nikflix.ca` to
   `http://192.168.10.240:80`. Turn on WebSockets, Force SSL and HSTS,
   and get a Let's Encrypt certificate.
2. In Pi-hole, add a local record `books.nikflix.ca` to `192.168.60.20`.
3. Add a library with the folder `/books`. In its **File updates**
   settings, turn on **Read-only library**. Use scheduled scans. Give
   users access to it (**default library access**).
4. Optional: to bring reading progress from the legacy app, use
   BookOrbit's migration tool. The legacy `books.pcenicni.ca` is
   reachable from the pod through Nginx Proxy Manager.

## Network

The `bookorbit` NetworkPolicies
(`argocd/dev/manifests/network-policies/bookorbit.yaml`) allow:

- in: Traefik to BookOrbit (port 3000), and BookOrbit to PostgreSQL;
- out: Nginx Proxy Manager `192.168.60.20:443` (authentik, and the
  legacy app for a migration), HTTPS on the internet (metadata
  providers, Hardcover and StoryGraph sync), and SMTP 587
  (Send-to-Kindle).

The node mounts the NFS library, not the pod. Thus, no rule is necessary
for the NAS.

## Upgrade

Change the image tag in `deployment.yaml`. BookOrbit runs its database
migrations when it starts. Read the release notes first:
<https://github.com/bookorbit/bookorbit/releases>.
