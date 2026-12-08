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
  B -->|"NFS"| NAS["NAS media/books,<br/>comics, manga"]
  B -->|"OIDC"| AK["authentik (auth.nikflix.ca)"]
  B -->|"book requests"| SRC["Anna's Archive, LibGen,<br/>Gutenberg, LibriVox"]
  B -->|"book requests"| PR["Prowlarr"]
  B -->|"book requests"| QB["qBittorrent, SABnzbd"]
  QB --> TOR["NAS torrents, usenet"]
  TOR -->|"read-only NFS"| B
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
- **More libraries:** each one is a NAS folder under `media`, mounted
  read-write in the same way. See [Libraries](#libraries).
- **Caution:** upstream supports only read-only network libraries
  (`docs/STORAGE.md`). The legacy app used the same writable NFS library
  without problems. If imports start to fail with NFS errors (for
  example `ESTALE`, error -116), look at the NAS export first.
- **App data:** `/data` (covers, thumbnails, caches, plugins) on a
  5 Gi `local-path` volume. PostgreSQL has its own 5 Gi volume.
- **Downloads and imports are on the NAS, never on a node.** Each
  folder under `/data` that holds downloaded or imported files is a NAS
  folder, `media/bookdrop/bookorbit/<name>`, mounted over its place in
  the local volume (since 2026-12-07):

  | Path in the pod | Used for |
  |---|---|
  | `/data/book-dock` | Book Dock |
  | `/data/request-downloads` | direct downloads (Anna's Archive, LibGen, Gutenberg, LibriVox) |
  | `/data/client-downloads` | download-client staging |
  | `/data/request-uploads` | files uploaded to fulfil a request |
  | `/data/upload-sessions` | uploads in progress |
  | `/data/tmp` | release extraction (zip, rar) during import |

  BookOrbit has no setting for these paths (only the dock has one,
  `BOOK_DOCK_PATH`), so they are mounts. Upstream prefers local disk for
  them; we use NFS on purpose. The subfolders must exist on the NAS
  before the pod starts: kubelet cannot make them (root squash).
  `/tmp` is still the node's disk, for short-lived files only (reader
  and Kobo conversions, browser uploads while they arrive).
  `media/bookdrop` itself also holds four EPUBs and covers from the
  legacy app's Book Dock. BookOrbit does not read them.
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
  legacy VM). In the cluster, the Book Dock is `/data/book-dock`, the
  NAS folder `media/bookdrop/bookorbit/book-dock`.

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

**Self-registration off** (app setting `allow_registration` = `false`,
Settings → Authentication). Accounts come only from authentik (OIDC
auto-provision above). It was on until 2026-12-07, so anyone on the
internet could make an account at `books.nikflix.ca`; the audit log had
no `auth.register` entries, so nobody did. Check it after a restore:
`curl -s https://books.nikflix.ca/api/v1/auth/setup-status` must show
`"allowRegistration":false`.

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

## Libraries

Each library is a NAS folder under `media/` with its own NFS mount. The
mounts are in `argocd/dev/manifests/bookorbit/deployment.yaml`. The
libraries are rows in BookOrbit's database. Make them in **Settings →
Libraries → Add library**.

| Library | NAS folder | Mount | How files become books | Grid |
|---|---|---|---|---|
| `Books` | `media/books` | `/books` | Folder as Book | Tall cells |
| `Comics` | `media/comics` | `/comics` | Series folders | Tall cells |
| `Manga` | `media/manga` | `/manga` | Series folders | Tall cells |

For all three libraries: **Read-only library** off, file writes and
renames off, watch on, scheduled scan `0 */6 * * *`. *How files become
books* is set when you make the library. You cannot change it later.

- **Books:** every format, e-book and audio. An audiobook is not a
  separate book: its audio files go in the same folder as the e-book of
  that title, so BookOrbit shows one book with both formats. Read,
  listen and read-along then share one reading position. This is how
  BookOrbit is made to work: a request for the audiobook of a book that
  is already there adds the audio to that book.
- **Comics and Manga:** formats CBZ, CBR, CB7 and PDF only. Regex
  metadata (the *Series folders* preset) comes first in the metadata
  order. File naming pattern
  `<{series}|{title}>/<{originalFilename}|{title}>`, so a book that
  BookOrbit moves or files into the library goes into its series folder
  (the default pattern puts it under the author's name).

`Comics` and `Manga` were made on 2026-12-07 (IDs 4 and 5). Every
account can see all three libraries: new accounts get them by default
(**Settings → Users → Default library access**), and the accounts made
before 2026-12-07 were given *viewer* access. A separate `Audiobooks`
library (ID 3, `media/audiobooks`) was made on the same day and deleted
empty, when audiobooks were merged into `books` (renamed `Books` on
2026-12-07).

`LIBRARY_BROWSE_ROOT` is `/`. BookOrbit refuses library folders and files
outside this root, and the libraries are separate mounts. Only admins
with *Manage libraries* can use the folder picker.

Folder layout on the NAS:

```
media/books/Frank Herbert/Dune/Dune.epub        one folder for each book,
media/books/Frank Herbert/Dune/Dune.m4b         e-book and audio together
media/books/Andy Weir/Project Hail Mary/01 - Project Hail Mary.mp3
media/comics/Saga/Saga #01.cbz           one folder for each series
media/manga/One Piece/One Piece v01.cbz
```

- **Audio in `Books`:** keep it in the book's own folder. BookOrbit
  makes one book from all the files in a folder, and all the audio files
  in it are one audiobook. Disc folders must have
  the names `CD N`, `Disc N`, `Disk N`, `Part N` or `Side N`. Put
  zeros before track numbers (`01`, `02`).
- **Comics and manga:** use one folder for each series, with one file
  (`.cbz`, `.cbr`, `.cb7`) for each issue or volume. BookOrbit does not
  read folders of loose images.

## Book requests

Users ask for books in BookOrbit (**Requests**). Requests are approved
automatically, BookOrbit finds and downloads the book itself, and the
file is added to the library without an admin. A set of n8n workflows
looks after what BookOrbit does not do by itself: audiobooks for the
books that are already there, held imports, audiobook chapters, and
comics and manga.

### The process

```mermaid
flowchart TD
  U["User: Request a book<br/>(e-book, audiobook, or both)"] --> AP["Auto-approved"]
  F["n8n: Books: find audiobooks<br/>(audio for every e-book)"] --> AP
  AP --> S["Auto-search, all sources"]
  S --> P["Plugins: Anna's Archive, LibGen,<br/>Gutenberg, LibriVox"]
  S --> PR["Prowlarr: Usenet and<br/>torrent indexers"]
  P -->|"direct download"| DL["NAS staging"]
  PR -->|"NZB, priority 1"| SAB["SABnzbd (category High)"]
  PR -->|"torrent, priority 2"| QB["qBittorrent (queue order)"]
  SAB --> DL
  QB --> DL
  DL --> DOCK["Book Dock (NAS)"]
  DOCK --> CHK{"Import check<br/>score 70+?"}
  CHK -->|"yes"| LIB["Filed into Books<br/>(joins the same book)"]
  CHK -->|"no"| HELD["Needs review"]
  HELD -->|"n8n: file held imports<br/>(title matches)"| LIB
  HELD -->|"other reasons"| ADM["Admin decides"]
  LIB --> CH["n8n: audiobook chapters"]
  LIB --> CM["n8n: sort comics and manga"]
```

1. **Request.** Any user asks for a book on the request form and picks
   *E-book*, *Audiobook*, or both (one submission makes two linked
   requests). The form can also ask for the missing format of a book
   that is already in the library: that request is aimed at the book
   (`targetBookId`). The n8n workflow **Books: find audiobooks** files
   such audiobook requests for every book that has no audio (see
   [Finding audiobooks for every book](#finding-audiobooks-for-every-book)).
2. **Approval.** Automatic. Every account has *Request books* and
   *Auto-approve requests* (the permissions of new users, see
   [OIDC provider](#oidc-provider); the accounts made before 2026-12-07
   were given them too). No admin is asked.
3. **Search.** Auto-grab is on, so BookOrbit searches at once, in every
   enabled source:
   - the plugins: Anna's Archive and Library Genesis (e-books), Project
     Gutenberg and LibriVox (public domain e-books and audiobooks). See
     [Sources](#sources);
   - Prowlarr's indexers: Usenet (NZBgeek, NzbPlanet) and torrent sites.
     Audiobooks come almost only from here. See
     [Torrents and Usenet](#torrents-and-usenet-prowlarr-qbittorrent-sabnzbd).

   BookOrbit gives each release a score out of 100 (title, author, ISBN,
   format, size, seeders) and grabs the best one that scores **50** or
   more. It tries up to 3 releases.
4. **Download.** Plugin releases download directly, into
   `/data/request-downloads` on the NAS. Usenet releases go to SABnzbd
   (download client priority 1), torrents to qBittorrent (priority 2).
   Book downloads go ahead of the movie and TV queue in both: SABnzbd
   gives the book categories priority *High*, and the n8n workflow
   **Media: qBittorrent queue order** moves book torrents to the top
   (see [Media stack settings: Download clients](media-stack.md#download-clients)).
   Nothing is downloaded to a node's disk.
5. **Import.** BookOrbit copies the finished files into the Book Dock
   (NAS) and checks them against the request (title, author, ISBN, year).
   With a score of 70 or more it files them into the request's library:
   `Books` for e-books and audiobooks. A request aimed at a book adds the
   new format to that book, so the e-book and the audiobook are one book,
   and read, listen and read-along share one position. A new title gets
   its own folder (`Author/Title/`).
6. **Held imports.** Below 70 the import waits in *needs review*. The n8n
   workflow **Books: file held imports** files it when the title matches
   and the author does not contradict it, and tells the admins about the
   others (see [Held imports](#held-imports)).
7. **After the import.** **Books: audiobook chapters** makes sure an
   audiobook has all the chapters that its files carry
   ([Audiobook chapters](#audiobook-chapters)). **Books: sort comics and
   manga** moves comic files to `Comics` or `Manga`
   ([Comics and manga sorting](#comics-and-manga-sorting)).
8. **Done.** The request is *available*, and BookOrbit notifies the
   requester.

When nothing scores 50 or more, the request goes back to *approved* with
the reason (for example *No release scored 50 or better*), and BookOrbit
asks an admin to pick a release by hand: open the request under
**Requests** and choose a release from its list. Nothing more
happens to it on its own: BookOrbit's *keep looking* (periodic search) is
off.

### What is automatic, and what is not

| Format | For a new title | For a book that is already there |
|---|---|---|
| E-book | Automatic, when a user requests it | Not needed: every book in `Books` has an e-book or audio file. An audio-only book gets its e-book only when a user requests it |
| Audiobook | Automatic, when a user requests it | Automatic: **Books: find audiobooks** requests it, popular books first, a few at a time |

### Automations

All are n8n workflows (`scripts/n8n/build_workflows.py`), every 15
minutes unless noted, with the BookOrbit API key **n8n: books
automations**. They send their messages to the Gotify lab application
*Media*. See also [Automation](automation.md).

| Workflow | What it does |
|---|---|
| Books: find audiobooks | Requests the audiobook for each book that has no audio. [Details](#finding-audiobooks-for-every-book) |
| Books: file held imports | Files held imports whose title matches; reports the others and stuck imports. [Details](#held-imports) |
| Books: audiobook chapters | Restores an audiobook's embedded chapters when BookOrbit stored too few. [Details](#audiobook-chapters) |
| Books: sort comics and manga | Moves comic files from `Books` to `Comics`, and manga to `Manga`. [Details](#comics-and-manga-sorting) |
| Media: qBittorrent queue order (every 5 minutes) | Keeps book torrents at the top of qBittorrent's queue. [Details](media-stack.md#download-clients) |

### Library notes

The library must not be read-only. If it is, step 5 fails and the
request stays in **needs review** or **failed**.

The library is writable, so its watcher uses inotify. Inotify does not
see files that other hosts put on the NAS. Thus, the library also has a
scheduled scan (`0 */6 * * *`, every 6 hours).

### Torrents and Usenet (Prowlarr, qBittorrent, SABnzbd)

Requests can also use the media stack's Prowlarr, qBittorrent and
SABnzbd. This gives audiobooks a source: Anna's Archive and LibGen have
almost no audiobooks.

```mermaid
flowchart LR
  B["BookOrbit"] -->|"search"| P["Prowlarr<br/>(media)"]
  P --> IDX["Torrent and Usenet indexers"]
  B -->|"torrent"| Q["qBittorrent<br/>(media, PIA VPN)"]
  B -->|"NZB"| SAB["SABnzbd<br/>(media)"]
  Q --> T["NAS torrents/&lt;category&gt;"]
  SAB --> U["NAS usenet/complete/&lt;category&gt;"]
  T -->|"/torrents, read-only"| B
  U -->|"/usenet, read-only"| B
  B --> DOCK["Book Dock<br/>/data/book-dock"] --> LIB["books"]
```

1. BookOrbit searches the indexers that it syncs from Prowlarr: Torznab
   (torrent) and Newznab (Usenet). Audiobook searches use category 3030
   (or 3000), e-book searches 7020 and 7030 (or 7000).
2. It sends the release it picks to SABnzbd (Usenet) or qBittorrent
   (torrent), with the category for the medium.
3. qBittorrent downloads into `/data/torrents/<category>` and stops the
   torrent when it is complete (share ratio limit `0`). SABnzbd
   downloads into `/data/usenet/complete/<category>`.
4. BookOrbit reads the finished files from the same NAS share, mounted
   read-only at `/torrents` or `/usenet`, and copies them into the Book
   Dock. The shares and the dock are on different file systems, so
   BookOrbit copies them and does not make hardlinks.
5. Auto-finalize files the book into the request's library. An
   audiobook for a book that is already there joins that book.
6. SABnzbd: BookOrbit deletes the job and its files. qBittorrent:
   BookOrbit keeps the torrent (it does not remove torrent downloads,
   because it expects them to seed). The torrent is already stopped.
   Remove old `books`, `audiobooks` and `comics` torrents (with their
   files) in qBittorrent from time to time.

Settings in BookOrbit (**Settings → Requests**; they are in its
database, not in git; set 2026-12-07):

| Setting | Value |
|---|---|
| Indexer manager | `Prowlarr`, type Prowlarr, URL `http://prowlarr.media.svc.cluster.local:9696`, Prowlarr API key (Prowlarr **Settings → General**), *Allow private addresses* on, sync new indexers on. It syncs all 13 Prowlarr indexers. **Disabled for book requests** (2026-12-07): YTS, Bangumi Moe, SubsPlease and Shana Project (movie and anime sites; YTS returned the *Harry Potter* film, which outscored the audiobooks). Sonarr and Radarr still use them in Prowlarr |
| Automation | Auto-grab on, **minimum release score 50** (BookOrbit's lowest; was 80), 3 attempts, import check on (threshold 70). Audiobook torrent and NZB names seldom say the format or the author, so real audiobooks score about 45–60: at 80 none was grabbed. A wrong grab that the import check catches stops at *needs review* |
| Download client `SABnzbd` | Priority 1, URL `http://sabnzbd.media.svc.cluster.local:8080`, password = SABnzbd API key (SABnzbd **Config → General**), path mapping `/data/usenet` → `/usenet`, hardlinks off, remove completed downloads on |
| Download client `qBittorrent` | Priority 2, URL `http://qbittorrent.media.svc.cluster.local:8080`, no username or password (qBittorrent accepts the pod network without a login), path mapping `/data/torrents` → `/torrents`, hardlinks off, remove completed downloads off (BookOrbit does not allow it for torrents) |
| Categories (both clients) | e-book `books`, audiobook `audiobooks`, comic archive `comics`. SABnzbd has a category with the same name and folder for each. qBittorrent makes a category the first time it is used |
| Default destination | e-book and audiobook: `Books` (`/books`) |

**Comics and manga.** BookOrbit 3.12 requests have two media: e-book
and audiobook (the `comic` medium is retired). A comic or manga is an
e-book request. A CBZ/CBR/CB7 release uses the `comics` download
category, but the book is filed into the e-book destination (`Books`),
unless the requester picks another library on the request form. The n8n
workflow **Books: sort comics and manga** then moves it (see
[Comics and manga sorting](#comics-and-manga-sorting)).

### Finding audiobooks for every book

The n8n workflow **Books: find audiobooks**
(`scripts/n8n/build_workflows.py`, since 2026-12-07) files an audiobook
request for each book in the `Books` library that has an e-book file but
no audio. Each request is aimed at that book (`targetBookId`), so the
audio is added to the same book and read, listen and read-along share
one position. BookOrbit searches Prowlarr (Usenet and torrent), grabs
the best release that scores 50 or more, downloads it to the NAS and
imports it. *Books: audiobook chapters* (below) then checks the
chapters.

Pacing, so the indexers and the download queue are not flooded (the
constants at the top of the workflow):

| Constant | Value | Meaning |
|---|---|---|
| `MAX_ACTIVE` | 3 | Requests searching, downloading or importing at one time |
| `PER_RUN` | 2 | New requests every 15 minutes |
| `PER_DAY` | 40 | New requests in one day (Toronto time) |
| `TIERS` | 1,000,000 / 100,000 / 10,000 / 1,000 / the rest | Order: popular books first, by Goodreads rating count. Newest first inside a tier |

Popular books are the most likely to have a good audiobook release. On
2026-12-07 the tiers held 32, 80, 24, 8 and 35 books.

**Titles.** Before it files a book, the workflow cleans the book's title
in BookOrbit and locks the title field, so the search uses a clean title
and a later refresh or rescan does not bring the old one back. The rules
(`cleanTitle`): remove `[Series 01] •` prefixes, `Series 03 -`
prefixes (the book's series name, a number and a dash), `01.` numbering,
`(2020)` years, edition notes such as `(Enhanced Edition)` or
`(Library)`, and `by Author (date) Paperback` tails; an empty title comes
from the folder name. Junk author values that some imports left
(`authors_sort`, `Unknown`) are left out of the request. On 2026-12-07
the same rules cleaned 8 titles by
hand (for example *The Fighter by Craig Davidson (5-Jan-2012) Paperback*
→ *The Fighter*). BookOrbit's own metadata refresh was not used for
this: it kept the junk titles (the providers return them) and matched
*Zodiac Academy 6* and *9* to the Spanish edition of book 1. Two Harry
Potter books (*Prisoner of Azkaban*, *Order of the Phoenix*) had the
title `Harry Potter 03 - ...` and the author `authors_sort`, so no
indexer matched them; their title and author were set by hand
(author *J.K. Rowling*) and locked.

**No match.** When no release scores 50 or more, BookOrbit puts the
request back to *approved* with the reason (for example *No release
scored 50 or better*) and asks an admin to pick a release by hand
(**Requests**, filter *Audiobook*). The workflow keeps the request as it
is, does not count it as active, does not file that book again, and
moves on to the next book.

The requests belong to `admin` (the owner of the API key). Once a day the
workflow sends a Gotify push (lab application *Media*) with the previous
day's counts: requested, added to a book, not found, titles cleaned.

To stop it, deactivate the workflow in n8n, or set `PER_DAY` to `0`.

### Held imports

BookOrbit checks each finished request download against the request
(title, author, ISBN, year) before it files it from the Book Dock. Below
the import-check threshold (70) it holds the import: the request waits in
*needs review* until an admin files it (*File anyway*) or discards it.

The n8n workflow **Books: file held imports**
(`scripts/n8n/build_workflows.py`) runs every 15 minutes. For every held
request (all users, e-books and audiobooks), it reads the review
(`GET /admin/book-requests/<id>/review`) and files the import
(`POST /admin/book-requests/<id>/force-file`) when all of these are true:

- the title matches, and the author does not contradict it;
- the hold is not an *author mismatch* or *edition mismatch*;
- nobody asked to review the import first, and the request has a library.

Everything else stays held, and the workflow sends one Gotify push (lab
application *Media*) with the reason: open **Requests**, filter *Needs
review*. It also sends one push for a request that has been *importing*
for more than 2 hours (BookOrbit retries stalled downloads and imports
itself; the push is for the ones it does not get out of). Each automatic
filing sends a push too.

### Audiobook chapters

The n8n workflow **Books: audiobook chapters**
(`scripts/n8n/build_workflows.py`) runs every 15 minutes. BookOrbit reads
an audiobook's chapters while it imports the files. With a release of
several files, it can read them before the last file has arrived and
store a short list. On 2026-12-07, Project Hail Mary (30 MP3s, one
chapter tag in each) got 29 chapters: *Chapter 30* was missing in the
player.

For each book that has audio, the workflow compares the stored chapters
with the chapters in the files (`GET /books/<id>/chapters/embedded`).
When they differ, it restores the files' chapters with BookOrbit's
**Revert to the files** (`POST /books/<id>/chapters/revert`), so the list
shows source **embedded**. It changes only chapters that came from the
files (source *embedded*, or none stored). It never changes chapters
that a person edited (*manual*), that a lookup supplied (*provider*), or
that are locked. A book is checked again only when its chapter revision
changes, and at most 20 books are read in one run. Each fix sends a
Gotify push (lab application *Media*). It uses the same API key as the
comics sorting (below).

To fix one book by hand: open the book's chapter editor and use
*Revert to the files*. Saving the list in the editor also works, but then
the source is *manual*, and the workflow no longer looks after that book.

**A single-file MP3 has no chapters to read.** MP3 releases of one long
file seldom carry chapter marks (ID3 `CHAP` frames), so BookOrbit shows no
chapters and the workflow has nothing to restore. `.m4b` files carry their
chapters. Take the timings from Audible instead, for the same edition only:

1. Find the edition whose length matches the file: Audible's runtime
   within a minute of the file's length (*Chapters* tab, or `ffprobe`).
   A different recording (abridged, dramatized, another language) does
   not fit.
2. In the chapter editor, *Find on Audible*, enter its ASIN, and apply
   with the stretch the review offers: an MP3 re-encode is a few seconds
   longer or shorter than Audible's runtime, so BookOrbit does not apply
   it without review (its limit is 2 seconds).
3. Lock the list.

On 2026-12-08 this gave *A Court of Thorns and Roses* (`B00WRHY15Y`, 48
chapters), *A Court of Mist and Fury* (`B01DYO4QRQ`, 75) and *Remarkably
Bright Creatures* (`B09DTFJ94X`, 68) their chapters, checked against the
pauses in the audio. *A Court of Wings and Ruin*, *A Court of Frost and
Starlight* and *A Court of Silver Flames* are tagged *svensk utgåva*
(Swedish edition) and match no English edition's length: they have no
chapters until they are replaced with English releases.

### Comics and manga sorting

The n8n workflow **Books: sort comics and manga**
(`scripts/n8n/build_workflows.py`) runs every 15 minutes. It uses
BookOrbit's own move job (`POST /api/v1/books/move`), so the files,
reading progress and shelves move with the book. In each run:

1. `Books` → `Manga`: comic-only books that look like manga.
2. `Books` → `Comics`: the other comic-only books.
3. `Comics` → `Manga`: books in `Comics` that look like manga.

*Comic-only* means a file in CBZ, CBR or CB7 and no e-book file (EPUB,
PDF, MOBI and others). A book looks like manga when one of these is
true:

- a genre or tag is `Manga`, or a manga demographic (`Shonen`,
  `Seinen`, `Shojo`, `Josei`);
- its language is Japanese (`ja`, `jpn`);
- its publisher contains the name of a manga publisher (VIZ, Kodansha,
  Yen Press, Seven Seas, Square Enix, Vertical, Tokyopop, Dark Horse
  Manga and others; the list is `PUBLISHERS` in the workflow).

To send a book to `Manga` by hand, give it the tag `Manga`. To keep a
book in `Comics`, remove that genre or tag, or correct the publisher.

A book that has a file with the same name in the target library is not
moved: the workflow sends one Gotify push (lab application *Media*) with
the list. Each move also sends a push. A failed run sends the usual
*Alert: workflow failed* push.

The Books workflows sign in with the BookOrbit API key **n8n: books
automations** (owner `admin`; write; permissions *Edit metadata*,
*Request books*, *Auto-approve requests* and *Manage book requests*;
libraries `Books`, `Comics` and `Manga` only; no expiry). The key is
`BOOKORBIT_API_KEY` in `argocd/dev/manifests/secrets/n8n-bookorbit.yaml`.
The workflows find the libraries by name, without regard to case. If you
rename one of the three libraries, change `BOOKS`, `COMICS` or
`MANGA_LIB` (and `LIBRARY` in *Books: find audiobooks*).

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
  providers, Hardcover and StoryGraph sync, book request sources), SMTP
  587 (Send-to-Kindle), and Prowlarr (9696), qBittorrent and SABnzbd (8080) in
  the `media` namespace. The `media` policies
  (`allow-bookorbit-requests` in `media.yaml`) let these in;
- in: n8n to BookOrbit (port 3000), for *Books: sort comics and manga*.

The node mounts the NFS libraries and the `torrents` and `usenet` shares, not the
pod. Thus, no rule is necessary for the NAS.

## Read-aloud worker (planned)

Not set up. It waits for the dedicated worker nodes (roadmap, Platform
Phase 3), because alignment is CPU-heavy and runs for a long time.

A read-aloud EPUB is an EPUB 3 with media overlays: the text, the
audiobook, and a timing map, so the reader highlights each sentence as
the narration plays. BookOrbit makes one from a book that has an EPUB
and audio in the same book, with a separate worker. Without the worker,
read-aloud EPUBs that already exist still play.

What it needs (from upstream `docs/READ_ALOUD.md` and
`docker-compose.yml`, checked 2026-12-07):

- **Image:** `ghcr.io/bookorbit/bookorbit-read-aloud-worker` (source in
  the main repository, `workers/read-aloud/`). Only `latest` is
  published: pin a digest. Port 8787, health `GET /health` with the
  token.
- **Alignment:** Storyteller's STAlign with a CTC speech model per
  language (about 190 MB for English), downloaded on the first job for
  that language. It needs outbound HTTPS for that. CPU in the container
  image (`READ_ALOUD_CTC_DEVICE=cpu`); the CUDA, MLX and WebGPU options do
  not apply to the Talos VMs. Upstream gives no RAM or time per book:
  measure with the first job.
- **Storage (NAS only, as for the other download folders):** the worker
  reads the books directly, not over HTTP. It mounts `/books`
  read-only. BookOrbit and the worker share `/data/read-aloud`, which
  must be a NAS folder (for example
  `media/bookdrop/bookorbit/read-aloud`) mounted in both pods, with
  `READ_ALOUD_WORK_ROOT=/data/read-aloud/jobs` and the worker's temp
  folder on it too. A job needs about 4 × the audio + 7 × the EPUB +
  about 115 MB per 10 hours of audio. The result is published into the
  book's folder as `<book>.readaloud.epub` (about the audio's size).
- **Settings:** `READ_ALOUD_WORKER_TOKEN` (at least 16 characters, the
  same in both pods; a new SopsSecret), `READ_ALOUD_WORKER_URL` in
  BookOrbit, `READ_ALOUD_LIBRARY_ROOTS=/books` in both.
- **NetworkPolicies:** BookOrbit to the worker on 8787; the worker to
  HTTPS on the internet (model downloads).
- **In BookOrbit:** admins start jobs (up to 50 books at a time), review
  the result and publish it. Unreviewed results are discarded after 14
  days. Permission `library_generate_read_aloud` lets other users do it.

## Upgrade

Change the image tag in `deployment.yaml`. BookOrbit runs its database
migrations when it starts. Read the release notes first:
<https://github.com/bookorbit/bookorbit/releases>.
