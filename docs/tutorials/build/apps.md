# 6. Applications

ArgoCD deploys the applications, but some settings exist only in each
application's own database. This step covers the by-hand settings.

## authentik (SSO)

1. Open `https://auth.lab.pcenicni.dev/if/flow/initial-setup/` and set the
   `akadmin` password. Save it.
2. The blueprint in `argocd/dev/values/authentik-values.yaml` creates the
   OIDC providers and groups for ArgoCD, Grafana, Headlamp, Vikunja, and
   the media forward-auth outpost. Add your user to the admin groups you
   need (for example `ArgoCD Admins`, `Grafana Admins`).
3. Fill the media outpost token into
   `argocd/dev/manifests/secrets/authentik-outpost-media-token.yaml`. See
   [Bootstrapping the outpost token](https://github.com/nikpcenicni/Nikflix/blob/main/argocd/README.md#sso-authentik-forward-auth-domain-level).

## Media stack

The media apps store their settings in `local-path` volumes on the node.
Set up each app through its web UI. The full settings, and the order to
set them in, are in
[Media stack settings](../../operations/media-stack.md#rebuild-an-app).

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
| Profilarr | `profilarr.lab.pcenicni.dev` | Connect to the main Sonarr and Radarr, then sync |
| Seerr | `seerr.lab.pcenicni.dev` | Connect to Jellyfin; add Sonarr, Sonarr (anime) and Radarr |
| Maintainerr | `maintainerr.lab.pcenicni.dev` | Connect to Jellyfin, Seerr, Sonarr and Radarr |

The NAS must export `/export/media`, `/export/torrents`, and
`/export/usenet` to `192.168.10.0/24`. The media folders must belong to
the `media` user and group (`1004`/`1004`), and every media app must run
as them. See
[NAS user and group](../../operations/media-stack.md#nas-user-and-group).
See the
[media stack storage notes](https://github.com/nikpcenicni/Nikflix/blob/main/argocd/README.md#storage-nas-backed-not-longhorn).

## Homepage

Homepage widgets need API keys from each app. Put them in
`argocd/dev/manifests/secrets/homepage-widget-tokens.yaml` (the anime
instances: `homepage-widget-tokens-anime.yaml`) with `sops`.

The Seerr request router needs Seerr's API key in
`argocd/dev/manifests/secrets/seerr-request-router.yaml`.

## Check

- `https://dash.lab.pcenicni.dev` loads after an authentik login and
  every tile is green.
- `https://argocd.lab.pcenicni.dev` accepts an authentik login.
- A test request in Seerr reaches Sonarr or Radarr and a download client.
- A pending anime request moves to *Sonarr (anime)* within 2 minutes.
