# Media stack settings

<p class="lead">How the media apps are set up today, where each setting
lives, and how to rebuild or change them.</p>

ArgoCD deploys the media apps, but most of their settings are in each
app's own database, not in git. This page records those settings. Use it
to rebuild an app after you lose its data, or to check what an app
should look like.

For the design, see the [media stack architecture](../reference/architecture/media-stack.md).
For the deployment details (charts, values, NFS mounts, SSO), see the
[Media stack deployment](media-stack-deployment.md).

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
| Radarr (anime) | `radarr-anime.lab.pcenicni.dev` | `/data/media/movies-anime` | `movies-anime` |
| Bazarr | `bazarr.lab.pcenicni.dev` | Connected to Sonarr and Radarr | - |
| Bazarr (anime) | `bazarr-anime.lab.pcenicni.dev` | Connected to Sonarr (anime) and Radarr (anime) | - |

Each pair uses the same image, NFS mounts, resources and authentik
login. Only the name, host and library are different. Bazarr connects to
only one Sonarr and one Radarr, so the anime pair has its own Bazarr.

Add anime only to the anime instances. The main Sonarr and Radarr do not
have the anime root folders.

On 2026-12-06 the libraries held 526 series (Sonarr), 48 anime series
(Sonarr (anime)), 1,905 movies (Radarr) and 18 anime movies (Radarr
(anime)).

The Sonarr, Radarr, Prowlarr, Bazarr and SABnzbd containers have fixed
memory limits (Sonarr and Radarr: 1 GiB). They are not in Ballast: Ballast
sized them from idle use, and Sonarr was OOM-killed during a library
import.

## Folders and download clients

### NAS layout

The NAS keeps media and downloads in separate shared folders under
`/srv/mergerfs/Pool/Data`. Each one is a separate NFS export, and every
container mounts the exports it needs under `/data`:

```
/srv/mergerfs/Pool/Data          (container path)
├── media/      /export/media    /data/media      library
│   ├── tv/  movies/  anime/  movies-anime/
│   ├── music/  books/  bookdrop/  youtube/
│   │   (bookdrop/bookorbit/: Books download and import staging)
│   └── comics/  manga/   (Books libraries; audiobooks are in books/)
├── torrents/   /export/torrents /data/torrents   qBittorrent
│   ├── tv/  movies/             (category folders)
│   ├── books/  audiobooks/  comics/   (Books requests)
│   └── incomplete/
└── usenet/     /export/usenet   /data/usenet     SABnzbd
    ├── incomplete/
    └── complete/{tv,movies,music,books,audiobooks,comics}/
```

`media` also holds `games`, `models`, `netboot` and `photos`. `Data`
also holds `TimeMachine`, `Timemachine1`, `network` and
`nextcloud-backup`. These are not part of the media stack, and they will
be moved out later. Do not add new folders that are not media to these
shares.

### Copies, not hardlinks

The shares are separate on purpose. Sonarr and Radarr **copy** each
download into the library: *Use Hardlinks instead of Copy* is off in all
four instances. A hardlink cannot cross NFS exports, and we do not want
one.

Torrents do not seed after the download:

1. qBittorrent stops each torrent when it is complete (share ratio limit
   `0`, action *Stop*).
2. Sonarr or Radarr copies the files into the library.
3. Sonarr or Radarr removes the torrent and its files (*Remove Completed*
   is on for both download clients). SABnzbd downloads are removed in the
   same way.

qBittorrent queue (**Options → BitTorrent → Torrent Queueing**; in its
`qBittorrent.conf`, not in git; set 2026-12-07):

| Setting | Value |
|---|---|
| Maximum active downloads | 25 (was 3) |
| Maximum active torrents | 30 (was 5) |
| Do not count slow torrents in these limits | On: a torrent under 2 KiB/s for 60 seconds gives its slot to the next one in the queue |

With 3 slots and slow torrents counted, one stalled torrent held a slot
and about 30 downloads waited (Sonarr, Radarr and Books requests share
the queue).

Thus `torrents` and `usenet` contain only downloads that are in progress
or that wait for import. If a download stays there for more than a day,
it is a blocked import (see [Blocked imports](#blocked-imports)) or a
leftover.

### Legacy folders

The legacy stack used other folders on the same shares. They are not
used now. The legacy download clients on `192.168.50.120` are turned off
(2026-12-06), so you can delete these folders:

| Folder | Contents |
|---|---|
| `usenet/completed/` | Output of the legacy SABnzbd (this stack uses `complete/`) |
| `usenet/dev/` | Legacy test folder |
| `torrents/completed/`, `torrents/watch/`, `torrents/music/` | Empty legacy folders |
| `torrents/incomplete/` contents from before 2026-12-05 | Legacy downloads that did not complete |
| Files in `torrents/tv/` and `torrents/movies/` that are not in qBittorrent | Legacy downloads; no torrent uses them |

Before you delete files in `torrents/tv/` or `torrents/movies/`, make
sure that qBittorrent does not show them in its torrent list.

### Download clients

Each Sonarr and Radarr has two download clients: qBittorrent and
SABnzbd. Each instance uses its own category, so it imports only its own
downloads:

| Category | Used by | qBittorrent save path | SABnzbd folder |
|---|---|---|---|
| `tv` | Sonarr | `/data/torrents/tv` | `complete/tv` |
| `movies` | Radarr | `/data/torrents/movies` | `complete/movies` |
| `tv-anime` | Sonarr (anime) | `/data/torrents/tv` | `complete/tv` |
| `movies-anime` | Radarr (anime) | `/data/torrents/movies` | `complete/movies` |
| `books`, `audiobooks`, `comics` | Books (BookOrbit) requests | `/data/torrents/<category>` | `complete/<category>` |
| `aerofoil` | Switch shop (Aerofoil) requests and game updates | `/data/torrents/aerofoil` | `complete/aerofoil` |

The anime categories save into the same folders as the main ones, so the
folder tree stays the same.

In SABnzbd the `books`, `audiobooks`, `comics` and `aerofoil` categories have
priority **High** (set 2026-12-07; in its `sabnzbd.ini`, not in git).
Book downloads are small (an audiobook is about 100–500 MB), and with the
default priority they waited behind the whole movie and TV queue (154
jobs, about 1 TB). SABnzbd already fetches from several jobs at once
(*Only get articles for top of queue* is off, 2 servers × 50
connections), so the queue order is what decides when a job finishes.

qBittorrent has no priority per category, and it fills free download
slots strictly in queue order. The n8n workflow **Media: qBittorrent
queue order** keeps the queue in three groups, every 5 minutes:

1. `books`, `audiobooks`, `comics` (BookOrbit's torrents, small);
2. any other torrent that has started downloading;
3. torrents that have not started yet.

Partly downloaded torrents thus finish before new ones take their slots.
Inside each group the order stays as it was, and nothing changes when
the queue is already in order.

Naming and media management follow the TRaSH Guides, except for
hardlinks (see [Copies, not hardlinks](#copies-not-hardlinks)). The anime
instances use copies of the main instances' settings.

### Blocked imports

Sonarr and Radarr do not import a download automatically when they found
the release by series or movie ID but its name does not match the title.
For example, `Happiness.S02E01...` is not imported into *Happiness (2025)*.
The queue then shows "release was matched to series by ID. Automatic
import is not possible".

The n8n workflow **Media: fix blocked imports** checks the queues of all
four Sonarr and Radarr instances every 15 minutes and fixes these items
(only these: other blocked imports are left alone). For each download it
lists every file in the download folder through the arr's own API, then:

| Files in the download | Action | Gotify (application Media) |
|---|---|---|
| A dangerous type (`exe`, `lnk`, `scr`, `bat`, `msi`, `iso`, ...), also hidden as `name.exe.mkv` | Remove from the download client and blocklist: the arr searches for another release. Nothing is imported. | *Unsafe download removed*, priority 8 |
| A type that is not on the safe list (for example `zip`, `rar`) | Nothing. | *Import needs a look*, priority 5, once per download |
| Only video (`mkv`, `mp4`, `avi`, ...) and safe extras (`srt`, `nfo`, `txt`, `jpg`, ...) | Manual import of the video files, without samples. Each file must match an episode that was grabbed for this download; when one episode has two files, the larger one is imported. Radarr: exactly one video. | *Blocked import fixed*, priority 2 |

The workflow and the extension lists are in
`scripts/n8n/build_workflows.py` (`IMPORT_FIX_JS`). It uses the arrs' API
keys from the `n8n` secret, so when you rebuild an arr, put its new API
key in `argocd/dev/manifests/secrets/n8n.yaml` too.

## NAS user and group

The NAS is OpenMediaVault (OMV), at `192.168.50.105`. Both media stacks
write to the same shares. This cluster's stack and the legacy stack must
write as the **same user and group**, or each stack makes files that the
other stack cannot change.

### Current state and target

Steps 1 to 4 were done on 2026-12-06: the NAS has the `media` group
(GID `1004`), the media folders belong to `media:media`, and this cluster
runs as `1004:1004`. Step 5 is not needed now: the legacy *arr apps and
download clients were turned off on 2026-12-06, so only this cluster
writes to the media shares. Do step 5 only if you start the legacy stack
again.

| | User | Group |
|---|---|---|
| This cluster (since 2026-12-06) | `1004` (`media`) | `1004` (`media`) |
| Legacy stack (turned off 2026-12-06) | `1000`, and `1001` on some files | `100` (`users`) |
| **Target, both stacks** | **`1004` (`media`)** | **`1004` (`media`)** |

Every OMV account is in the `users` group (GID `100`), so today every NAS
user can change the media. The target is a dedicated `media` group that
only the media apps use.

Linux checks ownership on NFS by number, not by name. Use the same
numbers everywhere: on the NAS, in this repository, and in the legacy
stack.

!!! warning "Do the steps in order"
    Do steps 1 to 3 on the NAS before you change this cluster or the
    legacy stack. If an app runs as GID `1004` before the folders belong
    to that group, the app cannot write to its folders.

### 1. Create the user and group on OMV

OMV's web UI does not let you set a UID or GID. Use a root shell on the
NAS for the IDs, then check the result in the web UI.

1. Make sure that the IDs are free, or already the media account:

    ```sh
    id media                 # expected: uid=1004(media), or "no such user"
    getent group 1004        # expected: nothing, or "media:x:1004:"
    getent passwd 1004       # expected: nothing, or the media user
    ```

    If another account already has `1004`, stop. Choose a free number and
    use it in place of `1004` in every step on this page.

2. Create the group:

    ```sh
    groupadd --gid 1004 media
    ```

3. Create the user, or change the existing `media` user:

    ```sh
    # The user does not exist:
    useradd --uid 1004 --gid media --no-create-home \
      --shell /usr/sbin/nologin --comment "Media apps" media

    # The user already exists (uid 1004, primary group users):
    usermod --gid media media
    ```

    The `media` account is for the apps only. It has no password, no home
    directory and no login shell.

4. In the OMV web UI, open **Users > Users** and **Users > Groups**. Make
   sure that `media` is in both lists. Do not add people to the `media`
   group. Give a person write access with a shared folder permission
   instead (step 3), if they need it.

### 2. Fix the ownership of the media folders

Change only the folders that the media apps use. Leave the other folders
in the share (for example `photos`, `games`, `netboot`, `models`) as they
are.

You do not have to stop the apps. The commands set the setgid bit on
every folder, so files that an app writes during the change also get the
`media` group. Run the check at the end again, and run the commands again
for any folder that still shows another owner.

On the NAS, as root:

```sh
DATA=/srv/mergerfs/Pool/Data
for d in \
  "$DATA/torrents" "$DATA/usenet" \
  "$DATA/media/tv" "$DATA/media/movies" \
  "$DATA/media/anime" "$DATA/media/movies-anime" \
  "$DATA/media/music" "$DATA/media/books"
do
  chown -R media:media "$d"
  chmod -R u+rwX,g+rwX,o+rX "$d"                # owner and group can write
  find "$d" -type d -exec chmod g+s {} +        # new files get the media group
done
chown media:media "$DATA/media"
chmod 2775 "$DATA/media"
```

The setgid bit (`g+s`) on each folder makes new files and folders inherit
the `media` group, whatever group the writing app has. On a large library,
this takes some time.

Check the result. Every line must show `1004:1004`:

```sh
find "$DATA/torrents" "$DATA/usenet" "$DATA/media/tv" "$DATA/media/movies" \
  "$DATA/media/anime" "$DATA/media/movies-anime" -maxdepth 2 \
  -printf '%U:%G\n' | sort | uniq -c
```

### 3. Set the shared folder permissions in OMV

In **Storage > Shared Folders**, select each media share (`media`,
`torrents`, `usenet`), then **Permissions**:

- Group `media`: **Read/Write**.
- Group `users`: **Read-only**. Jellyfin and the SMB users only read the
  library.

Do not change the NFS export options. The exports do not squash users, so
the NAS sees the UID and GID that each app sends.

### 4. Use the new group on this cluster

`PUID` is already `1004`. Change `PGID` from `100` to `1004` in every
media values file:

```sh
cd argocd/dev/values
sed -i '' 's/PGID: "100"/PGID: "1004"/' \
  sonarr-values.yaml radarr-values.yaml \
  sonarr-anime-values.yaml radarr-anime-values.yaml \
  bazarr-values.yaml bazarr-anime-values.yaml \
  prowlarr-values.yaml qbittorrent-values.yaml sabnzbd-values.yaml
grep -n 'PUID\|PGID' *-values.yaml
```

Merge the change. ArgoCD restarts the apps with the new group. `UMASK`
stays `002`, so new files are `664` and new folders are `775`.

Check from a pod:

```sh
kubectl -n media exec deploy/sonarr -- id abc
# uid=1004(abc) gid=1004(abc) ...
kubectl -n media exec deploy/sonarr -- s6-setuidgid abc \
  sh -c 'touch /data/media/tv/.write-test && rm /data/media/tv/.write-test && echo ok'
```

### 5. Replace the old user on the legacy stack

Only if you start the legacy stack again (it is turned off since
2026-12-06). The legacy stack runs as UID `1000` (and some files are from
`1001`).
Change it to the `media` user and group:

1. Find every container of the legacy stack that writes to the shares:
   Sonarr, Radarr, Prowlarr, Bazarr, qBittorrent, SABnzbd, and any others
   (for example Lidarr or Readarr, which can explain the `1001` files).
   To see which user owns what:

    ```sh
    find /srv/mergerfs/Pool/Data -maxdepth 3 -printf '%u:%g %p\n' | sort | uniq -c | sort -rn | head -40
    ```

2. Change each container's user:
    - **linuxserver.io and hotio images:** set the environment variables
      `PUID=1004` and `PGID=1004`, and keep `UMASK=002`.
    - **Other images:** set `user: "1004:1004"` in the compose file.
    - If the stack runs in OMV's **Services > Compose** plugin, change
      the values in each compose file (or in the global environment
      file), then use **Down** and **Up**. A restart does not read new
      environment values.
    - **Jellyfin** only reads the library. It can keep its user, if that
      user can read the folders (`o+rX` from step 2 allows this).

3. If a container stores its own config on the NAS, change the owner of
   that config folder too. For example:

    ```sh
    chown -R media:media /path/to/legacy/appdata/sonarr
    ```

4. Start the stack and make sure that each app can write: start a
   download, and let Sonarr or Radarr import a file. The new file must
   show `media media` in `ls -l`.

5. Do not delete the old `1000` and `1001` accounts. They can be real
   OMV users. Only stop using them for media.

### New NAS

When the MS-03 replaces this NAS, create the `media` user and group with
the same IDs (`1004`/`1004`) before you copy the data. Copy with the
owners kept (for example `rsync -aHAX`). Then the apps and the files
agree without more changes.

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

- **All four Sonarr and Radarr instances:** Profilarr manages these (the
  anime instances since 2026-12-06). The two formats,
  the regular expressions *Dubbed* and *French Release Tags*, and their
  scores are local changes on Profilarr's Dictionarry database. They are
  rows in Profilarr's `pcd_ops` table with origin `user`, so a Profilarr
  sync keeps them. Edit them in Profilarr, not in Sonarr or Radarr: the
  next sync overwrites changes made in the apps. Profilarr syncs Radarr
  and both anime instances every night; the main Sonarr sync is manual.
  Naming, quality definitions and media settings sync every Sunday.
- **Anime profiles:** the Dictionarry database has no anime-specific
  quality profiles, so the anime instances get the same five profiles
  as the main Sonarr (1080p Balanced, Compact and Efficient; 2160p
  Balanced and Efficient) and the Sonarr anime episode format from the
  *Sonarr* naming config. The main Radarr also has *720p Quality*.
- **Delay profiles are not synced** (on all four, since 2026-12-06).
  Profilarr's *Sonarr*/*Radarr* delay profile prefers torrents (the old
  360/360 setting); it would undo *Usenet first, torrents as fallback*.
  Profilarr also writes its default delay profile into an instance when
  you **add** it there (General settings: *apply default delay
  profiles*). After adding an instance, set its delay profile again.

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
| Sonarr | Sonarr (anime) | No | `/data/media/anime` (series type Anime) | 1080p Balanced |
| Radarr | Radarr | Yes | `/data/media/movies` | 1080p Balanced |
| Radarr | Radarr (anime) | No | `/data/media/movies-anime` | 1080p Balanced |

Quality profiles: only the Dictionarry profiles from Profilarr. Series
and older movies use **1080p Balanced**; new movies and Criterion films
use **2160p Efficient** (see [Request approval](#request-approval)). The
built-in profiles (Any, SD, HD-720p, HD-1080p, Ultra-HD, HD - 720p/1080p)
were deleted from all four instances on 2026-12-06. Do not add them
again; after a rebuild, delete them once Profilarr has added its profiles.

Jellyfin (on the Mac Mini) has one library per folder: *Movies*,
*Anime Movies* (`movies-anime`), *Shows*, *Anime* and *Music*. The four
video libraries are enabled in Seerr (*Settings > Jellyfin > Libraries*),
so Seerr sees what is available. Seerr does not use *Music*. When you add
a video library to Jellyfin, enable it in Seerr too.

On 2026-12-06, the 18 anime movies in the main Radarr (genre Animation,
original language Japanese, the same rule as
[Request approval](#request-approval)) were moved to Radarr (anime):
removed from Radarr without their files, their folders moved to
`movies-anime`, and added to Radarr (anime) with the profiles from the
request rules.

### Email

Seerr sends request and issue emails through Fastmail. The settings are
in Seerr's own database (Settings > Notifications > Email), not in git:

| Setting | Value |
|---|---|
| Sender | `Nikflix Requests <noreply@nikflix.ca>` |
| SMTP | `smtp.fastmail.com`, port `587`, STARTTLS (Require TLS on) |
| Login | The Fastmail account, with Seerr's own Fastmail app password (SMTP access only) |
| Types | Pending, approved, auto-approved, declined, available, failed, and the four issue events |

Each user's email address comes from their authentik account. On
2026-12-05, the addresses of the 11 users that had none (their Jellyfin
username was in the field) were copied from authentik, matched by
username. Users can turn emails off in their own Seerr settings.

After a rebuild, set these again. If the app password is lost, delete it
in Fastmail and create a new one. Do not reuse authentik's or Helpdesk's.

Branding:

- Seerr's application title is **Nikflix** (Settings > General). It is in
  email subjects and buttons ("View Media in Nikflix").
- The email design comes from `argocd/dev/manifests/seerr-email-templates/`:
  Seerr 3.5.2's five `html.pug` templates with the NIKFLIX logo, a black
  background and the Nikflix blue button, mounted over the built-in ones.
  The logo is `auth.nikflix.ca/static/dist/assets/nikflix/email-logo.png`
  (a PNG: email apps do not show SVG).
- After a Seerr update that changes its templates, copy the new
  `/app/dist/templates/email/*/html.pug` files and make the same changes.

### Request approval

Seerr sends each request to its default server. Seerr's own override
rules can change a request's profile, root folder and tags, but not its
server. The n8n workflow **Media: route and approve requests** does the
routing and approves every request.

For each pending request, the workflow:

1. Looks up the title on TMDB, through Seerr.
2. Finds the server:

   | Media | Matches | Server | Root folder |
   |---|---|---|---|
   | Series | TMDB keyword *anime* (210024), or genre Animation (16) with original language Japanese | Sonarr (anime) | `/data/media/anime` |
   | Series | All other series | Sonarr | `/data/media/tv` |
   | Movie | The same as anime series | Radarr (anime) | `/data/media/movies-anime` |
   | Movie | All other movies | Radarr | `/data/media/movies` |

3. Puts the request on that server, with the server's root folder from
   the table in [Servers](#servers) and this quality profile:

   | Request | Profile |
   |---|---|
   | Series (all) | The server's profile in [Servers](#servers) (1080p) |
   | Movie released in the last 10 years, or not released yet | **2160p Efficient** (4K preferred, smaller x265 files; 1080p when there is no 4K release) |
   | Movie in the Criterion Collection | **2160p Efficient** |
   | Older movie | The server's profile in [Servers](#servers) (1080p) |

   TMDB has no reliable marker for Criterion films. The workflow reads
   Wikipedia's [List of films in the Criterion Collection](https://en.wikipedia.org/wiki/List_of_films_in_the_Criterion_Collection)
   once a day at most (one API request, kept in the workflow's static
   data). A movie matches when its title or original title and its
   release year (+/- 1 year) are in the list. If the title match misses a
   film, add its TMDB id to `CRITERION` in the workflow code. If
   Wikipedia cannot be read, the workflow uses the last list and sends one
   Gotify push (*Criterion list not updated*). n8n can reach only
   `en.wikipedia.org` on the internet (a Cilium FQDN rule in
   `network-policies/n8n.yaml`).
4. Approves the request. Seerr sends it to Sonarr or Radarr, and those
   send the download to qBittorrent or SABnzbd with their own category
   (`tv`, `tv-anime`, `movies`, `movies-anime`).

The workflow starts when Seerr reports a pending request (the
`MEDIA_PENDING` webhook goes to *Notify: Seerr request updates*, which
passes it on). It also runs every 15 minutes for all pending requests,
for example after n8n was down. Requesters get the usual "Request
received" and "Request approved" updates.

For this to work, requests must be **pending** when they are made. So
users do not have the *Auto-Approve* permissions in Seerr: on 2026-12-06
they were removed from the 10 users that had them (copied from the legacy
stack). New users get only *Request* (Seerr's default permissions). Do
not give users *Auto-Approve*: their requests then go to the default
server, also for anime.

Limits:

- Admin requests are approved at once, so they skip the workflow. Admins
  choose the server in the request window.
- 4K requests are left pending: there are no 4K servers.
- When a server is missing in Seerr, the request stays pending and the
  admins get a Gotify push (application *Approvals*).

To change the rules, edit `REQUEST_APPROVE_JS` (`ROUTES`, `MOVIE_4K_PROFILE`,
`NEW_MOVIE_YEARS`, `CRITERION`) in
`scripts/n8n/build_workflows.py`, run the script, and merge. The workflow
uses Seerr's API key from the `n8n` secret. If you reset Seerr's API key,
update that secret.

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

The legacy Seerr was turned off on 2026-12-06. Its old address,
`pcenicni.ca`, redirects to `request.nikflix.ca`. If you ever import from
its database again, skip the requests that are already here, or they are
duplicated.

## Maintainerr

Maintainerr (`maintainerr.lab.pcenicni.dev`) stores its settings in its
own database.

| Connection | Value |
|---|---|
| Media server | Jellyfin "Nikflix" (`https://nikflix.ca`, port 443, SSL; external URL `https://nikflix.ca`). Changed from `jellyfin.pcenicni.ca` on 2026-12-05 |
| Seerr | This cluster's: `http://seerr.media.svc.cluster.local:5055` |
| Sonarr / Radarr | This cluster's instances, by in-cluster Service URL: Radarr, Sonarr, and Sonarr (anime) for the anime rule |
| Tracearr | This cluster's: `http://tracearr.media.svc.cluster.local:3000` (same API key and server ID as before) |

It has three rules. Each fills a Jellyfin collection with the same name:

| Rule and collection | Library | Lists | Deletes through |
|---|---|---|---|
| *Leaving Soon: Movies* | Movies | Not finished by anyone for a year, or added a year ago and never finished; and not played at all (even unfinished) for a year | Radarr |
| *Leaving Soon: Shows* | Shows | No episode finished for 6 months, or added 6 months ago with no episode finished; and no episode played at all (even unfinished) for 6 months | Sonarr |
| *Leaving Soon: Anime* | Anime | Same as Shows | Sonarr (anime) |

Plays count for all users. The last condition ("Last play date
(including unfinished)") keeps a title that someone started but did not
finish.

Maintainerr updates the lists with its rule handler every 8 hours. The
Jellyfin home screen shows the three collections as rows (*Leaving Soon:
Movies*, *Shows*, *Anime*). The Home Screen Sections plugin (3.0.4) with
its Collection Sections add-on (2.3.11) shows them, one section for each
collection. The plugin is on for all users.

The plugin settings give the order of the home screen rows. The order
numbers go up in steps of 10:

| Order | Rows |
|---|---|
| 10-30 | My Media, Continue Watching, Next Up |
| 40-60 | Leaving Soon: Movies, Shows, Anime |
| 70-100 | Recently Added and Latest movies and shows |
| 110-150 | My List, Because You Watched, Watch Again, Hidden Gems, Finish These Collections |
| 160-210 | Genre, Decade, Directed By, Starring, Studio, Collections |
| 220 | Live TV |
| 230-280 | My Requests, Discover, Upcoming Shows and Movies |
| 290-310 | Music |
| 410 and up | Disabled sections (books, audiobooks, music videos and others) |

Users can turn rows on and off in their own settings. The three Leaving
Soon rows are locked on (*Allow user override* is off), so every user
sees them, also users who saved their own list before these rows existed.

!!! warning "Do not give a section the order 0"
    Home Screen Sections 3.0.4 returns no sections when a section has
    the order 0 and the next order is not 1. The home screen then shows
    only "Nothing here". The first row (My Media) has the order 10.

### Leaving Soon cleanup

The cleanup deletes on fixed days only: 2026-12-31, then every 90 days
(2027-03-31, 2027-06-29, 2027-09-27, ...). The n8n workflow *Media: Leaving
Soon cleanup* (`scripts/n8n/build_workflows.py`) controls it:

1. Between cleanup days, the three rules have the action *Do nothing*. The
   lists change, but Maintainerr deletes nothing. If the workflow finds
   another action, it sets *Do nothing* again and alerts the admins.
2. 3 days before a cleanup day, the admins get a Gotify message with the
   size of each list.
3. On the cleanup day, after Maintainerr's 08:00 UTC rule run, the workflow
   refreshes the lists. Titles that someone played (even unfinished) since
   they were listed drop off and are kept.
4. When the refresh is done (the workflow checks every 15 minutes), it sets
   the action to *Delete* and starts Maintainerr's collection handler.
   Maintainerr skips titles that are playing at that moment.
5. When the handler stops, the workflow sets *Do nothing* again and sends
   the admins the number of deleted items.

Only items that are on a list for 14 days or more (the rules' "take
action after days") are deleted. Newer items wait for the next cleanup
day, so each item shows as Leaving Soon for 14 days or more before it goes.
To keep an item, exclude it in Maintainerr. To change the days, edit
`START`, `EVERY_DAYS` and `GRACE_DAYS` in the workflow source. Do not change
a rule's action in Maintainerr: the workflow sets it back.

### Find unwatched media

`scripts/media/cleanup_analysis.py` lists cleanup candidates: titles that
were never played, not played for 180 days, requested but never played,
and large 4K movies with few plays. It reads Tracearr sessions, Jellyfin
played history (with the Jellyfin token that Tracearr stores), Radarr,
Sonarr and Seerr. It changes nothing.

```bash
export KUBECONFIG=development/talos/kubeconfig
python3 -I scripts/media/cleanup_analysis.py --out /tmp/media-cleanup
```

It writes `candidates.csv` and `summary.json` to `--out`. Keep them out of
git: the CSV names the requesters. Claude Code runs it with the skill
`media-cleanup-analysis` (`.claude/skills/`), which also explains the
limits of the data. Delete through Maintainerr rules, not by hand.

## Tracearr

Tracearr (`tracearr.lab.pcenicni.dev`) monitors playback on Jellyfin:
streams, watch history and account sharing. It came from the legacy stack
on 2026-12-05 with all its data (5,785 sessions at the move).

| | Value |
|---|---|
| Access | LAN only. authentik forward-auth (Lab Admins), then Tracearr's own login. Other users get Rewindarr instead |
| Jellyfin server | "Nikflix", `https://nikflix.ca` (same server ID as before, so history is kept) |
| Image | `registry.lab.pcenicni.dev/library/tracearr:supervised-3.2.1-novolumes`, pinned by digest |
| Data | One PVC (`tracearr`, `local-path` on `talos-dev-worker-helium`) at `/data`: `postgres/` (TimescaleDB, PostgreSQL 15), `redis/`, `tracearr/` (JWT and cookie secrets, image cache), `backup/` |
| Used by | Maintainerr (in-cluster Service URL) |

### Why the image is a copy

The upstream "supervised" image declares `/data/postgres`, `/data/redis`,
`/data/tracearr` and `/data/backup` as `VOLUME`s. On the Talos nodes,
containerd lays an empty volume over each of these paths, also over an
explicit PVC mount. The image's entrypoint then finds no database and
creates a new, empty one. The copy in Harbor has the same layers and only
removes the `VOLUME` entries from the image config.

!!! danger "Never run the upstream image on this PVC"
    With the upstream image, the pod starts on a new, empty database and
    the setup wizard shows. The PVC data is not touched, but anything set
    up in that empty instance is lost on the next start.

### Upgrade

Tracearr migrates its database when a new version starts, so:

1. Back up the PVC: scale to 0 in git, then copy `/data` from a helper
   pod (`tar --numeric-owner`).
2. Copy the new upstream tag to Harbor without its `VOLUME` entries:
   ```sh
   HP=$(kubectl -n harbor get secret harbor-secrets \
          -o jsonpath='{.data.HARBOR_ADMIN_PASSWORD}' | base64 -d) \
   python3 scripts/registry/strip_volumes.py \
       connorgallopo/tracearr supervised-<version> library/tracearr supervised-<version>-novolumes
   ```
3. Put the printed reference (tag and digest) in
   `argocd/dev/values/tracearr-values.yaml` and set replicas back to 1.
4. Check `/health` and that the setup wizard does **not** show.

### How it was moved

1. Deployed at 0 replicas, so it could not create an empty database.
2. Stopped the legacy container (restart policy `no`) and streamed its
   three Docker volumes into the PVC with `tar --numeric-owner` (about 75
   seconds). File counts matched.
3. Started it on the copy, checked the session count and the server ID,
   then changed the server URL to `https://nikflix.ca` and pointed
   Maintainerr at it.

The legacy container on `monitor` is stopped, not deleted, with its
volumes, as a fallback.

## Rewindarr

Rewindarr shows each user their own watch statistics and a yearly
"rewind". It is the page users get (not Tracearr). It came from the
legacy stack (Komodo, arrs VM) on 2026-12-05 with its config.

| | Value |
|---|---|
| Addresses | `https://rewind.nikflix.ca` (public, through Nginx Proxy Manager; `argocd/dev/manifests/ingress-apps/public-nikflix-ca.yaml`) and `https://rewind.lab.pcenicni.dev` (LAN). Rewindarr's own sign-in, no forward-auth |
| Image | `ghcr.io/raunot/rewindarr:latest@sha256:d61b7391…` (the legacy copy's image, pinned) |
| Config | One PVC (`rewindarr`, `local-path` on `talos-dev-worker-neon`) at `/app/config`: `settings.json`, `auth-secret` (sign-in secret), caches. Owner 1000:100 (`PUID`/`PGID`) |
| Statistics source | Tracearr, `http://tracearr.media.svc.cluster.local:3000`, the same API key and server ID as before |
| Jellyfin | `https://nikflix.ca` |
| Seerr | `https://request.nikflix.ca`, with the cluster Seerr's API key |
| `NEXT_PUBLIC_SITE_URL` | `https://rewind.nikflix.ca` (sign-in redirects go there) |

The three connection URLs were changed in `settings.json` during the copy
(they pointed at the legacy Tracearr, Jellyfin and Seerr). Change them
later in Rewindarr's admin settings.

Published 2026-12-05 (by hand, the same as `request.nikflix.ca`):
a Cloudflare `A` record (DNS only), a Nginx Proxy Manager proxy host to
`http://192.168.10.240:80` (WebSockets, Force SSL, HSTS, Let's Encrypt),
and a Pi-hole record to `192.168.60.20`.

The legacy container on the arrs VM is stopped (restart policy `no`), not
deleted.

## Live TV (Dispatcharr)

Jellyfin's Live TV comes from **Dispatcharr**, an IPTV proxy. It came from
the legacy stack (arrs VM) on 2026-12-06 with all its data.

| | Dispatcharr |
|---|---|
| Job | Tuner and guide for Jellyfin Live TV: 2,184 channels from the IPTV provider, EPG, channel logos, plugins |
| Admin UI | `dispatcharr.lab.pcenicni.dev` (Lab Admins, then Dispatcharr's own login) |
| Image | `ghcr.io/dispatcharr/dispatcharr`, the legacy image, pinned by digest |
| Data | PVC `dispatcharr` (`/data`): its PostgreSQL 17, Redis, JWT key, logos, plugins, recordings, backups |
| Secrets | In `/data` |

m3u-editor (an IPTV playlist editor) also ran on the legacy stack. It was
moved, then removed on 2026-12-06: nothing used it. Jellyfin and
Dispatcharr did not read it, its last viewer activity was on 2026-05-13,
and its playlist refresh failed at every run. The stopped legacy container
and its volumes are still on the arrs VM.

### How Jellyfin reaches Dispatcharr

Jellyfin (on the Mac mini) uses a fixed IP, so it does not depend on DNS
for lab names:

| Jellyfin setting (*Dashboard → Live TV*) | Value |
|---|---|
| Tuner device (M3U) | `http://192.168.10.241:9191/output/m3u/AmberBaby` |
| TV guide data provider (XMLTV) | `http://192.168.10.241:9191/output/epg/AmberBaby` |

`192.168.10.241` is the MetalLB address of the `dispatcharr-tuner`
LoadBalancer Service (`externalTrafficPolicy: Local`, so Dispatcharr sees
the client's real IP). The NetworkPolicy `allow-jellyfin-dispatcharr`
lets only the Mac mini (`192.168.50.155`) connect to it. Dispatcharr
builds the stream links in its playlist from the address that Jellyfin
used, so streams also go to `192.168.10.241:9191`.

When the tuner URL changes, Jellyfin gives every Live TV channel a new ID:
it removes the old channels and adds them again. Channel favourites are
reset. This happened once, on 2026-12-06.

### How they were moved

The same steps as Tracearr (see
[Legacy stack migration](../operations/legacy-migration.md#how-each-move-was-done)):
deploy at 0 replicas, stop the legacy container (restart policy `no`),
stream the Docker volume into the PVC with `tar --numeric-owner`, compare
file counts, then start. Then the Jellyfin tuner and guide URLs were
changed from the legacy `http://192.168.50.120:1866` and the guide was
refreshed (2,179 channels, about 36,000 programmes).

!!! danger "No subPath on a local-path PVC"
    m3u-editor (since removed) first used one PVC with three `subPath`
    mounts. On Talos
    the kubelet runs in its own container and cannot see
    `/opt/local-path-provisioner`, so it made the subPath folders in its
    own filesystem. m3u-editor started on a new, empty database outside
    its PVC, while the copied data sat unused on the PVC. Use one PVC per
    folder, mounted whole.

### Upgrade

Dispatcharr migrates its database when a new version starts. Back up the
PVC first (scale to 0, then `tar` from a helper pod), then change the
pinned digest in `argocd/dev/values/dispatcharr-values.yaml`.

## Homepage

Every media app has a Homepage tile with a live widget. The API keys are
in two SopsSecrets:

- `homepage-widget-tokens`: the main apps.
- `homepage-widget-tokens-anime`: Sonarr (anime), Radarr (anime) and
  Bazarr (anime).

If an app's API key changes (for example after you rebuild it), update its
key in the secret.

## Notifications

Every media app sends notifications to Gotify
(`http://gotify.gotify.svc.cluster.local`), set in each app's own
database. gotify-bridge forwards them to every admin.

| Gotify application | Apps |
|---|---|
| Media | Sonarr, Radarr (and anime), Prowlarr, SABnzbd, Maintainerr, Profilarr |
| Subtitles | Bazarr (and anime) |
| Requests | Seerr |

Events and how to set them again are in the
[Notifications: where each sender is set](notifications.md#where-each-sender-is-set).
When you rebuild an app, add its Gotify connection again with the token
from the `gotify-lab-tokens` Secret (`kubectl -n gotify get secret
gotify-lab-tokens`, keys `MEDIA`, `SUBTITLES`, `REQUESTS`).

Seerr also sends every request and issue update to n8n (*Settings →
Notifications → Webhook*), which tells the requester personally.

## Rebuild an app

Each app keeps its settings on a `local-path` volume inside a Talos VM
disk. Back up each app's own export to the NAS (see
[Maintenance](../operations/maintenance.md)). If an app loses its data, set it up again
in this order:

1. **Sonarr / Radarr (both pairs):** root folder, both download clients
   with the category from [Folders and download clients](#folders-and-download-clients),
   TRaSH naming and media management.
2. **Prowlarr:** add each Sonarr and Radarr as an application.
   - Sonarr (anime): sync category 5070.
   - Radarr (anime): sync categories 2000 and 5070.
   - Books (BookOrbit) is not a Prowlarr application: BookOrbit reads
     the indexers from Prowlarr itself. Put the new Prowlarr API key in
     BookOrbit (**Settings → Requests**, see
     [Books: Torrents](books.md#torrents-prowlarr-and-qbittorrent)).
3. **Profilarr:** connect all four Sonarr and Radarr instances (URLs
   `http://<app>:<port>`), select the quality profiles (see
   [Audio: where the formats live](#audio-where-the-formats-live)), naming and
   quality definitions *Sonarr*/*Radarr*, and **no** delay profile. Then
   sync. The language formats come back with the sync, if Profilarr's own
   data is intact.
4. **Delay profiles:** adding an instance to Profilarr overwrites its
   delay profile. Set it again: Usenet preferred, torrent delay = Usenet
   delay + 60 minutes (main 360/420, anime 0/60).
5. **Bazarr (both):** connect to the matching Sonarr and Radarr, create
   the *English + French* language profile, and set it as the default.
6. **Seerr:** connect to Jellyfin, add the [servers](#servers), and put the
   new API key in the `n8n` secret (`SEERR_API_KEY`).
7. **Maintainerr:** set the [connections](#maintainerr) and rules.
8. **Homepage:** put each new API key in its secret.
9. **n8n:** put each new Sonarr/Radarr API key in the `n8n` secret (see
   [Blocked imports](#blocked-imports)).

## Open items

These need someone at the NAS, or an account:

| Item | Why |
|---|---|
| Delete the [legacy folders](#legacy-folders) on the NAS shares | The legacy download clients are turned off, so nothing uses them. |
| Subtitle providers in both Bazarr instances | Bazarr downloads nothing without them (no provider is enabled on 2026-12-06). |

Done on 2026-12-06: the Radarr (anime) root folder and its Seerr server,
the anime series import into Sonarr (anime), the Prowlarr indexers, and
the Usenet servers in SABnzbd.
