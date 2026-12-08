# Aerofoil (Switch shop)

<p class="lead">How Aerofoil runs: the Nintendo Switch game shop at
<code>shop.nikflix.ca</code> for Tinfoil and CyberFoil, where its data is
on the NAS, and the data that came from the legacy app. For admins.</p>

Users' guide (Help Desk knowledge base, signed-in users only): *Installing Switch games from the shop with CyberFoil* (category *Games*). The dashboard (`dash.nikflix.ca`) has a Switch shop tile in the group *Games*.

## Architecture

```mermaid
flowchart LR
  U["Switch: Tinfoil, CyberFoil<br/>Browser: web UI"] --> NPM["Nginx Proxy Manager<br/>shop.nikflix.ca"]
  NPM --> T["Traefik"] --> A["Aerofoil"]
  A -->|"NFS"| G[("NAS media/games:<br/>game library")]
  A -->|"NFS"| S[("NAS media/aerofoil:<br/>saves, uploads, conversion")]
  A --> L[("local-path:<br/>database, settings, keys,<br/>TitleDB")]
  B["CronJob aerofoil-backup<br/>every 6 hours"] --> L
  B -->|"NFS"| K[("NAS media/aerofoil/backup")]
  A -->|"HTTPS"| NET["TitleDB (GitHub),<br/>icons, GeoIP"]
```

- **Aerofoil** runs in the `aerofoil` namespace
  (`argocd/dev/manifests/aerofoil/`). The image is our fork,
  [nikpcenicni/AeroFoil](https://github.com/nikpcenicni/AeroFoil)
  (`ghcr.io/nikpcenicni/aerofoil`, pinned to a `sha-` tag with its
  digest). The fork adds authentik sign-in (OIDC), app passwords and
  security fixes to luketanti/aerofoil, itself a fork of Ownfoil. Until
  2026-12-08 the image was `docker.io/luketanti/aerofoil:2.6.2`.
- **It runs as `1004:1004`**, the NAS's `media` user and group, as in
  the media stack, with no capabilities. The Deployment starts
  `python /app/app.py` directly, not the image's `run.sh`: `run.sh` (as
  root) changes the owner of `/app/data` and stops at the first error,
  and the NAS squashes root, so it fails on the NFS folders. All files on
  the volumes already belong to `1004`.
- **Settings are in `/app/config/settings.yaml`**, not in env vars.
  Change them in the web UI (*Settings*), as an admin.
- **Sign-in is authentik (OIDC)** on the web: see
  [Sign-in](#sign-in). Tinfoil and CyberFoil cannot use SSO; they send
  an **app password** (made on the web, *Profile*) as HTTP basic auth.
- **New accounts are self-service:** users ask in Help Desk (*Access to
  an app*, *Switch shop*); after an admin approves, n8n adds them to the
  authentik group **Switch Shop Users**, and their first sign-in creates
  the shop account (see
  [Switch shop accounts](help-desk-requests.md#switch-shop-accounts)).
- **`n8n-automation`** is an Aerofoil admin (it must be, to approve
  title requests). Its password is in the SopsSecret `n8n-aerofoil` (n8n
  namespace). n8n reaches Aerofoil on port 8465 (NetworkPolicies
  `allow-n8n-ingress` in `aerofoil.yaml`, `allow-egress` in `n8n.yaml`). The shop is private
  (`shop.public: false`): every request needs an account.
- **Network:** in from Traefik only (port 8465). Out to HTTPS on the
  internet, and to Prowlarr (9696), qBittorrent and SABnzbd (8080) in the
  `media` namespace
  (`argocd/dev/manifests/network-policies/aerofoil.yaml`; the other side
  is `allow-aerofoil-requests` in `media.yaml`). See
  [Requests and downloads](#requests-and-downloads).

## Sign-in

| Item | Value |
|---|---|
| authentik | Application **Switch shop** (slug `aerofoil`), provider **Switch shop**, in the blueprint in `argocd/dev/values/authentik-values.yaml`. Redirect URI `https://shop.nikflix.ca/login/oidc/callback` (strict). Only **Switch Shop Users** and **Lab Admins** may sign in (policy bindings) |
| Client | `AEROFOIL_OIDC_CLIENT_ID`/`_SECRET` in the Secret `aerofoil-oidc`, the same values as `authentik-aerofoil` (both in `argocd/dev/manifests/secrets/aerofoil-oidc.yaml`). `AEROFOIL_SECRET_KEY` there keeps sessions across restarts |
| Env | `AEROFOIL_OIDC_ENABLED`, `_ISSUER` (`https://auth.nikflix.ca/application/o/aerofoil/`), `_REDIRECT_URI`, `_SCOPES`, `_DISPLAY_NAME` (button *Sign in with Nikflix*) in the Deployment. Fields set by env are read-only in the web UI |
| Group mapping | The `oidc` block of `/app/config/settings.yaml` (it has no env vars): **Lab Admins** = admin, **Switch Shop Users** = shop, only users in one of them may sign in (`require_group`), accounts are made at the first sign-in (`auto_provision`). Change it in *Settings › Authentication*. Mapping runs at each sign-in |
| Matching | By authentik's issuer and subject (the hashed user id), never by user name or email. An SSO user whose user name is taken gets a numbered name (for example `Zoe2`) |
| Local passwords | **Off** (2026-12-08). The sign-in page shows only *Sign in with Nikflix* (`allow_local_login: false`); admins can still sign in with a password at `/login?local=1` (the recovery admin `admin`, and `n8n-automation`, which signs in this way). Shop clients must use app passwords: account passwords are refused (`disable_local_basic_auth: true`). Aerofoil has no setting that turns off local sign-in for admins too |
| Network | The pod reaches `auth.nikflix.ca` through Nginx Proxy Manager (CoreDNS sends the name to `192.168.60.20`; egress rule in `network-policies/aerofoil.yaml`) |

Accounts on 2026-12-08:

- `admin` (local, the recovery admin; password in Aerofoil only) and
  `n8n-automation` (local, service account). Keep at least one local
  admin: a local admin is the way in when authentik is down. The Switch
  that used `admin`'s account password in CyberFoil now needs the app
  password `admin-switch-…` (label *Switch*, shop only, made
  2026-12-08).
- `akadmin`, `Zoe` and `gsdavidp`: **SSO-only**. They were linked to
  their authentik accounts when SSO was turned on (so they kept their
  shop accounts), then switched to SSO-only: their old passwords were
  replaced with random ones and no longer work, on the web or in shop
  clients. No Switch had ever used them (Aerofoil's access history had
  no CyberFoil or Tinfoil sign-ins for them). A Switch needs an app
  password from *Profile*. Copies of the database from before each step
  are on the config volume: `aerofoil.db.before-oidc-link` and
  `aerofoil.db.before-sso-only`.

Old account passwords cannot become app passwords: Aerofoil keeps only
scrypt hashes of account passwords and SHA-256 hashes of app passwords,
and an app password's user name is never an account's user name.

Removing someone from **Switch Shop Users** stops their web sign-in, but
their **app passwords keep working** until they expire or are revoked.
Revoke them, or freeze the account, in Aerofoil (*Users*).

## Storage

All data that cannot be made again is on the NAS. The SQLite database is
on the node because SQLite does not belong on NFS, and a copy goes to the
NAS every 6 hours.

| Path in the pod | Where | Contents |
|---|---|---|
| `/games` | NAS, NFS `192.168.50.105:/export/media/games` | The parent of all ROMs: `roms/switch`, `roms/wii`, `bios`. Aerofoil's library is only `/games/roms/switch` (setting `library.paths`): one folder for each title (290 files, about 310 GB), next to mods, cheats and save data. Library maintenance works only inside the library, so `roms/wii` and `bios` are not changed |
| `/app/data/saves` | NAS, `media/aerofoil/saves` | Save sync |
| `/app/data/tmp` | NAS, `media/aerofoil/tmp` | Web uploads. A game of many GB goes here before it goes into the library, so it never fills the node |
| `/app/conversion-tmp` | NAS, `media/aerofoil/conversion-tmp` | Staging for NSP/NSZ conversion. Not used today: the setting `library.conversion_staging_dir` is empty, so conversion writes next to the source file |
| `/app/config` | `local-path` PVC `aerofoil-config` (1 GiB) | `aerofoil.db` (users, library, title requests), `settings.yaml`, `keys.txt` (the Switch keys) |
| `/app/data` | `local-path` PVC `aerofoil-data` (5 GiB) | TitleDB and its indexes, the icon and banner cache. Aerofoil downloads or makes all of it again if it is lost |

The `media/aerofoil` folders belong to `1004:1004`. If you make them
again, make them from a pod that runs as `1004`.

### Backup of the config

The CronJob `aerofoil-backup` (`backup.yaml`) runs at minute 17 of every
sixth hour. It writes to `media/aerofoil/backup/<date>/`:

- `aerofoil.db`: a consistent copy made with SQLite's backup API, while
  the app runs. The job checks it with `PRAGMA integrity_check`.
- `settings.yaml` and `keys.txt`.

There is one folder for each day. A later run on the same day replaces
it. The job deletes folders that are older than 14 days. To run it now:

```sh
kubectl -n aerofoil create job --from=cronjob/aerofoil-backup aerofoil-backup-manual
```

To restore:

1. Scale the Deployment to 0. ArgoCD self-heals, so set
   `replicas: 0` in `deployment.yaml` through a PR, or pause the
   ArgoCD sync of `aerofoil` first.
2. Start a pod that runs as `1004` and mounts the `aerofoil-config`
   PVC and `/export/media/aerofoil`.
3. Copy the three files from `backup/<date>/` into the PVC.
4. Delete the pod, and set the replicas back to 1.

## Requests and downloads

Set up on 2026-12-07. The settings are in `settings.yaml` (`downloads`),
on the `aerofoil-config` volume, not in git. Change them in the web UI
(*Settings*, *Downloads*).

```mermaid
flowchart LR
  U["User: Requests page"] --> R["Request (open)"]
  R -->|"admin: Search"| P["Prowlarr"]
  J["Every 5 minutes:<br/>missing updates"] --> P
  P -->|"torrent"| Q["qBittorrent<br/>category aerofoil"]
  P -->|"NZB"| S["SABnzbd<br/>category aerofoil (High)"]
  Q --> TQ[("NAS torrents/aerofoil")]
  S --> TS[("NAS usenet/complete/aerofoil")]
  TQ --> A["Aerofoil: identify, move into<br/>/games/roms/switch/&lt;Title&gt;/…"]
  TS --> A
```

- **Requests:** a user requests a title on the *Requests* page (titles
  that are already in the library cannot be requested). Aerofoil itself
  only records the request. The n8n workflow **Games: approve shop
  requests** approves them: see [Request auto-approval](#request-auto-approval).
  An admin can still search and queue by hand on the *Requests* page, or
  deny a request (n8n leaves denied requests alone).
- **Updates:** every 5 minutes (`downloads_update_job`) Aerofoil looks
  for a newer update for each game in the library (from TitleDB), searches
  Prowlarr, and queues the best match. It checks the file list of a
  torrent before it keeps it, and removes the torrent if it holds no
  matching update.
- **Import:** every 30 seconds Aerofoil asks both clients for finished
  downloads in the category `aerofoil`, reads them from the NAS at the
  same path the client reports (`/data/torrents`, `/data/usenet`, mounted
  read-write), identifies them, and moves them into the library with the
  naming template. Then it removes the torrent. The next maintenance run
  deletes the older update of the same game.

| Setting | Value |
|---|---|
| `downloads.enabled` | `true` |
| Prowlarr | `http://prowlarr.media.svc.cluster.local:9696`, its API key. Timeout 60 s (the default 15 s was too short when an indexer is slow) |
| Indexers (`prowlarr.indexer_ids`) | The six with console categories: NzbPlanet (1), NZBgeek (2), Knaben (5), LimeTorrents (6), The Pirate Bay (8), TorrentDownload (9). Not the anime, movie and archive indexers |
| Categories (`prowlarr.categories`) | Empty (all). Switch releases are often not in a console category |
| Blacklist terms | `xbox`, `xbox360`, `ps3`, `ps4`, `ps5`, `wiiu`, `wii u`, `3ds` (Prowlarr returned Xbox 360 Pikmin for Pikmin) |
| qBittorrent | `http://qbittorrent.media.svc.cluster.local:8080`, no user name or password (it trusts the pod network), category `aerofoil` (save path `/data/torrents/aerofoil`), at least 2 seeders |
| SABnzbd | `http://sabnzbd.media.svc.cluster.local:8080`, its API key, category `aerofoil` (folder `aerofoil`, priority High) |

The categories were made in qBittorrent and SABnzbd through their APIs;
they are in each app's own config, not in git (see
[Download clients](media-stack.md#download-clients)).

Known behaviour:

- **Usenet works best.** On the first run, NZBgeek and NzbPlanet had
  the Switch updates (scene groups such as `NSW-SUXXORS`, `NSW-VENOM`).
  The public torrent sites had few seeders, and Prowlarr could not resolve
  some LimeTorrents links ("Failed to resolve download URL").
- **Wrong picks:** Aerofoil once queued a Splatoon 2 torrent for a
  Splatoon 3 update. It was removed by hand. Check the qBittorrent
  category `aerofoil` now and then.
- **Incomplete NZBs:** SABnzbd aborts a post with missing articles
  ("Aborted, cannot be completed"). Aerofoil searches again on a later
  run.
- **"UNIQUE constraint failed: files.filepath"** in the log after an
  import: the folder watcher and the import scan add the same new file at
  the same time. The file is in the database once; no action is needed.
- **The log shows the Prowlarr API key** in download URLs
  (`.../download?apikey=...`). Aerofoil logs them as they are; Loki keeps
  them.

First run (2026-12-07): the Hello Mario v2.0.0, Hello Yoshi and Pikmin 3
Deluxe updates came through SABnzbd and were imported (293 files).

### Request auto-approval

The n8n workflow **Games: approve shop requests** (every 15 minutes,
`scripts/n8n/build_workflows.py`, `GAMES_APPROVE_JS`) signs in to
Aerofoil as `n8n-automation` and:

1. Lists all requests (`/api/requests?all=1`). This also makes Aerofoil
   close every request whose title is now in the library.
2. For each **open** request, searches through Aerofoil's own request
   search (`/api/requests/search`: Prowlarr with the indexers, blacklist
   and seeder rules above), and picks a release:
    - a Switch release: `NSW`, `NSP`, `NSZ`, `XCI`, `XCZ` or the title id
      in its name (the word *Switch* alone is not enough: PC repacks say
      "Switch Emulators");
    - no PC, emulator, repack, video or e-book release;
    - every word of the game's name (or its title id) in the release
      name, so *Splatoon 3* does not take *Splatoon 2*;
    - not an update-only or DLC-only pack (a bundle such as
      "NSP + Update + DLCs" is fine), and at least 20 MB;
    - Usenet first, then the torrent with the most seeders.
3. Queues it (`/api/downloads/queue`, as the *Queue* button). Aerofoil's
   download job imports it, and the request closes.

At most 5 downloads each run. If the request is still open 24 hours
after its download, it takes the next release (not one it tried), 3 at
most; then one Gotify push (*Media*) asks a person to look. A request
with no matching release is searched again every 6 hours. Each run that
did something sends one *Media* push (*Switch shop requests*). When a
queued request closes, each requester gets a *My requests* push in their
Gotify *Nikflix* app, if their shop user name is their Nikflix user name
(accounts made through Help Desk) and they use notifications.

Checked against live searches on 2026-12-07: Rhythm Heaven Groove →
`NSW-HR` (Usenet), Pikmin 4 → `NSW-VENOM`, Splatoon 3 → `[NSP]`
(torrent); none for Stardew Valley (only updates and PC builds), Mario
Kart 8 Deluxe and Hades. What the workflow remembers per request is in
its n8n static data.

## Shop address and Tinfoil

Aerofoil accepts shop requests over HTTPS for one name only, the setting
`shop.host` (`shop.nikflix.ca`). Tinfoil also sends a host hash
(`Hauth`). Aerofoil compares it with `shop.hauth`.

- A Tinfoil request for another name gets the error "Incorrect URL".
  Thus the old name `shop.pcenicni.ca` cannot work for Tinfoil, also
  through the redirect. **Each user must change the shop address on
  the console** to `https://shop.nikflix.ca`.
- `shop.hauth` was emptied at the move, because the hash is different
  for each name. Until it is set, Aerofoil does not check the hash.
  **Connect to the shop once from Tinfoil with the `admin` account.**
  Aerofoil then saves the new hash.

Aerofoil trusts `X-Forwarded-For` from the pod network (`10.244.0.0/16`,
Traefik) and from Nginx Proxy Manager (`192.168.60.20/32`)
(`security.trust_proxy_headers`, `security.trusted_proxies`). Thus the
IP lockout (5 failed sign-ins in 10 minutes) and the access log use the
real client IP. On the legacy app, all clients had the IP of Nginx Proxy
Manager, so one user with a bad password could lock out all users.

## Library maintenance

`library.auto_maintenance` is on. Every 12 hours (and at each start)
Aerofoil moves each game file it recognises into the naming templates at
the top of the library, `/games/roms/switch`, and deletes old updates (`maintenance_delete_updates`):

- `<Title> [<title id>]/Base/` for the base game
- `<Title> [<title id>]/Updates/v<version>/` for updates
- `<Title> [<title id>]/DLC/<name> [<app id>]/` for DLC

`media/games` belongs to `media:media` (`1004:1004`, `2775`) since
2026-12-07, so the moves work. Before that, the top folder belonged to
`root:users` (`2755`) and every move failed with "Permission denied", on
the legacy app too.

The first run (2026-12-07) sorted the library: 83 title folders. At that
time `/games` was all of `media/games`, so the folders went to its top,
and the run deleted the empty `bios` folder (maintenance deletes empty
folders in the library). The same day the 83 folders were moved into
`roms/switch` (app stopped; the paths in the pod stayed the same, so the
database did not change), and `bios` was made again. Then `/games` became
all of `media/games` again and the library path became `/games/roms/switch`:
`libraries.path` and the 290 `files.filepath` rows in the database were
changed with SQL while the app was stopped (a copy from before is
`media/aerofoil/backup/aerofoil-before-repath-2026-12-07.db`). The next
scan found 290 files, 0 new, 0 removed. The library went from 391 to 290 files (314 GB to 308 GB).
The 101 files that went were second copies of a DLC or game that stays in
the library at the same version, for example the same DLC as NSP and as
NSZ. No title or version was lost (compared with the backup from before
the run). During the run, one library scan stopped with
`UNIQUE constraint failed: files.filepath`, because the files moved under
it. After the run the database and the disk agree.

Next to the title folders, `roms/switch` also holds what Aerofoil does not
serve: mods (`atmosphere/contents/...`, for example the Jackbox and Kirby
translation mods), cheats and save data, about 34 GB. Aerofoil leaves
them where they are. Do not keep empty folders in `roms/switch`:
maintenance deletes them.

## Planned: OIDC sign-in

Aerofoil has no OIDC: users have a shop account apart from their Nikflix
account, n8n makes it, and the password goes out in the ticket reply. The
plan ([Roadmap](../roadmap.md), *Platform*) is a custom build of
Aerofoil:

- **Web UI:** sign in with authentik (OIDC). Members of **Switch Shop
  Users** get shop access; an `... Admins` group gets Aerofoil admin.
- **Tinfoil and CyberFoil:** they can send only a user name and password
  (HTTP basic auth), so each user still needs a shop password. The user
  makes it on the web after the OIDC sign-in (an app password), not an
  admin or n8n.
- **Then:** the Aerofoil part of *Helpdesk: Access to an app*, the
  `n8n-automation` account and the SopsSecret `n8n-aerofoil` go away, and
  removing someone from the group ends their access.
- **Build:** a fork on Forgejo, the image in Harbor, pinned in
  `deployment.yaml`. The data volumes stay. Merge each upstream release.

## Data from the legacy app

On 2026-12-07 the legacy Aerofoil was moved into the cluster. The legacy
app was the Komodo stack `aerofoil` on `media-server` (`192.168.50.150`,
image `luketanti/aerofoil:latest`, v2.6.0), at `shop.pcenicni.ca`
(port 8465).

1. The legacy container was stopped first, so the SQLite database did
   not change during the copy.
2. **Config:** the volume `aerofoil_config` (`aerofoil.db`,
   `settings.yaml`, `keys.txt`) went to `aerofoil-config`. The SHA-256
   sums are the same on both sides.
3. **Data:** the volume `aerofoil_data` (TitleDB, caches; 515 MB) went
   to `aerofoil-data`, and its `saves` folder to `media/aerofoil/saves`.
   It had one empty folder, `admin`. 381 files in total.
4. **Library:** not copied. It was already on the NAS.
5. **Settings changed** for the cluster: `library.paths` to
   `/games/roms/switch` (it was `/games`), `shop.host` to
   `shop.nikflix.ca`, `shop.hauth` emptied, `security.trust_proxy_headers`
   on with `trusted_proxies` (see above).

Aerofoil 2.6.2 started on the legacy database with no migration. The
first scan found the same library: 391 files, 0 new, 0 removed, 83
titles, 3 users.

The legacy container is stopped with restart policy `no`, not deleted.
The volumes `aerofoil_config`, `aerofoil_data` and
`aerofoil_conversion_tmp` stay on `media-server` as a fallback.
`shop.pcenicni.ca` redirects to `shop.nikflix.ca` (path kept) when its
NPM host (17) points at Traefik
(`argocd/dev/manifests/ingress-apps/legacy-redirects.yaml`).

## Open items

- Tell the two users (`Zoe`, `gsdavidp`) to change the shop address in
  Tinfoil to `https://shop.nikflix.ca`.
- Connect once from Tinfoil as `admin`, so Aerofoil saves the new
  `Hauth`.
- Optional: set `AEROFOIL_SECRET_KEY` (a SopsSecret). Without it,
  Aerofoil makes a new key at each start, so web UI sessions end when
  the pod restarts. The legacy app did the same.
