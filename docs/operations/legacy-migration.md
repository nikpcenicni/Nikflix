# Legacy stack migration

<p class="lead">The record of every service that moved from the legacy
stack to the cluster: what moved, when, how the data was copied, and what
is left on the legacy hosts. The details of each move are on the page of
that service. This page links to them.</p>

The **legacy stack** is the set of Docker hosts on `mercury` (VLAN 50)
that ran the household services before the cluster: `auth1` (authentik),
`monitor` (Komodo, Tracearr), the arrs VM (the *arr apps, the download
clients, Rewindarr), `media-server` (BookOrbit and others), and the
legacy Seerr (turned off 2026-12-06). Komodo manages the Docker stacks on these hosts. Users
reached them on `*.pcenicni.ca` through Nginx Proxy Manager.

## Summary

All dates are local time (Eastern).

| Service | From (legacy) | To (cluster) | Date | What moved | Legacy copy | Details |
|---|---|---|---|---|---|---|
| Accounts (authentik) | authentik 2026.8 on `auth1` | authentik 2026.11, `auth.nikflix.ca` | 2026-12-05 | 51 users with their password hashes, groups, memberships | Runs until about 2026-12-19 (legacy apps such as Komodo sign in there) | [authentik user migration](authentik-user-migration.md) |
| Jellyfin sign-in | LDAP outpost on `auth1`, LDAPS forwarded from the internet | LDAP outpost in the cluster, `ldaps://ldap.lab.pcenicni.dev:636`, LAN only | 2026-12-05 | Jellyfin's LDAP plugin settings (group **Jellyfin Users**) | Legacy outpost not used; its port forward deleted 2026-12-06 | [Identity: Jellyfin LDAP](../services/identity.md#jellyfin-ldap) |
| Jellyfin address | `jellyfin.pcenicni.ca` | `nikflix.ca` (Jellyfin stays on the Mac Mini) | 2026-12-05 | Seerr, Maintainerr, Tracearr and Rewindarr point at `https://nikflix.ca` | `jellyfin.pcenicni.ca` stays as an alias for 30-60 days | [Public cluster apps](../reference/networking.md#public-cluster-apps-on-nikflixca) |
| Requests (Seerr) | Legacy Seerr (`pcenicni.ca`) | Seerr, `request.nikflix.ca` | 2026-12-05 | 184 requests with requester, date and status; 10 missing users from Jellyfin | Turned off 2026-12-06. `pcenicni.ca` redirects (302) to `request.nikflix.ca` | [Request history](../services/media-stack.md#request-history) |
| Tracearr | Komodo on `monitor` (`192.168.50.110`) | Tracearr, `tracearr.lab.pcenicni.dev` (admins, LAN only) | 2026-12-05 | All data: 5,785 sessions, same server ID | Container stopped, volumes kept | [Tracearr: How it was moved](../services/media-stack.md#how-it-was-moved) |
| Rewindarr | Komodo on the arrs VM | Rewindarr, `rewind.nikflix.ca` | 2026-12-05 | `/app/config` (settings, sign-in secret, caches) | Container stopped; config stays in `/mnt/config/rewindarr`. `rewind.pcenicni.ca` redirects | [Rewindarr](../services/media-stack.md#rewindarr) |
| Books (BookOrbit) | BookOrbit 3.10, Komodo on `media-server` (`192.168.50.150`) | BookOrbit 3.12, `books.nikflix.ca` | 2026-12-05 | PostgreSQL dump, app data, the book-request encryption key; sign-ins relinked to the cluster authentik | Container stopped, volumes kept. `books.pcenicni.ca` redirects | [Books: Data from the legacy app](../services/books.md#data-from-the-legacy-app) |
| Download clients | qBittorrent and SABnzbd on the arrs VM (`192.168.50.120`) | qBittorrent (PIA VPN) and SABnzbd | 2026-12-06 | Usenet servers, switches, seeding and speed limits (through each app's API). Paths and categories use the TRaSH layout, not the legacy paths | Turned off 2026-12-06 | [Download client settings](../services/media-stack-deployment.md#download-client-settings) |
| Indexers (Prowlarr) | Legacy Prowlarr | Prowlarr | 2026-12-06 | 13 indexers (2 Usenet, 11 torrent) with their credentials | Turned off 2026-12-06 | [Prowlarr indexers](../services/media-stack-deployment.md#prowlarr-indexers) |
| Library management | Legacy Sonarr and Radarr | Sonarr, Radarr and their anime instances | 2026-12-06 | The existing library imported: 526 series, 48 anime series, 1,905 movies, 18 anime movies | Turned off 2026-12-06. Only the cluster manages the files now | [Media stack settings](../services/media-stack.md#instances) |
| NAS ownership | Legacy stack writes as `1000:100` | Cluster writes as `media` (`1004:1004`) | 2026-12-06 | Group, folder owners and share permissions on the NAS | Not needed: the legacy stack is turned off | [NAS user and group](../services/media-stack.md#nas-user-and-group) |
| Status page | Status page on `192.168.20.16:8081` (down) | Gatus on a VPS, `status.nikflix.ca` | 2026-12-05 | New checks (nothing copied) | `status.pcenicni.ca` redirects | [Status page](../services/status.md) |
| Live TV (Dispatcharr) | Komodo on the arrs VM, `192.168.50.120:1866` | Dispatcharr, Jellyfin tuner `192.168.10.241:9191`, UI `dispatcharr.lab.pcenicni.dev` | 2026-12-06 | All of `/data` (database, 2,184 channels, plugins, logos); Jellyfin tuner and guide URLs changed | Container stopped, volume kept | [Live TV](../services/media-stack.md#live-tv-dispatcharr) |
| AdventureLog | Split frontend/backend on `192.168.50.140` (`adventure.pcenicni.ca`, `adventure-api.pcenicni.ca`) | AdventureLog 0.14.0, `adventure.nikflix.ca` | 2026-12-07 | PostgreSQL dump (10 users, 46 locations), media (276 files), the legacy `SECRET_KEY`; six sign-ins relinked to the cluster authentik. Registration is now closed and password login is off | Containers stopped (restart `no`), volumes kept. `adventure.pcenicni.ca` and `adventure-api.pcenicni.ca` redirect | [AdventureLog: Data from the legacy app](../services/adventurelog.md#data-from-the-legacy-app) |
| Switch shop (Aerofoil) | Komodo on `media-server` (`192.168.50.150:8465`, `shop.pcenicni.ca`) | Aerofoil 2.6.2, `shop.nikflix.ca` | 2026-12-07 | SQLite database (3 users, 83 titles), settings, keys, TitleDB cache, saves. The game library was already on the NAS (`media/games`). Shop host changed, so Tinfoil users must change the shop address | Container stopped (restart `no`), volumes kept. `shop.pcenicni.ca` redirects when NPM host 17 points at Traefik | [Aerofoil: Data from the legacy app](../services/aerofoil.md#data-from-the-legacy-app) |
| Recipes (Mealie) | Komodo on `192.168.50.140:9925` | Mealie v3.32.0, `recipes.nikflix.ca` | 2026-12-07 | PostgreSQL dump (11 users, 17 recipes, 5 households) and `/app/data`; sign-in moved to the cluster authentik (matched by user name) | Containers stopped (restart `no`), volumes kept | [Household apps](../services/household-apps.md#data-from-the-legacy-apps) |
| Budget (Actual) | Komodo on `192.168.50.140:5006` | Actual 26.12.0, `budget.nikflix.ca` | 2026-12-07 | `/data` (29 users, their budget files); OpenID settings changed to the cluster authentik | Container stopped (restart `no`), volume kept | [Household apps](../services/household-apps.md#actual-budget) |
| AI chat (Open WebUI) | Komodo on `192.168.50.140:11674` | Open WebUI v0.13.5, `ai.nikflix.ca` | 2026-12-07 | `/app/backend/data` (7 users, 286 chats, settings); access now only for the group **Open WebUI Users** | Container stopped (restart `no`), volume kept | [Household apps](../services/household-apps.md#open-webui) |
| IT-Tools | Komodo on `192.168.50.140:1234` | IT-Tools, `tools.lab.pcenicni.dev` (Lab Admins) | 2026-12-07 | Nothing (no data) | Container stopped (restart `no`) | [Household apps](../services/household-apps.md#it-tools) |
| m3u-editor | Komodo on the arrs VM, `192.168.50.120:36400` | Removed 2026-12-06 after the move: nothing used it (no consumer, last viewer activity 2026-05-13, playlist refresh failing) | 2026-12-06 | - | Container stopped, volumes kept | [Live TV](../services/media-stack.md#live-tv-dispatcharr) |

New services with no legacy version (not migrations): Help Desk, Gotify,
n8n, listmonk and the users' dashboard. See [Services](../services/index.md).

## How each move was done

The stateful moves (Tracearr, Rewindarr, Books) used the same steps. Use
them again for the next service:

1. **Deploy the app in the cluster at 0 replicas.** It cannot start on an
   empty volume and create a new, empty database.
2. **Stop the legacy container** and set its restart policy to `no`, so
   nothing writes to the data during the copy. Do not delete it.
3. **Copy the data.** Stream Docker volumes into the PVC with
   `tar --numeric-owner` from a helper pod, or `pg_dump` the database and
   restore it. Compare file counts or row counts.
4. **Keep the secrets that encrypt data.** For example, BookOrbit's
   `BOOK_REQUEST_ENCRYPTION_KEY` stayed the legacy key, or the stored
   credentials could not be read.
5. **Set replicas to 1** and check the data: session counts, users,
   server IDs. Make sure that no setup wizard shows.
6. **Change the URLs inside the app** that pointed at legacy services
   (Jellyfin, Seerr, Tracearr, the legacy authentik).
7. **Publish the new name** (Cloudflare CNAME, Nginx Proxy Manager host,
   Pi-hole record), and redirect the old `*.pcenicni.ca` name in Traefik
   (`argocd/dev/manifests/ingress-apps/legacy-redirects.yaml`).
8. **Keep the stopped legacy copy** as a fallback. Delete it later (see
   [Retire the legacy stack](#retire-the-legacy-stack)).

Problems found on the way:

- **Image `VOLUME`s on Talos.** The Tracearr image declares its data
  paths as `VOLUME`s. containerd puts an empty volume over each one, also
  over the PVC, so the app started on an empty database. The fix is a
  copy of the image without the `VOLUME` entries, in Harbor
  (`scripts/registry/strip_volumes.py`). Check every new image for
  `VOLUME`s before you move data into it.
- **Sign-in links.** BookOrbit users who had signed in through the legacy
  authentik were linked again to the cluster authentik by their subject
  ID, so they kept their accounts.
- **No subPath on local-path.** m3u-editor (later removed) first mounted one PVC with
  three subPaths. On Talos the kubelet cannot see the local-path folders,
  so it made the subPaths in its own filesystem and the app started on a
  new, empty database. Use one PVC per folder.
- **Requests written directly.** The Seerr requests were written into
  Seerr's database, so Seerr did not send them to Sonarr and Radarr
  again. A backup of the database before the import is on Seerr's volume.

## Legacy names

The old `*.pcenicni.ca` names that now point at the cluster:

| Old name | Now |
|---|---|
| `pcenicni.ca` | Redirect to `request.nikflix.ca` |
| `books.pcenicni.ca` | Redirect to `books.nikflix.ca` |
| `rewind.pcenicni.ca` | Redirect to `rewind.nikflix.ca` |
| `status.pcenicni.ca` | Redirect to `status.nikflix.ca` (NPM redirection host) |
| `jellyfin.pcenicni.ca` | Alias of `nikflix.ca` (no redirect: Jellyfin apps do not follow redirects) |
| `auth.pcenicni.ca` | Redirects to `auth.nikflix.ca` (since 2026-12-07) |

The full inventory, with the names that have no cluster version, is in
[Networking: Legacy names](../reference/networking.md#legacy-names).

## What still runs on the legacy stack

On 2026-12-06:

| Host | Still running | Stopped, kept as a fallback |
|---|---|---|
| `auth1` (`192.168.50.190`) | Legacy authentik, no longer public (only Bambuddy's old sign-in; stops when Bambuddy is moved to the cluster authentik) | Komodo Periphery (stopped 2026-12-07) |
| `monitor` (`192.168.50.110`) | Nothing (checked 2026-12-07) | Komodo Core, its MongoDB and Periphery (stopped 2026-12-07, restart `no`, volumes kept); Tracearr container and volumes |
| arrs VM (`192.168.50.120`) | Nothing that answers on the app ports (checked 2026-12-06). The VM itself is up | The legacy *arr apps and download clients (turned off 2026-12-06); Rewindarr (config in `/mnt/config/rewindarr`); Dispatcharr and m3u-editor (stopped 2026-12-06, volumes kept); Shelfmark |
| `192.168.50.140` | Komodo Periphery only, to stop (checked 2026-12-07; OpenGym was not running there) | AdventureLog, Mealie (and its PostgreSQL), Actual Budget, Open WebUI, IT-Tools (all stopped 2026-12-07, restart `no`); volumes `adventure-log_*`, `mealie_mealie-data`, `mealie_mealie-pgdata`, `actual-budget_actual-budget`, `openweb-ui_open-webui`, and an old `grocy_grocy` |
| `media-server` (`192.168.50.150`) | Komodo Periphery only, to stop (checked 2026-12-07: no `jellyfin-dev`, no Pangolin site) | BookOrbit (volumes `bookorbit-data`, `bookorbit-postgres-data`); Aerofoil (stopped 2026-12-07; volumes `aerofoil_config`, `aerofoil_data`, `aerofoil_conversion_tmp`); empty Komodo stacks |

## Open decisions

- **Legacy services with no cluster version** (decided 2026-12-07: retire,
  not move): Shelfmark (stopped; BookOrbit's book requests replace it),
  Bambuddy (`192.168.50.130`, 3D printer; disable its public NPM host 6),
  Komodo (stopped 2026-12-07). Bambuddy stays on `192.168.50.130` until
  it moves to its own Pi. `jellyfin-dev` was already gone.

## Retire the legacy stack

Do these in order. Each item is also on the [Roadmap](../roadmap.md).

1. The legacy download clients and *arr apps are turned off (done
   2026-12-06). Next, delete the
   [legacy folders](../services/media-stack.md#legacy-folders) on the NAS.
   Do not start the legacy apps again: they would change the files that
   the cluster now manages.
2. The legacy Seerr is turned off (done 2026-12-06). `pcenicni.ca`
   redirects to `request.nikflix.ca`.
3. About 2026-12-19, when Jellyfin sign-ins have had no problems for two
   weeks: stop the legacy authentik on `auth1`, and point the
   `auth.pcenicni.ca` NPM host at Traefik.
4. Delete the stopped copies: Tracearr on `monitor`, Rewindarr,
   Dispatcharr and m3u-editor on the arrs VM, BookOrbit and Aerofoil on `media-server`, AdventureLog, Mealie, Actual Budget, Open WebUI and IT-Tools on `192.168.50.140`, with their Komodo stacks and volumes.
5. The disabled NPM hosts and the hosts of retired services are deleted
   (done 2026-12-07). Next, set NPM's default site to 404.
6. After 30-60 days, remove the `jellyfin.pcenicni.ca` alias. Check the
   NPM logs first.
7. When nothing is left on a legacy host, shut it down.
