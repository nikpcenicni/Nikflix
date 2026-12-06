# Books (BookOrbit)

<p class="lead">How the Books service runs: BookOrbit, its read-only NAS
library, the authentik sign-in, and the first-time setup that is done in
BookOrbit's own UI. For admins.</p>

Users' guide: the Help Desk article *Reading books and listening to audiobooks* (Help Desk knowledge base, signed-in users only).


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
you rebuild BookOrbit, set it again with the values below.
Admins are made by hand, not from authentik groups. See [OIDC provider](#oidc-provider).

## Data from the legacy app

On 2026-12-05 the legacy BookOrbit (`books.pcenicni.ca`, Komodo stack
`bookorbit` on the `media-server` VM, `192.168.50.150`, BookOrbit 3.10)
was copied into the cluster:

- **Database:** `pg_dump` of the legacy database, restored as
  `bookorbit`. BookOrbit 3.12 ran its migrations on it at start. Users,
  reading progress, shelves, covers and settings came across.
- **App data:** the legacy `bookorbit-data` volume, copied to `/data`.
- **Keys:** `BOOK_REQUEST_ENCRYPTION_KEY` is the legacy key, so the
  stored download-client credentials stay readable. The JWT secret is
  new, so users sign in again.
- **Superuser:** the legacy `admin` account (superuser). Its password is
  now `BOOKORBIT_ADMIN_PASSWORD` in
  `argocd/dev/manifests/secrets/bookorbit.yaml`. Keep it as the way in if
  authentik is not available. Do not set `DISABLE_LOCAL_AUTH`.
- **Library** `books` (folder `/books`): **Read-only library** on, file
  writes and renames off, because the NAS is mounted read-only here.
- **Sign-in:** the legacy provider (the old `auth.pcenicni.ca`) was
  deleted. The users who had signed in with it are linked to the
  **Nikflix** provider with the subject that authentik sends them
  (`hashed_user_id`), so they keep their accounts. `admin` has no OIDC
  link.
- **Not copied:** the Book Dock folder (`/mnt/media/bookdrop` on the
  legacy VM). The cluster has no Book Dock.

The legacy container is stopped (restart policy `no`), not deleted. Its
volumes `bookorbit-data` and `bookorbit-postgres-data` stay on the VM as
a fallback.

## OIDC provider

Set through BookOrbit's API (Settings → Authentication; the settings are
in its database, not in git):

| Field | Value |
|---|---|
| Slug, name | `nikflix`, `Nikflix` |
| Issuer URI | `https://auth.nikflix.ca/application/o/bookorbit/` |
| Client ID, secret | `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET` from the secrets file |
| Scopes | `openid profile email` |
| Claims | username `preferred_username`, name, email, groups |
| Auto-provision | On. Local linking **off**: a new authentik user gets a new account, and nobody can take over a local account (such as `admin`) by username |
| Permissions of new users | Download, Kobo sync, KOReader sync, OPDS, Hardcover, Readwise and StoryGraph sync, send by email, notifications |

**No group mappings.** In BookOrbit 3.12, one group can map to only one
permission (unique index on provider + group), so a mapping cannot make
an admin. To make an admin: the person signs in with **Nikflix** one
time, then `admin` sets them as superuser (**Admin → Users**, or
`PUT /api/v1/users/<id>/superuser`).

## Public name

Set by hand, the same as the other
[public cluster apps](../reference/networking.md#public-cluster-apps-on-nikflixca):

- Nginx Proxy Manager proxy host `books.nikflix.ca` to
  `http://192.168.10.240:80` (WebSockets, Force SSL, HSTS, Let's
  Encrypt).
- Pi-hole local record `books.nikflix.ca` to `192.168.60.20` (added
  2026-12-06).
- The legacy `books.pcenicni.ca` NPM host points at Traefik, which
  redirects it (302, path kept) to `https://books.nikflix.ca`
  (`argocd/dev/manifests/ingress-apps/legacy-redirects.yaml`).

Not set up: BookOrbit's own book requests (Shelfmark served them for the
legacy app). See [Legacy names](../reference/networking.md#legacy-names).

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
