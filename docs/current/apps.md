# Applications

ArgoCD deploys every Application below from `argocd/dev/apps/`. Every
Application syncs automatically with `prune` and `selfHeal`, except
`cilium` (manual). Per-Application details are in the
[argocd README](https://github.com/nikpcenicni/Nikflix/blob/main/argocd/README.md#applications-dev).

All web URLs are under `lab.pcenicni.dev` and resolve to Traefik at
`192.168.10.240`. A few apps also have a public name on `nikflix.ca`,
shown in the URL column: see [Services](../services/index.md) for how
users reach them. **SSO** shows how users log in: *OIDC* is the app's
own authentik login, *forward-auth* is the shared authentik middleware
in front of the app.

## Platform

| Application | Namespace | Source | URL | SSO |
|---|---|---|---|---|
| argocd, argocd-config | `argocd` | Vendored manifest + config patches | `argocd.` | OIDC |
| authentik, authentik-outpost | `authentik` | `authentik` chart + manifests (forward-auth and LDAP outposts) | `auth.`, public `auth.nikflix.ca` | - |
| authentik-branding | `authentik` | ConfigMap with the logo, favicon, background and fonts of the login page | - | - |
| secrets | (per secret) | SOPS-encrypted `SopsSecret` manifests | - | - |
| sops-secrets-operator | `sops` | `sops-secrets-operator` chart | - | - |
| cert-manager, cluster-issuers | `cert-manager` | `cert-manager` chart + ClusterIssuers (Let's Encrypt, Cloudflare DNS-01) | - | - |
| traefik | `traefik` | `traefik` chart | - | - |
| ingress-apps | (per ingress) | Ingress manifests for ArgoCD, authentik, Grafana, Headlamp, and the public `nikflix.ca` names | - | - |
| cf-ddns | `cf-ddns` | Keeps the Cloudflare records of the WAN IP current (`nikflix.ca`, `vpn.pcenicni.dev`); web UI | `ddns.` | OIDC (Lab Admins) |
| media-forward-auth | `media` | Traefik Middleware for forward-auth | - | - |
| metallb, metallb-pool | `metallb-system` | `metallb` chart + pool `192.168.10.240-245` | - | - |
| coredns | `kube-system` | ConfigMap patch | - | - |
| cilium | `kube-system` | `cilium` chart (manual sync) | - | - |
| metrics-server | `kube-system` | `metrics-server` chart | - | - |
| kyverno | `kyverno` | `kyverno` chart + policies in `manifests/kyverno-policies/` | - | - |
| network-policies | (per namespace) | NetworkPolicy manifests, enforced by Cilium | - | - |
| oidc-rbac | cluster-scoped | ClusterRoleBindings for OIDC users | - | - |
| ballast | `ballast` | `ballast` chart (auto-rightsizing) | - | - |
| harbor | `harbor` | `harbor` chart | `registry.` | OIDC |
| headlamp | `headlamp` | `headlamp` chart | `headlamp.` | OIDC |
| wireguard | `wireguard` | app-template (wg-easy); tunnel UDP 51820 on `192.168.10.244` | `wg.` | forward-auth |
| netbird | `netbird` | `netbird` chart 2.0.1 (mesh VPN server); STUN UDP 3478 on `192.168.10.242` | public `netbird.nikflix.ca` | OIDC (embedded IdP with authentik) |

## Monitoring

| Application | Namespace | Source | URL | SSO |
|---|---|---|---|---|
| kube-prometheus-stack | `monitoring` | Prometheus + Grafana (no Alertmanager) | `grafana.` | OIDC |
| loki | `monitoring` | Single-binary, filesystem storage | - | - |
| alloy | `monitoring` | DaemonSet log shipper → Loki | - | - |
| prometheus-pve-exporter | `monitoring` | Scrapes the Proxmox API at `192.168.10.10:8006` | - | - |
| sla | `monitoring` | Blackbox probes of every service, a 400-day Prometheus, and the **Uptime & SLA** dashboard in Grafana | - | - |

## Media stack

All use the bjw-s `app-template` chart in the `media` namespace. Config is
on `local-path`. Media and downloads are NFS from `192.168.50.105`.

| Application | Purpose | URL | SSO |
|---|---|---|---|
| seerr | Request portal | `seerr.`, public `request.nikflix.ca` | Jellyfin account |
| maintainerr | Rule-based library cleanup (Jellyfin, Seerr, Sonarr, Radarr) | `maintainerr.` | forward-auth |
| sonarr | TV | `sonarr.` | forward-auth |
| radarr | Movies | `radarr.` | forward-auth |
| sonarr-anime | Anime series | `sonarr-anime.` | forward-auth |
| radarr-anime | Anime movies | `radarr-anime.` | forward-auth |
| prowlarr | Indexers | `prowlarr.` | forward-auth |
| qbittorrent | Torrents, through a gluetun PIA VPN sidecar | `qbittorrent.` | forward-auth |
| sabnzbd | Usenet | `sabnzbd.` | forward-auth |
| bazarr | Subtitles | `bazarr.` | forward-auth |
| bazarr-anime | Subtitles for anime | `bazarr-anime.` | forward-auth |
| profilarr | Quality profiles | `profilarr.` | forward-auth |
| tracearr | Playback monitoring for Jellyfin (streams, history) | `tracearr.` | forward-auth (Lab Admins) |
| dispatcharr | IPTV tuner and guide for Jellyfin Live TV. Jellyfin uses `192.168.10.241:9191` (LoadBalancer, Mac mini only) | `dispatcharr.` | forward-auth (Lab Admins) |
| rewindarr | Each user's watch statistics and yearly Rewind | `rewind.`, public `rewind.nikflix.ca` | Jellyfin account |

Jellyfin runs on the Mac Mini, outside the cluster.

## Other apps

| Application | Namespace | Purpose | URL | SSO |
|---|---|---|---|---|
| homepage | `homepage` | Admin dashboard | `dash.` | forward-auth |
| vikunja | `vikunja` | Task manager | `vikunja.` | OIDC |
| forgejo | `forgejo` | Git server; own PostgreSQL. Repositories, LFS and attachments on the NAS (NFS `/export/forgejo-disk`, one disk, not the mergerfs pool). Git over SSH on `git.lab.pcenicni.dev:22` (Traefik) | `git.` | OIDC (Lab Admins) |
| gotify | `gotify` | Push notifications for alerts, approvals and users, the gotify-bridge setup page, and iGotify for iPhones | `gotify.`, public `notify.nikflix.ca`, `inotify.nikflix.ca` | OIDC |
| helpdesk | `helpdesk` | Frappe Helpdesk (chart `erpnext` + `ghcr.io/frappe/helpdesk`), own MariaDB + Valkey | `helpdesk.`, public `help.nikflix.ca` | OIDC only |
| helpdesk-directory-sync | `helpdesk` | CronJob: copies authentik accounts and family groups into the Help Desk request forms | - | - |
| helpdesk-kb-sync | `helpdesk` | CronJob: publishes the knowledge base from the Forgejo repository `nikflix/helpdesk-articles` every 5 minutes | - | - |
| dashboard | `dashboard` | Users' dashboard (Homepage): links to every public Nikflix app | public `dash.nikflix.ca` | forward-auth (Nikflix outpost) |
| bookorbit | `bookorbit` | Books (ebooks, comics, audiobooks); own PostgreSQL; read-only NFS library `media/books` | public `books.nikflix.ca` | OIDC |
| ipa-store | `ipa-store` | IPA Store: Ad Hoc iOS apps for registered iPhones (chart from `nikpcenicni/ipa-store`); SQLite; App Store Connect API registers devices and makes the profile | public `ipa.nikflix.ca` | OIDC only (IPA Store Users, IPA Store Admins) |
| isponsorblocktv | `isponsorblocktv` | Skips SponsorBlock segments and mutes and skips ads in the YouTube app on the paired TVs, through the YouTube Lounge API. No Service or Ingress. See [YouTube SponsorBlock](../services/isponsorblocktv.md) | - | - |
| listmonk | `listmonk` | Email announcements to users; own PostgreSQL. CronJob `listmonk-sync` copies authentik accounts and family groups into its lists | public `news.nikflix.ca` | OIDC (Lab Admins) |
| n8n | `n8n` | Carries out approved Help Desk requests; routes and approves Seerr requests (anime or not, 1080p or 4K); fixes blocked Sonarr/Radarr imports; sends ticket and request updates to Gotify | `n8n.` | forward-auth + own login |
| opengym | `opengym` | Workout tracker | public `gym.nikflix.ca` (`gym.` redirects) | OIDC only (Gym Users, Lab Admins; passkeys for its admins) |
