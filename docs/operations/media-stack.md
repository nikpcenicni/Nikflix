# Media stack settings

<p class="lead">How the media apps are set up today, where each setting
lives, and how to rebuild or change them.</p>

ArgoCD deploys the media apps, but most of their settings are in each
app's own database, not in git. This page records those settings. Use it
to rebuild an app after you lose its data, or to check what an app
should look like.

For the design, see the [media stack architecture](../reference/architecture/media-stack.md).
For the deployment details (charts, values, NFS mounts, SSO), see the
[argocd README's media stack section](https://github.com/nikpcenicni/Nikflix/blob/main/argocd/README.md#media-stack).

## Instances

There are two of each library app: one for regular media and one for
anime. The [TRaSH Guides](https://trash-guides.info/) recommend a
separate instance for anime, because anime needs its own release groups,
custom formats and naming.

| App | URL | Library root folder | Download category |
|---|---|---|---|
| Sonarr | `sonarr.lab.pcenicni.dev` | `/data/media/tv` | `tv` |
| Radarr | `radarr.lab.pcenicni.dev` | `/data/media/movies` | `movies` |
| Sonarr (anime) | `sonarr-anime.lab.pcenicni.dev` | `/data/media/anime` | `tv-anime` |
| Radarr (anime) | `radarr-anime.lab.pcenicni.dev` | `/data/media/movies-anime` (see [Open items](#open-items)) | `movies-anime` |
| Bazarr | `bazarr.lab.pcenicni.dev` | Connected to Sonarr and Radarr | - |
| Bazarr (anime) | `bazarr-anime.lab.pcenicni.dev` | Connected to Sonarr (anime) and Radarr (anime) | - |

Each pair uses the same image, NFS mounts, resources and authentik
login. Only the name, host and library are different. Bazarr connects to
only one Sonarr and one Radarr, so the anime pair has its own Bazarr.

Add anime only to the anime instances. The main Sonarr and Radarr do not
have the anime root folders.

The Sonarr, Radarr, Prowlarr, Bazarr and SABnzbd containers have fixed
memory limits (Sonarr and Radarr: 1 GiB). They are not in Ballast: Ballast
sized them from idle use, and Sonarr was OOM-killed during a library
import.

## Folders and download clients

Every container sees the NAS under `/data`, as the
[TRaSH Guides folder structure](https://trash-guides.info/File-and-Folder-Structure/)
recommends:

```
/data
├── torrents/{books,movies,music,tv}          qBittorrent
├── usenet/incomplete                          SABnzbd
├── usenet/complete/{books,movies,music,tv}    SABnzbd
└── media/{books,movies,music,tv,anime,movies-anime}   library
```

Each Sonarr and Radarr has two download clients: qBittorrent and
SABnzbd. Each instance uses its own category, so it imports only its own
downloads:

| Category | Used by | qBittorrent save path | SABnzbd folder |
|---|---|---|---|
| `tv` | Sonarr | `/data/torrents/tv` | `complete/tv` |
| `movies` | Radarr | `/data/torrents/movies` | `complete/movies` |
| `tv-anime` | Sonarr (anime) | `/data/torrents/tv` | `complete/tv` |
| `movies-anime` | Radarr (anime) | `/data/torrents/movies` | `complete/movies` |

The anime categories save into the same folders as the main ones, so the
folder tree stays the same.

Naming and media management follow the TRaSH Guides. The anime
instances use copies of the main instances' settings.

## Audio and subtitle languages

English audio is required for all media. French audio is preferred as a
second track when a release has it.

### Audio: custom formats

All four Sonarr/Radarr instances have two custom formats, scored in every
quality profile:

| Custom format | Score | Matches |
|---|---|---|
| No English Audio | -999999 (blocks the release) | No English audio detected, and the title does not say dual audio or dubbed |
| French Audio | +5000 | French audio detected, or the title has MULTi, VFF, VFQ, VFI, VF2 or TRUEFRENCH |

- +5000 is less than one quality tier (about 20000). Among releases of
  the same quality, the one that also has French wins. A worse quality
  is never picked only to get French.
- A release with no language tag counts as the title's original
  language. So an anime release with only Japanese audio is blocked, and
  a dual-audio release is allowed.
- Radarr's quality profiles use language *Any*, so the custom formats
  decide.

Test results with each app's parser:

| Release | Result |
|---|---|
| English release, no tags | Allowed |
| `FRENCH` or `TRUEFRENCH` only | Blocked |
| Foreign film, original audio only | Blocked |
| Foreign film with `Dual.Audio` or `ENGLISH` | Allowed |
| Anime, Japanese only (for example SubsPlease) | Blocked |
| Anime with `Dual-Audio` or `ENG.JPN` | Allowed |

!!! note "French MULTi releases"
    Radarr reads `MULTi.VFF` as French only, so it blocks these releases.
    When you add French indexers, set each indexer's **Multi Languages**
    to English and French (Settings > Indexers). Then MULTi releases are
    read as both languages.

### Audio: where the formats live

- **Main Sonarr and Radarr:** Profilarr manages these. The two formats,
  the regular expressions *Dubbed* and *French Release Tags*, and their
  scores are local changes on Profilarr's Dictionarry database. They are
  rows in Profilarr's `pcd_ops` table with origin `user`, so a Profilarr
  sync keeps them. Edit them in Profilarr, not in Sonarr or Radarr: the
  next sync overwrites changes made in the apps. Profilarr syncs Radarr
  every night; the Sonarr sync is manual.
- **Anime instances:** Profilarr does not manage them. The two formats
  were added by hand through each app's API.

### Subtitles

Both Bazarr instances have the language profile **English + French**. It
is the default for new series and movies, and it is set on every existing
one. Bazarr downloads nothing until you add subtitle providers
(Settings > Providers).

## Seerr

Seerr (`seerr.lab.pcenicni.dev`) is the request portal. It signs in users
with Jellyfin.

### Servers

| Type | Server | Default | Root folder | Profile |
|---|---|---|---|---|
| Sonarr | Sonarr | Yes | `/data/media/tv` | 1080p Balanced |
| Sonarr | Sonarr (anime) | No | `/data/media/anime` (series type Anime) | HD-1080p |
| Radarr | Radarr | Yes | `/data/media/movies` | 1080p Balanced |

Add *Radarr (anime)* the same way when it has a root folder.

### Request router

Seerr sends each request to its default server. Seerr's own override
rules can change a request's profile, root folder and tags, but not its
server. The `seerr-request-router` CronJob does the routing.

Every 2 minutes, the router:

1. Reads the **pending** requests from Seerr.
2. Looks up each title on TMDB, through Seerr.
3. Finds the first rule in
   [`rules.json`](https://github.com/nikpcenicni/Nikflix/blob/main/argocd/dev/manifests/seerr-request-router/rules.json)
   that matches.
4. Moves the request to that rule's server, with the server's default
   profile and root folder.

The request stays pending. When an admin approves it, Seerr sends it to
the new server.

Current rules:

| Rule | Media | Matches | Server |
|---|---|---|---|
| Anime series | TV | TMDB keyword *anime* (210024), or genre Animation (16) with original language Japanese | Sonarr (anime) |
| Anime movies | Movies | The same | Radarr (anime) (skipped until it exists in Seerr) |

Limits:

- Only pending requests can move. Requests that are approved at once
  (admins and users with auto-approve) go to the default server. These
  users choose the anime server in the request window instead.
- A request that is approved within 2 minutes goes to the default
  server.

To change the rules, edit `rules.json` and merge the change. The file
describes the rule format in
[`router.py`](https://github.com/nikpcenicni/Nikflix/blob/main/argocd/dev/manifests/seerr-request-router/router.py).

To run the router now, and see what it did:

```sh
kubectl -n media create job --from=cronjob/seerr-request-router router-now
kubectl -n media logs -f job/router-now
kubectl -n media delete job router-now
```

The router uses Seerr's API key from the `seerr-request-router`
SopsSecret. If you reset Seerr's API key, update that secret.

### Request history

On 2026-12-05, the 184 requests from the legacy stack's Seerr
(`pcenicni.ca`) were copied into this Seerr:

- The 10 requesters that were missing were imported from Jellyfin, with
  their legacy permissions. Each request kept its requester, date and
  status (145 completed, 39 approved).
- The requests were written into Seerr's database directly, so Seerr did
  not send them again. The legacy quality profiles and root folders were
  not copied.
- After that, the 39 approved requests were sent to this cluster's
  Sonarr and Radarr through Seerr's retry function.
- A copy of the database before the import is on Seerr's volume:
  `/app/config/db/backup-before-request-import-1796479551883.sqlite3`.

Requests made later in the legacy Seerr are not copied. If you import
again, skip the requests that are already here, or they are duplicated.

## Maintainerr

Maintainerr (`maintainerr.lab.pcenicni.dev`) stores its settings in its
own database.

| Connection | Value |
|---|---|
| Media server | Jellyfin "Openflix" (`jellyfin.pcenicni.ca`) |
| Seerr | This cluster's: `http://seerr.media.svc.cluster.local:5055` |
| Sonarr / Radarr | This cluster's main instances, by in-cluster Service URL |
| Tracearr | The legacy stack's |

Its three rules only review. Their action is *Do nothing*, and they use
only Jellyfin conditions:

- *Movies not watched in a year*
- *Shows not watched in 6 months*
- *Anime not watched in 6 months*

To start deleting, change a rule's action. Deletes go through Sonarr and
Radarr, so those must be the instances that own the files. The anime rule
still points at the main Sonarr.

## Homepage

Every media app has a Homepage tile with a live widget. The API keys are
in two SopsSecrets:

- `homepage-widget-tokens`: the main apps.
- `homepage-widget-tokens-anime`: Sonarr (anime), Radarr (anime) and
  Bazarr (anime).

If an app's API key changes (for example after you rebuild it), update its
key in the secret.

## Rebuild an app

Each app keeps its settings on a `local-path` volume inside a Talos VM
disk. Back up each app's own export to the NAS (see
[Maintenance](maintenance.md)). If an app loses its data, set it up again
in this order:

1. **Sonarr / Radarr (both pairs):** root folder, both download clients
   with the category from [Folders and download clients](#folders-and-download-clients),
   TRaSH naming and media management.
2. **Prowlarr:** add each Sonarr and Radarr as an application.
   - Sonarr (anime): sync category 5070.
   - Radarr (anime): sync categories 2000 and 5070.
3. **Profilarr:** connect to the main Sonarr and Radarr, then sync. The
   language formats come back with the sync, if Profilarr's own data is
   intact.
4. **Anime instances:** add the two [language custom formats](#audio-custom-formats)
   by hand and score them in every profile.
5. **Bazarr (both):** connect to the matching Sonarr and Radarr, create
   the *English + French* language profile, and set it as the default.
6. **Seerr:** connect to Jellyfin, add the [servers](#servers), and put the
   new API key in the `seerr-request-router` secret.
7. **Maintainerr:** set the [connections](#maintainerr) and rules.
8. **Homepage:** put each new API key in its secret.

## Open items

These need someone at the NAS, or an account:

| Item | Why |
|---|---|
| `chown media:users /srv/mergerfs/Pool/Data/media/movies-anime` on the NAS | The folder belongs to root, so Radarr (anime) cannot use it as a root folder. After the fix, add the root folder, then add *Radarr (anime)* to Seerr. |
| Indexers in Prowlarr | Nothing searches or downloads until Prowlarr has indexers. The 39 imported requests and all monitored series are searched when indexers are added. |
| Usenet provider in SABnzbd | SABnzbd has no servers. |
| One NAS export for the parent of `torrents`, `usenet` and `media` | The three shares are separate exports, so an import is a copy, not a hardlink. |
| Import the anime series into Sonarr (anime) | Use Library Import with series type *Anime*. |
| Subtitle providers in both Bazarr instances | Bazarr downloads nothing without them. |
