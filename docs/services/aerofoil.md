# Aerofoil (Switch shop)

<p class="lead">How Aerofoil runs: the Nintendo Switch game shop at
<code>shop.nikflix.ca</code> for Tinfoil and CyberFoil, where its data is
on the NAS, and the data that came from the legacy app. For admins.</p>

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
  (`argocd/dev/manifests/aerofoil/`). The image is pinned
  (`docker.io/luketanti/aerofoil:2.6.2` with its digest). Aerofoil is a
  fork of Ownfoil.
- **The image starts as root.** `run.sh` makes the `PUID`/`PGID` user,
  changes the owner of `/app`, then runs the app as that user. `PUID` and
  `PGID` are `1004`, the NAS's `media` user and group, as in the media
  stack. The container keeps only the capabilities for that.
- **At start, `chown` prints "Operation not permitted"** for the NFS
  folders. The NAS squashes root, so root cannot change their owner. This
  is not a problem: the folders already belong to `1004`.
- **Settings are in `/app/config/settings.yaml`**, not in env vars.
  Change them in the web UI (*Settings*), as an admin.
- **Accounts are Aerofoil's own** (admin `admin`, users `Zoe` and
  `gsdavidp`). Tinfoil and CyberFoil send them as HTTP basic auth, so
  there is no authentik in front. The shop is private
  (`shop.public: false`): every request needs an account.
- **Network:** in from Traefik only (port 8465). Out to HTTPS on the
  internet (`argocd/dev/manifests/network-policies/aerofoil.yaml`).
  The download automation (Prowlarr, qBittorrent, SABnzbd) is off in the
  settings. Its Prowlarr address is still the legacy one
  (`192.168.50.120:9696`). Before you turn it on, change it to the
  cluster Prowlarr and add egress to the `media` namespace.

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

- Publish `shop.nikflix.ca` (by hand, as for the other public names): a
  Cloudflare `CNAME` `shop` to `nikflix.ca` (DNS only), an NPM proxy
  host `shop.nikflix.ca` to `http://192.168.10.240:80` (Force SSL, HSTS,
  Let's Encrypt), and a Pi-hole local record to `192.168.60.20`.
- Point the NPM host `shop.pcenicni.ca` (17) at Traefik
  (`http://192.168.10.240:80`), for the redirect.
- Tell the two users (`Zoe`, `gsdavidp`) to change the shop address in
  Tinfoil to `https://shop.nikflix.ca`.
- Connect once from Tinfoil as `admin`, so Aerofoil saves the new
  `Hauth`.
- Optional: set `AEROFOIL_SECRET_KEY` (a SopsSecret). Without it,
  Aerofoil makes a new key at each start, so web UI sessions end when
  the pod restarts. The legacy app did the same.
