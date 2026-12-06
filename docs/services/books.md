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
Notifications. There is no policy binding.

The OIDC provider is a setting in BookOrbit's database, not in git. If
you rebuild BookOrbit, set it again (see [First-time setup](#first-time-setup)).

## First-time setup

Do these steps one time, after the `bookorbit` Application is healthy.

1. In Nginx Proxy Manager, add a proxy host for `books.nikflix.ca` to
   `http://192.168.10.240:80`. Turn on WebSockets, Force SSL and HSTS,
   and get a Let's Encrypt certificate.
2. In Pi-hole, add a local record `books.nikflix.ca` to `192.168.60.20`.
3. Get the setup token:

    ```bash
    sops -d argocd/dev/manifests/secrets/bookorbit.yaml | grep SETUP_BOOTSTRAP_TOKEN
    ```

4. Open `https://books.nikflix.ca`. Complete the setup wizard with the
   token, and make the first admin account.
5. Go to **Settings → Authentication** and add an OIDC provider:

    | Field | Value |
    |---|---|
    | Name | `Nikflix` |
    | Issuer URI | `https://auth.nikflix.ca/application/o/bookorbit/` |
    | Client ID, Client secret | `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET` from the secrets file |
    | Scopes | `openid profile email` |
    | Auto-provision | On, so that users get an account at the first sign-in |

    Add group mappings for admin permissions: `authentik Admins` and
    `Lab Admins`. Then enable the provider.
6. Sign out. Sign in with **Nikflix**, and link your admin account to it.
7. Add a library with the folder `/books`. In its **File updates**
   settings, turn on **Read-only library**. Use scheduled scans.
8. Optional: to bring reading progress from the legacy app, use
   BookOrbit's migration tool. The legacy `books.pcenicni.ca` is
   reachable from the pod through Nginx Proxy Manager.

Do not set `DISABLE_LOCAL_AUTH`. The local admin account is the way in
if authentik is not available.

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
