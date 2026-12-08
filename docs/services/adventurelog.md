# AdventureLog

<p class="lead">How AdventureLog runs: the travel log and trip planner at
<code>adventure.nikflix.ca</code>, its sign-in (authentik only), and the
data that came from the legacy app. For admins.</p>

Users' guide (Help Desk knowledge base, signed-in users only): *Logging your trips with AdventureLog* (category *Travel*). The dashboard (`dash.nikflix.ca`) has an AdventureLog tile in the group *Travel*.

## Architecture

```mermaid
flowchart LR
  U["Users: browser, AdventureLog app"] --> NPM["Nginx Proxy Manager<br/>adventure.nikflix.ca"]
  NPM --> T["Traefik"] --> A["AdventureLog<br/>(nginx, frontend, Django, worker)"]
  A --> DB[("PostgreSQL 16 + PostGIS")]
  A -->|"NFS"| M[("NAS media/adventurelog/media:<br/>photos, files")]
  A -->|"OIDC"| AK["authentik (auth.nikflix.ca)"]
  A -->|"HTTPS"| NET["World data, geocoding,<br/>Wikipedia, map tiles"]
```

- **AdventureLog** runs in the `adventurelog` namespace
  (`argocd/dev/manifests/adventurelog/`). The image is the one-container
  "Standard Deployment" image, pinned (`ghcr.io/seanmorley15/adventurelog:v0.14.0`).
  Its own nginx sends `/accounts`, `/admin` and `/media` to Django and
  the rest to the frontend, so one name is enough.
- **The image runs as root.** Its entrypoint edits the nginx config, and
  nginx and memcached drop to their own users. The container keeps only
  the capabilities for that (`CHOWN`, `DAC_OVERRIDE`, `FOWNER`, `SETGID`,
  `SETUID`, `NET_BIND_SERVICE`, `KILL`). The image has no `VOLUME`
  entries.
- **Database:** `adventurelog-postgres` (`postgis/postgis:16-3.5`, 5 GiB
  local-path). Database `database`, user `adventure`. The password is
  `POSTGRES_PASSWORD` in `argocd/dev/manifests/secrets/adventurelog.yaml`.
- **Media:** on the NAS, NFS `192.168.50.105:/export/media/adventurelog/media`,
  mounted at `/code/media`: uploaded photos and files, the world-data
  JSON, and `.secret_key`. The NAS squashes root, so the container's
  root writes as `nobody` (65534). The `media` folder is owned by 65534;
  its parent `media/adventurelog` belongs to the media user (1004). If
  you make the folder again, make it from a pod that runs as root, so
  that it is owned by 65534.
- **Address:** `adventure.nikflix.ca`, public, through Nginx Proxy
  Manager (Cloudflare CNAME, NPM proxy host and Pi-hole record by hand,
  as for the other `nikflix.ca` names).
- **Network:** in from Traefik only. Out to PostgreSQL, to Nginx Proxy
  Manager (`auth.nikflix.ca`) and to HTTPS on the internet
  (`argocd/dev/manifests/network-policies/adventurelog.yaml`).

## Sign-in

Users sign in with their Nikflix account only. The settings are env
vars in `deployment.yaml`:

| Setting | Value | Result |
|---|---|---|
| `DISABLE_REGISTRATION` | `True` | The sign-up form is closed. It shows "Sign in with your Nikflix account." |
| `FORCE_SOCIALACCOUNT_LOGIN` | `True` | Every password login is refused, also on `/admin`. The only auth backend (`users.backends.NoPasswordAuthBackend`) returns no user when a password is given. `/login` goes straight to authentik |
| `SOCIALACCOUNT_ALLOW_SIGNUP` | `True` | A Nikflix user with no AdventureLog account gets one at the first sign-in. authentik has no enrollment flow, so only people with a Nikflix account can get in |

The OIDC provider is a row in AdventureLog's database (Social
application), not an env var:

| Field | Value |
|---|---|
| Provider | `openid_connect` |
| Provider ID | `authentik` |
| Name (button) | `Nikflix` |
| Client ID, secret | `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET` in the `adventurelog` Secret (the same client as `authentik-adventurelog`) |
| Settings | `{"server_url": "https://auth.nikflix.ca/application/o/adventurelog/"}` |
| Sites | `adventure.nikflix.ca` (site 1) |

The authentik side is the **AdventureLog** application (slug
`adventurelog`) in the blueprint in
`argocd/dev/values/authentik-values.yaml`. Its only redirect URI is
`https://adventure.nikflix.ca/accounts/oidc/authentik/login/callback/`
(strict). No policy binding: every Nikflix user may sign in.

### Admins

AdventureLog admins (`is_superuser` and `is_staff`, so `/admin` works)
are the members of the authentik group **AdventureLog Admins** (in the
blueprint; `akadmin` is the member). AdventureLog cannot read groups
itself, so the CronJob `adventurelog-admin-sync`
(`argocd/dev/manifests/adventurelog/admin-sync.yaml`) sets the two flags
every 10 minutes from the `groups` claim that AdventureLog saves at each
sign-in. A change in the group takes effect after the user's next
sign-in, plus up to 10 minutes. Accounts that have not signed in since
the move have no `groups` claim yet; the job leaves them as they are.

Password login is off for every account. To change the Social
application or a user without the admin page, use the Django shell in
the pod:

```sh
kubectl -n adventurelog exec -it deploy/adventurelog -- sh -c \
  'export SECRET_KEY="$(cat /code/media/.secret_key)" PGPASSWORD="$POSTGRES_PASSWORD"; cd /code && python manage.py shell'
```

## Data from the legacy app

On 2026-12-07 the legacy AdventureLog was copied into the cluster. The
legacy app was the split frontend/backend setup on `192.168.50.140`
(containers `adventurelog-frontend`, `adventurelog-backend`,
`adventurelog-db`; `:latest` images), at `adventure.pcenicni.ca` and
`adventure-api.pcenicni.ca`.

- **Database:** `pg_dump -Fc` of the legacy database, restored into an
  empty `database`. v0.14.0 ran its migrations at start. 10 users, 46
  locations, 2 collections, 39 visits.
- **Media:** the legacy `adventure-log_adventurelog_media` volume, 276
  files (85 MB). It went to a local-path volume first, and the same day
  to the NAS folder above (checksums compared).
- **SECRET_KEY:** the legacy key is in `/code/media/.secret_key`. The
  entrypoint reads it from there because `SECRET_KEY` is not set. Keep
  it: API keys made on the legacy app are checked with a hash that uses
  it.
- **Sign-in links:** the Social application was changed from the legacy
  provider (`auth.pcenicni.ca`, slug `adventure-log`) to the one above.
  The six users who had signed in with the legacy authentik were linked
  to the cluster authentik with the subject it sends them
  (`hashed_user_id`), so they keep their accounts. Each one matched a
  cluster authentik user by email (five) or username (one).
- **Accounts with no link (deleted):** four accounts had no OIDC link,
  none of which owned any content: `admin` (the first superuser),
  `AkAdmin` (the legacy authentik admin), and two spam sign-ups from
  2026-05-05 (`ivpgnvrntx`, `qmmvhvmvjj`), made while legacy
  registration was open. They are deleted. 7 users remain, all linked
  to authentik (checked 2026-12-08).
- **Admin:** `akadmin` (the same person as the legacy `AkAdmin`), admin
  through the group in [Admins](#admins).
- **Changed from the legacy app:** registration was open
  (`DISABLE_REGISTRATION=False`) on the legacy app. It is closed now.

The legacy containers are stopped with restart policy `no`, not
deleted. The volumes `adventure-log_postgres_data` and
`adventure-log_adventurelog_media` stay on `192.168.50.140` as a
fallback. The old names redirect to `adventure.nikflix.ca` (path kept)
when their NPM hosts point at Traefik
(`argocd/dev/manifests/ingress-apps/legacy-redirects.yaml`).
