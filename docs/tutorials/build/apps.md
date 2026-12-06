# 6. Applications

ArgoCD deploys the applications, but some settings exist only in each
application's own database. This step covers the by-hand settings.

## authentik (SSO)

1. Open `https://auth.lab.pcenicni.dev/if/flow/initial-setup/` and set the
   `akadmin` password. Save it.
2. The blueprint in `argocd/dev/values/authentik-values.yaml` creates the
   OIDC providers and groups for ArgoCD, Grafana, Headlamp, Vikunja, and
   the media forward-auth outpost. Add your user to `Lab Admins` (the
   admin apps) and to the role groups you need (for example
   `ArgoCD Admins`, `Grafana Admins`). See
   [Identity](../../services/identity.md).
3. Fill the media outpost token into
   `argocd/dev/manifests/secrets/authentik-outpost-media-token.yaml`. See
   [Bootstrapping the outpost token](../../services/media-stack-deployment.md#sign-in-authentik-forward-auth).

## Media stack

The media apps store their settings in `local-path` volumes on the node.
Set up each app through its web UI. The full settings, and the order to
set them in, are in
[Media stack settings](../../services/media-stack.md#rebuild-an-app).

| App | URL | What to set |
|---|---|---|
| Prowlarr | `prowlarr.lab.pcenicni.dev` | Indexers; add all four Sonarr/Radarr instances as apps |
| qBittorrent | `qbittorrent.lab.pcenicni.dev` | Save path `/data/torrents`; categories `tv`, `movies`, `tv-anime`, `movies-anime` |
| SABnzbd | `sabnzbd.lab.pcenicni.dev` | Usenet server; folders `/data/usenet/incomplete` and `/data/usenet/complete`; the same categories |
| Sonarr | `sonarr.lab.pcenicni.dev` | Root folder `/data/media/tv`; both download clients, category `tv` |
| Radarr | `radarr.lab.pcenicni.dev` | Root folder `/data/media/movies`; both download clients, category `movies` |
| Sonarr (anime) | `sonarr-anime.lab.pcenicni.dev` | Root folder `/data/media/anime`; both download clients, category `tv-anime` |
| Radarr (anime) | `radarr-anime.lab.pcenicni.dev` | Root folder `/data/media/movies-anime`; both download clients, category `movies-anime` |
| Bazarr, Bazarr (anime) | `bazarr.`, `bazarr-anime.lab.pcenicni.dev` | Connect each to its Sonarr and Radarr; language profile English + French |
| Profilarr | `profilarr.lab.pcenicni.dev` | Connect all four Sonarr and Radarr instances, then sync. Do not sync delay profiles |
| Seerr | `seerr.lab.pcenicni.dev` | Connect to Jellyfin; add Sonarr, Sonarr (anime), Radarr and Radarr (anime). Put its API key in the `n8n` secret |
| Maintainerr | `maintainerr.lab.pcenicni.dev` | Connect to Jellyfin, Seerr, Sonarr and Radarr |

The NAS must export `/export/media`, `/export/torrents`, and
`/export/usenet` to `192.168.10.0/24`. The media folders must belong to
the `media` user and group (`1004`/`1004`), and every media app must run
as them. See
[NAS user and group](../../services/media-stack.md#nas-user-and-group).
See the
[media stack storage notes](../../services/media-stack-deployment.md#storage-nas-not-longhorn).

## User services

Each user service has settings outside git. Set them up with the admin
page of each one:

| Service | Admin page |
|---|---|
| Help Desk | [Help Desk](../../services/help-desk.md) and [Help Desk requests](../../services/help-desk-requests.md) |
| Notifications (Gotify) and n8n | [Notifications](../../services/notifications.md) |
| Books (BookOrbit) | [Books](../../services/books.md) |
| Newsletter (listmonk) | [Newsletter](../../services/newsletter.md) |
| Users' dashboard | [Dashboard](../../services/dashboard.md) |
| Public names on `nikflix.ca` | [Public cluster apps](../../reference/networking.md#public-cluster-apps-on-nikflixca) |

## Homepage

Homepage widgets need API keys from each app. Put them in
`argocd/dev/manifests/secrets/homepage-widget-tokens.yaml` (the anime
instances: `homepage-widget-tokens-anime.yaml`) with `sops`.

## Check

- `https://dash.lab.pcenicni.dev` loads after an authentik login and
  every tile is green.
- `https://argocd.lab.pcenicni.dev` accepts an authentik login.
- A test request in Seerr reaches Sonarr or Radarr and a download client.
- A pending anime request moves to *Sonarr (anime)* and is approved by
  the n8n workflow *Media: route and approve requests* within 15 minutes.
