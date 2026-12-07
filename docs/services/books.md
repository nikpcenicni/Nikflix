# Books (BookOrbit)

<p class="lead">How the Books service runs: BookOrbit, its NAS library,
book requests, the authentik sign-in, and the first-time setup that is
done in BookOrbit's own UI. For admins.</p>

Users' guides (Help Desk knowledge base, signed-in users only): *Reading books and listening to audiobooks*, *Requesting a book*, *Recommended e-reader set-up: KOReader with ZenOS, ZenPM and BookOrbit*, and *Setting up a Kobo for KOReader (KoboPatch Web UI)*.


## Architecture

```mermaid
flowchart LR
  U["Users: browser, Kobo, KOReader, OPDS apps"] --> NPM["Nginx Proxy Manager<br/>books.nikflix.ca"]
  NPM --> T["Traefik"] --> B["BookOrbit"]
  B --> DB[("PostgreSQL + pgvector")]
  B --> D[("/data: covers, cache<br/>local-path")]
  B -->|"NFS"| NAS["NAS media/books"]
  B -->|"OIDC"| AK["authentik (auth.nikflix.ca)"]
  B -->|"book requests"| SRC["Anna's Archive, LibGen,<br/>Gutenberg, LibriVox"]
```

- **BookOrbit** runs in the `bookorbit` namespace with its own PostgreSQL
  (`argocd/dev/manifests/bookorbit/`). The image is pinned
  (`ghcr.io/bookorbit/bookorbit:3.12.0`).
- **Address:** `books.nikflix.ca`, public, through Nginx Proxy Manager.
  It replaces the legacy `books.pcenicni.ca`.
- **Library:** the NAS folder `media/books`
  (`192.168.50.105:/export/media/books`), mounted **read-write** at
  `/books`. Book requests must copy new files into the library, and
  BookOrbit does not import into a read-only library. File writes and
  renames are off. Thus, BookOrbit adds new files but does not change
  the files that are there. Metadata and cover changes stay in
  BookOrbit's database.
- **Caution:** upstream supports only read-only network libraries
  (`docs/STORAGE.md`). The legacy app used the same writable NFS library
  without problems. If imports start to fail with NFS errors (for
  example `ESTALE`, error -116), look at the NAS export first.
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
- **Library** `books` (folder `/books`): file writes and renames off.
  **Read-only library** was on from 2026-12-05 to 2026-12-06. It
  stopped book requests (see [Book requests](#book-requests)).
- **Sign-in:** the legacy provider (the old `auth.pcenicni.ca`) was
  deleted. The users who had signed in with it are linked to the
  **Nikflix** provider with the subject that authentik sends them
  (`hashed_user_id`), so they keep their accounts. `admin` has no OIDC
  link.
- **Not copied:** the Book Dock folder (`/mnt/media/bookdrop` on the
  legacy VM). In the cluster, the Book Dock is `/data/book-dock` on the
  app data volume.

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
| Permissions of new users | Download, Kobo sync, KOReader sync, OPDS, Hardcover, Readwise and StoryGraph sync, send by email, notifications, request books, auto-approve requests (added 2026-12-07) |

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

Shelfmark (`shelfmark.pcenicni.ca`) is not used. BookOrbit's own book
requests replace it. See [Legacy names](../reference/networking.md#legacy-names).

## Book requests

Users request books in BookOrbit. BookOrbit searches its sources
(**Settings → Requests**), downloads the file itself (no download
client), and imports it:

1. The file downloads to `/data/request-downloads/<key>/`.
2. BookOrbit links it into the Book Dock (`/data/book-dock`). Both are
   on the same volume, so the link is a hardlink.
3. Book Dock auto-finalize (threshold 75, library `books`, folder
   `/books`) copies it into the NAS library.

Every account can request books, and requests are approved
automatically: *Request books* and *Auto-approve requests* are in the
permissions of new users (above), and the accounts made before
2026-12-07 have them too. Request auto-grab is on, so an approved
request downloads without an admin. The two accounts from the legacy
app also have *Download books directly*.

The library must not be read-only. If it is, step 3 fails and the
request stays in **needs review** or **failed**.

The library is writable, so its watcher uses inotify. Inotify does not
see files that other hosts put on the NAS. Thus, the library also has a
scheduled scan (`0 */6 * * *`, every 6 hours).

### Sources

| Source | Plugin | Notes |
|---|---|---|
| Anna's Archive | `bookorbit-annas-archive-plugin` (community, [Evan-2007/bookorbit-annas-archive-plugin](https://github.com/Evan-2007/bookorbit-annas-archive-plugin)) | Needs an Anna's Archive account key. With a member (donator) key it searches all of Anna's Archive and downloads through the fast download API. With a free key it searches and downloads from LibGen only. Base URL `https://annas-archive.gl` (`.org` does not resolve). |
| Library Genesis | `libgen` ([orbit-plugins/bookorbit-plugins-extra](https://github.com/orbit-plugins/bookorbit-plugins-extra)) | No account. Base URL `https://libgen.li`. |
| Project Gutenberg, LibriVox | `project-gutenberg`, `librivox` ([orbit-plugins/bookorbit-open-plugins](https://github.com/orbit-plugins/bookorbit-open-plugins)) | Public domain. |

Plugins are single `index.mjs` files in `/data/plugins/indexers/<type>/`
on the app data volume, not in git. A plugin runs inside the BookOrbit
process, with access to the database and the encryption keys. Read a
plugin before you install or update it. The Anna's Archive account key
is a plugin setting. BookOrbit keeps plugin settings as plain text in its
database (not encrypted with `BOOK_REQUEST_ENCRYPTION_KEY`), so admins
and database backups can read it. Do not put it in git.

## Network

The `bookorbit` NetworkPolicies
(`argocd/dev/manifests/network-policies/bookorbit.yaml`) allow:

- in: Traefik to BookOrbit (port 3000), and BookOrbit to PostgreSQL;
- out: Nginx Proxy Manager `192.168.60.20:443` (authentik, and the
  legacy app for a migration), HTTPS on the internet (metadata
  providers, Hardcover and StoryGraph sync, book request sources), and
  SMTP 587 (Send-to-Kindle).

The node mounts the NFS library, not the pod. Thus, no rule is necessary
for the NAS.

## Upgrade

Change the image tag in `deployment.yaml`. BookOrbit runs its database
migrations when it starts. Read the release notes first:
<https://github.com/bookorbit/bookorbit/releases>.
