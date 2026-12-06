# Media stack deployment

<p class="lead">How the media apps are deployed on the cluster: charts,
NAS storage, the VPN for torrents, and the authentik forward-auth in front
of them. For the settings inside each app, see
<a href="../media-stack/">Media stack settings</a>. For the design, see the
<a href="../../reference/architecture/media-stack/">media stack architecture</a>.</p>

`seerr`, `sonarr`, `radarr`, `sonarr-anime`, `radarr-anime`, `prowlarr`,
`qbittorrent`, `sabnzbd`, `bazarr`, `bazarr-anime`, and `profilarr` (all in the `media` namespace) are the Talos-side
half of [docs/architecture/media-stack.md](../reference/architecture/media-stack.md).
Jellyfin itself runs on a Mac Mini outside the cluster and outside this
GitOps tree entirely - see that doc for why. All eleven Applications use the
generic [bjw-s/app-template](https://github.com/bjw-s-labs/helm-charts)
chart, since none of these images ship an official Helm chart.

## Storage: NAS, not Longhorn

Each app's own config (SQLite databases, settings) uses a small `local-path`
PVC, the same stand-in every other dev-cluster app uses - see
[Applications brought under GitOps](https://github.com/nikpcenicni/Nikflix/blob/main/argocd/README.md#applications-brought-under-gitops).
Longhorn is deliberately not part of this: see
[talos.md's storage section](../reference/architecture/talos.md#storage-longhorn-on-dedicated-per-node-ssds)
and its Open Questions for why Longhorn stays deferred until real per-node
SSDs are working.

The shared library and download-staging areas are NFS mounts straight to
the NAS - `sonarr-values.yaml`, `radarr-values.yaml`, `bazarr-values.yaml`,
`qbittorrent-values.yaml`, and `sabnzbd-values.yaml` each declare these as
`persistence.<name>.type: nfs` entries (chart-native, no PVC/StorageClass
involved). The NFS server is `192.168.50.105` - an old NAS on VLAN 50
(OpenMediaVault), standing in until the target-state NAS (the MS-03 on VLAN 10, per
[media-stack.md](../reference/architecture/media-stack.md#storage-shared-nas-library))
is built. This NAS already had an existing layout from a prior *arr setup,
so the mounts follow that instead of media-stack.md's simpler
`downloads/`+`library/` split:

The layout follows the [TRaSH Guides](https://trash-guides.info/File-and-Folder-Structure/):
every container sees the NAS under `/data`, so a path reported by a
download client is the same path in Sonarr/Radarr (no remote path
mappings).

| NFS export (OMV `/export/*` alias, not the raw `/srv/mergerfs/...` path) | Mounted at | In |
|---|---|---|
| `/export/torrents` | `/data/torrents` | qbittorrent, sonarr, radarr, both anime instances |
| `/export/usenet` | `/data/usenet` | sabnzbd, sonarr, radarr, both anime instances |
| `/export/media` | `/data/media` | sonarr, radarr, both anime instances, bazarr, bazarr-anime |

```
data
├── torrents        (qBittorrent categories: tv, movies, music, books)
│   ├── books  ├── movies  ├── music  └── tv
├── usenet
│   ├── incomplete
│   └── complete    (SABnzbd categories: tv, movies, music, books)
│       ├── books  ├── movies  ├── music  └── tv
└── media           (shared library roots)
    ├── books  ├── movies  ├── music  └── tv
```

**Hardlinks need one NAS change.** The three shares are separate NFS
exports, so an import is a full copy, not a hardlink. They all live
under the same directory on the NAS (`/srv/mergerfs/Pool/Data`). Add an
OMV shared folder + NFS export for that parent directory (e.g.
`/export/data`, same client network and options as the others), then
replace the three mounts in `sonarr`/`radarr`/`qbittorrent`/`sabnzbd`/
`bazarr`-values.yaml with one `/data` mount (download clients can keep
mounting only their subfolder). App settings stay as they are.

Sonarr and Radarr each mount all three, since either can import from
either download client, then move the finished file into `/media` (see
[media-stack.md's storage section](../reference/architecture/media-stack.md#storage-shared-nas-library)
for why the design moves completed downloads into the library instead of
hardlinking them). Sonarr's and Radarr's root folders are the shared
library: `/data/media/tv` and `/data/media/movies`. `192.168.10.0/24` (the Talos VMs'
actual network) is already permitted on all three exports per
`/etc/exports` on the NAS - confirm against that file directly if a mount
ever fails unexpectedly.

`PUID`/`PGID` on every container are `1004`/`100` today: the NAS's
`media` account and the shared `users` group. `UMASK=002` keeps new files
group-writable. The target is a dedicated `media` group (`1004`), used by
this stack and the legacy stack. The OpenMediaVault steps (create the user
and group, fix ownership, change `PGID`, move the legacy stack) are in
[Media stack settings: NAS user and group](media-stack.md#nas-user-and-group).

## Sharing the NAS with another media stack

Another media stack (outside this cluster) also downloads into these
shares and manages the existing library. Both stacks use the same TRaSH
folders. Things to know:

- Dev's Sonarr/Radarr use the shared library roots but have **not**
  imported the existing shows/movies (793 and 2,542 unmapped folders on
  2026-12-04). Importing hands dev control of those files (renames,
  upgrades, deletes - and Maintainerr's rules), so only do it once the
  other stack stops managing them.
- The other stack's SABnzbd uses `usenet/completed`; dev uses
  `usenet/complete` per the TRaSH layout.

Folder and category settings live in each app's own config (PVC), not
in git:

| App | Setting |
|---|---|
| qBittorrent | default save path `/data/torrents`, automatic torrent management on, categories `tv`/`movies`/`music`/`books` |
| SABnzbd | `/data/usenet/incomplete`, `/data/usenet/complete`, categories `tv`/`movies`/`music`/`books` |
| Sonarr / Radarr | root `/data/media/tv` / `/data/media/movies`; qBittorrent + SABnzbd download clients, category `tv` / `movies` |
| Seerr | Sonarr/Radarr servers defaulting to those roots, profile 1080p Balanced |
| Sonarr naming (TRaSH, Plex/Emby id style - matches the existing library) | series `{Series TitleYear} {tvdb-{TvdbId}}`, `Season {season:00}`, standard/daily/anime episode formats from TRaSH (anime: absolute number, bit depth, audio languages), multi-episode *Prefixed Range*, smart colon replacement |
| Radarr naming (TRaSH) | folder `{Movie CleanTitle} ({Release Year}) {tmdb-{TmdbId}}`, file with `{tmdb-}`, `{edition-}`, custom formats, quality, HDR, audio, codec, release group |
| Sonarr / Radarr media management | rename on, import extra files (`srt`), propers/repacks *Do not prefer* (custom formats decide), hardlinks preferred (copies until the single `/data` export exists) |
| Anime roots | Sonarr `/data/media/anime`. Radarr `/data/media/movies-anime` is **not added yet**: the NAS folder is `root:root 755`. Fixed by the [NAS user and group](media-stack.md#nas-user-and-group) steps; then add the root folder |

### Download client settings

Copied from the legacy stack (arrs VM) on 2026-12-06, through each app's
API. They are stored on each app's PVC, not in git. Paths and categories
stay on the TRaSH layout above, not the legacy paths.

| App | Setting |
|---|---|
| SABnzbd servers | `news.newsdemon.com` and `news.eweka.nl`, port 563, SSL, 50 connections each, priority 0. The account credentials are only in SABnzbd's config. |
| SABnzbd switches | direct unpack on, flat unpack on, duplicate and smart-duplicate detection *Tag job* (`4`), safe filenames on, SFV check off, NZB backup folder `nzb-backup`, the legacy unwanted-extensions list (action: none) |
| qBittorrent | upload limit 1 MiB/s including overhead, seeding stops at ratio 0, category paths in manual mode, removing a torrent deletes its files |
| SABnzbd host whitelist | `sabnzbd.lab.pcenicni.dev`, `sabnzbd.media.svc.cluster.local`, `sabnzbd.media.svc`, `sabnzbd.media`, `sabnzbd` (Config > Special). SABnzbd rejects every other Host header with "Hostname verification failed". Add a name before you add a new ingress host. |
| SABnzbd article cache | `256M`. The default (~957M) with 100 connections got SABnzbd OOM-killed at its old 1 GiB limit; the limit is now 2 GiB. |
| qBittorrent VPN | PIA region `CA Toronto` (`SERVER_REGIONS` in `qbittorrent-values.yaml`) |

Not copied: legacy SABnzbd `permissions = 777` (this stack uses
`UMASK=002`), its 1 GB article cache (see the 256M row above), and the
legacy Transmission client (disabled in every legacy arr app).

### Prowlarr indexers

Copied from the legacy Prowlarr on 2026-12-06 (its database, through the
new Prowlarr's API). Credentials are only in Prowlarr's own database.
All use the *Standard* app profile and priority 25, and Prowlarr syncs
them to the four Sonarr and Radarr instances by category.

| Type | Indexers |
|---|---|
| Usenet (API key) | NZBgeek, NzbPlanet |
| Torrent (public) | Bangumi Moe, Internet Archive, Knaben, LimeTorrents, Nyaa.si, Shana Project, SubsPlease, The Pirate Bay, Tokyo Toshokan, TorrentDownload, YTS |

The torrent indexers were disabled on the legacy stack. Here they are
enabled, because torrents are the fallback when Usenet has no release
(see the delay profiles in [Download client settings](#download-client-settings)).

Not copied (they failed on 2026-12-06 and were disabled on legacy too):
BitSearch and Isohunt2 (definitions no longer in Prowlarr), Torrent
Downloads (CloudFlare - needs FlareSolverr), kickasstorrents.ws (404),
AniSource (connection failure).

qBittorrent skips its WebUI login for the pod network
(`[WebUI] AuthSubnetWhitelist=10.244.0.0/16` in `qBittorrent.conf`), so
Sonarr, Radarr and Prowlarr connect without a password - the same
"authentik is the gate" model as Profilarr. Who can reach port 8080 at
all is limited by the `media` namespace NetworkPolicies.

## qBittorrent's VPN sidecar

`qbittorrent-values.yaml` runs two containers in one pod: `gluetun` (brings
up a PIA VPN tunnel) and `qbittorrent`. Containers in the same Kubernetes
pod already share a network namespace, so qBittorrent's traffic rides
through gluetun's tunnel automatically - no special sidecar wiring needed
beyond that. `gluetun` needs the `qbittorrent-vpn-credentials` SopsSecret
(`argocd/dev/manifests/secrets/qbittorrent-vpn.yaml`), which holds PIA account
credentials. Edit it with:

```sh
sops argocd/dev/manifests/secrets/qbittorrent-vpn.yaml
```

Sonarr, Radarr, and Bazarr don't need a VPN - only qBittorrent's torrent
swarm traffic exposes an IP address to peers; SABnzbd's Usenet traffic
doesn't. See
[media-stack.md's Components table](../reference/architecture/media-stack.md#components).

## First-time setup

None of these apps have a declarative bootstrap mechanism the way
authentik's blueprint ConfigMap does (see [SSO /
authentik](identity.md)). This repository once shipped a
`media-bootstrap` Job that wired the apps together through their own REST
APIs. That Job did not work well, so this repository removed it.
Configure each app by hand, once, through its own web UI, after the
app's Application is healthy:

Status on 2026-12-06: everything below is done. The download clients and
the Prowlarr indexers were copied from the legacy stack on 2026-12-06 (see
[Download client settings](#download-client-settings) and
[Prowlarr indexers](#prowlarr-indexers)).

- **Sonarr** - root folder `/data/media/tv`; download clients qBittorrent
  and SABnzbd (category `tv`).
- **Radarr** - root folder `/data/media/movies`; download clients
  qBittorrent and SABnzbd (category `movies`).
- **Sonarr (anime)** and **Radarr (anime)** - separate instances for
  anime, as the TRaSH Guides recommend (anime needs its own release
  groups, custom formats and naming). Same image, mounts and settings as
  the main pair; only the library differs:
  - Sonarr (anime): root folder `/data/media/anime`, series type *Anime*
    (absolute episode numbers), category `tv-anime`.
  - Radarr (anime): root folder `/data/media/movies-anime`, category
    `movies-anime`.
  - The anime categories save into the same TRaSH folders as the main
    pair (`/data/torrents/tv`, `/data/usenet/complete/tv`, and the
    `movies` equivalents). Separate categories keep each instance to its
    own downloads.
  - Add anime only to these instances. The main Sonarr/Radarr no longer
    have the anime root folders.
  - Bazarr connects to one Sonarr and one Radarr only, so the anime
    instances have their own: `bazarr-anime`
    (`bazarr-anime.lab.pcenicni.dev`), connected to
    `sonarr-anime.media.svc.cluster.local:8989` and
    `radarr-anime.media.svc.cluster.local:7878`.
  - Seerr has *Sonarr (anime)* as a second Sonarr server (not the
    default; series type Anime, root folder `/data/media/anime`, profile
    HD-1080p). Add *Radarr (anime)* the same way once it has a root
    folder.
  - Seerr's own override rules can change a request's profile, root
    folder and tags, but never its server. The `seerr-request-router`
    CronJob does the routing: every 2 minutes it reads the *pending*
    requests and moves each one that matches a rule in
    `argocd/dev/manifests/seerr-request-router/rules.json` to that rule's
    server. Today: TMDB keyword *anime* (210024), or genre Animation with
    original language Japanese, goes to *Sonarr (anime)* (series) or
    *Radarr (anime)* (movies, skipped until that server exists in Seerr).
    The request stays pending; approving it sends it to the new server.
  - Requests that are approved at once (admins, users with auto-approve)
    go to the default server unless the requester picks the anime server
    in the request window. Only pending requests can be moved.
- **Languages** - set 2026-12-05 in each app's own database, not in git:
  - Audio, in all four Sonarr/Radarr instances: two custom formats, scored
    in every quality profile.
    - *No English Audio* (-999999, blocks the release): no English
      detected, and the title does not say dual audio or dubbed.
      Untagged releases count as the title's original language, so an
      anime release with only Japanese audio is blocked.
    - *French Audio* (+5000, less than one quality tier): French detected,
      or the title has MULTi, VFF, VFQ, VF2 or TRUEFRENCH. Among releases
      with English, prefers the one that also has French.
    - Radarr quality profiles use language *Any*; the custom formats
      decide.
    - Profilarr's own *Not Original or English* format (-999999) still
      applies. A `MULTi.VFF` release parses as French only and is blocked
      by it. When you add French indexers, set each one's *Multi
      Languages* to English and French in Radarr/Sonarr (Settings >
      Indexers), so MULTi releases parse as both.
    - In Profilarr (all four Sonarr/Radarr): the two formats, the regexes
      *Dubbed* and *French Release Tags*, and their scores in every
      profile are local changes on the Dictionarry database (Profilarr's
      `pcd_ops` table, origin `user`), so a Profilarr sync keeps them.
      There, *No English Audio* uses the database's own *Dual Audio*
      regex, which does not count MULTi as dual audio. Edit them in
      Profilarr, not in Sonarr/Radarr. Radarr and both anime instances
      sync nightly; the main Sonarr's sync is manual.
    - The anime instances were added to Profilarr on 2026-12-06, with
      the same profiles and naming as the main ones. Delay profiles are
      not synced on any instance (see
      [Audio: where the formats live](media-stack.md#audio-where-the-formats-live)).
  - Subtitles, in both Bazarr instances: language profile *English +
    French*, the default for new series and movies and set on every
    existing one.
- **Tracearr** - moved from the legacy stack (Komodo on the `monitor` VM,
  `192.168.50.110`) on 2026-12-05. See
  [Media stack settings: Tracearr](media-stack.md#tracearr).
  - `tracearr.lab.pcenicni.dev`, LAN only, authentik forward-auth (Lab
    Admins) plus Tracearr's own login. Other users get Rewinderr, not
    Tracearr.
  - Image: `registry.lab.pcenicni.dev/library/tracearr:supervised-3.2.1-novolumes`,
    a copy of the upstream `supervised-3.2.1` with its four `VOLUME`
    entries removed (`scripts/registry/strip_volumes.py`). Pulling from
    Harbor needs the Talos hosts entry in
    `development/talos/patches/harbor-host.yaml`.
- **Rewindarr** - moved from the legacy stack (arrs VM) on 2026-12-05,
  config copied (`/app/config` on its PVC). Users' page: public
  `rewind.nikflix.ca` and LAN `rewind.lab.pcenicni.dev`, own sign-in.
  Reads from the cluster Tracearr. See
  [Media stack settings: Rewindarr](media-stack.md#rewindarr).
- **Maintainerr** - configured 2026-12-05 (stored in its own database on
  its PVC, not in git):
  - Media server: Jellyfin "Nikflix" (`https://nikflix.ca`; `jellyfin.pcenicni.ca` still works as an alias) and
    Tracearr - this cluster's (`http://tracearr.media.svc.cluster.local:3000`,
    same API key and server ID; moved from the legacy stack 2026-12-05).
  - Seerr: this cluster's (`http://seerr.media.svc.cluster.local:5055`,
    API key from Seerr's Settings > General). Changed from the other
    stack's Seerr on 2026-12-05.
  - Sonarr/Radarr: this cluster's (`Sonarr (dev)`, `Radarr (dev)`, in-cluster
    Service URLs). They manage none of the Nikflix library, so any
    Sonarr/Radarr action would find nothing to act on.
  - Rules, all **review only** (action *Do nothing*, Jellyfin conditions
    only, collections not shown on the home screen):
    - *Movies not watched in a year* - added > 365 days ago and never
      played, or last played > 365 days ago.
    - *Shows not watched in 6 months* / *Anime not watched in 6 months* -
      added > 180 days ago with no episodes watched, or no episode watched
      in 180 days.
  - To start deleting: change a rule group's action and check its
    collection's "delete after" (30 days). Deletes go through Sonarr/Radarr,
    so they must be the instances that own the files.
- **Prowlarr** - add Sonarr and Radarr as Applications. Add qBittorrent
  and SABnzbd as Download Clients. Point each entry at the target app's
  in-cluster Service address: `sonarr.media.svc.cluster.local:8989`,
  `radarr.media.svc.cluster.local:7878`,
  `sonarr-anime.media.svc.cluster.local:8989`,
  `radarr-anime.media.svc.cluster.local:7878`,
  `qbittorrent.media.svc.cluster.local:8080`, and
  `sabnzbd.media.svc.cluster.local:8080`.
- **Bazarr** - connect Bazarr to Sonarr and Radarr, through Bazarr's own
  Settings page.
- **Seerr** - connect Seerr to Sonarr and Radarr, and to
  Jellyfin on the Mac Mini (point it at the SMB library share).
  Seerr's first-run flow needs an interactive admin account (Plex
  OAuth or a local user), so a scripted bootstrap could never cover this
  app.

Sonarr and Radarr each also show their own native login prompt (a
mandatory "create an account" step) on first UI access. This login is
separate from - and unaware of - authentik's forward-auth, which already
sits in front of both apps (see [SSO: authentik
forward-auth](#sign-in-authentik-forward-auth)). Each app's own
General settings page has an Authentication Required option. Disable it,
or leave the default value. This choice is optional and manual.
authentik's forward-auth still gates access at the Ingress level either
way.

## Sign-in: authentik forward-auth

`sonarr`, `radarr`, `sonarr-anime`, `radarr-anime`, `prowlarr`, `bazarr`,
`bazarr-anime`, `qbittorrent`, `sabnzbd`, and `profilarr` sit behind authentik SSO - `seerr` deliberately doesn't, since it's the
app household members use directly. None of these apps support OIDC/SAML
natively, so this uses authentik's **forward-auth (domain level)** proxy
mode instead of the OAuth2 pattern [SSO / authentik](identity.md)
describes for Grafana/ArgoCD/Headlamp: one login, via cookie_domain
`lab.pcenicni.dev`, covers every protected host - no separate login per
app.

The pieces, across three Applications:

- **`authentik`** (the blueprint) creates one `ProxyProvider` (mode
  `forward_domain`), one `Application`, and one `Outpost` DB object -
  see the "Media stack forward auth" entries in `argocd/dev/values/authentik-values.yaml`.
- **`authentik-outpost`** deploys the actual outpost pod (raw manifests in
  `argocd/dev/manifests/authentik-outpost/`) - `ghcr.io/goauthentik/proxy`,
  version-pinned to match the authentik server/worker exactly. This isn't
  authentik-managed (no Docker/Kubernetes service-connection configured),
  so it's a plain Deployment/Service tracked like any other app here.
- **`media-forward-auth`** is a Traefik `Middleware` CRD
  (`argocd/dev/manifests/media-forward-auth/`) pointing at the outpost's
  `/outpost.goauthentik.io/auth/traefik` endpoint. Each protected app's
  Ingress references it via the
  `traefik.ingress.kubernetes.io/router.middlewares: media-authentik-forward-auth@kubernetescrd`
  annotation in its own values file.

**Bootstrapping the outpost token**: authentik auto-creates a service
account and API token for every Outpost, but that token can't be set
declaratively via blueprint - it's generated after the Outpost object
first exists. `argocd/dev/manifests/secrets/authentik-outpost-media-token.yaml`
starts as a placeholder SopsSecret; fill in the real token once, the same
bootstrap pattern as `sops-age-key`/`cloudflare-api-token`:

```sh
# From an authentik shell (e.g. kubectl exec into the worker pod, `ak shell`):
#   from authentik.outposts.models import Outpost
#   from authentik.core.models import Token
#   o = Outpost.objects.get(name="Media stack outpost")
#   Token.objects.get(user=o.user, intent="api").key
# then:
sops argocd/dev/manifests/secrets/authentik-outpost-media-token.yaml
```

CAUTION: `!KeyOf` inside a list item (e.g. `providers: [!KeyOf some-id]`)
hits a real bug in authentik 2026.5.6's blueprint importer - it crashes
trying to *log* the resulting `EntryInvalidError` instead of reporting it
cleanly, which makes the failure look like nothing in both the admin UI
and the worker's logs. Use `!Find` (a live DB lookup by field match)
instead for this specific case - see the comment on the Outpost entry in
`argocd/dev/values/authentik-values.yaml`. The Outpost serializer also requires
an explicit `config.authentik_host` despite the model having a default -
omitting it fails with a plain "This field is required."
