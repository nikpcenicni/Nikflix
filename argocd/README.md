# ArgoCD app-of-apps

This directory holds the GitOps configuration for every cluster's
[core platform applications](https://pcenicni.dev/Nikflix/reference/architecture/talos/#core-platform-applications).
GitOps is a method that manages a cluster from files in a git
repository, instead of by hand. ArgoCD reads this repository and
applies its content to the cluster.

Every cluster shares this directory. Today that means the development
cluster only. The production cluster is still a Terraform-only
scaffold (see [../terraform/README.md](../terraform/README.md)).
Applications split into one subdirectory per cluster, plus a `shared/`
subdirectory for Applications common to every cluster:

```
argocd/
├── bootstrap/
│   ├── root-app-shared.yaml   # root Application for shared/, applied by hand in every cluster
│   ├── root-app-dev.yaml      # root Application for dev/, applied by hand in the dev cluster
│   └── root-app-prod.yaml     # root Application for prod/ - scaffold, no production cluster yet
├── shared/                    # Applications common to every cluster (empty so far)
├── dev/                       # Applications specific to the development cluster
│   ├── apps/                  # one Application manifest per app (<app>.yaml)
│   ├── values/                # Helm values for chart Applications (<app>-values.yaml)
│   └── manifests/             # raw manifests, one folder per raw-manifest Application
│       └── secrets/           # SOPS-encrypted SopsSecret resources - see "Secrets management" below
└── prod/                      # Applications specific to the production cluster (empty scaffold)
```

The [Applications (dev)](#applications-dev) table below lists every
Application.

ArgoCD manages the Applications in each `apps/` directory with the
app-of-apps pattern: one root Application manages a set of child
Applications, and each child Application manages one platform
component. An Application is a Custom Resource that tells ArgoCD what
to deploy and where to deploy it.

Every Application onboarded so far lives under `dev/`, because its
values are tuned to the development cluster: small VMs, the
development cluster's IP range, and `lab.`-prefixed hostnames. Move an
Application to `shared/` once its configuration stops differing
between clusters — see [shared/README.md](shared/README.md). Populate
`prod/` once the production cluster exists — see
[prod/README.md](prod/README.md).

The child Applications in each cluster's `apps/` split into two
groups:

- **Helm-chart Applications** (for example `alloy`, `authentik`,
  `kube-prometheus-stack`, the media apps on `app-template`) each
  use two sources: a Helm chart from an upstream chart repository, and this
  git repository for the matching values file in that cluster's `values/`.
  ArgoCD calls this a
  [multi-source Application](https://argo-cd.readthedocs.io/en/stable/user-guide/multiple_sources/).
- **Raw-manifest Applications** (for example `argocd`, `secrets`,
  `gotify`, `n8n`, `bookorbit`) each use one source: a directory of
  plain Kubernetes manifests under that cluster's `manifests/`. The
  [Applications (dev)](#applications-dev) table gives the source of each
  Application.

## Applications (dev)

| Application | Deploys | Namespace | Purpose |
|---|---|---|---|
| `alloy` | Helm chart `alloy` from the Grafana chart repository, values in `dev/values/alloy-values.yaml` | `monitoring` | Per-node log shipper. Alloy runs as a DaemonSet on every node and sends pod logs to Loki. |
| `authentik` | Helm chart `authentik` from the authentik chart repository, values in `dev/values/authentik-values.yaml` | `authentik` | Identity provider (SSO). Serves `auth.lab.pcenicni.dev`. Its values file embeds a declarative [blueprint](https://docs.goauthentik.io/customize/blueprints/) (`authentik-blueprints` ConfigMap) that creates the OAuth2/OIDC provider, application, and RBAC groups for Grafana, ArgoCD, and Headlamp - see [SSO / authentik](https://pcenicni.dev/Nikflix/services/identity/). The server and worker pods each expose their own `:9300` metrics endpoint; `server.metrics`/`worker.metrics` (chart-native `enabled`/`serviceMonitor.enabled`, not raw manifests) turn on the Service + ServiceMonitor pair for each, feeding a Grafana authentik dashboard. Depends on `sops-secrets-operator` and `secrets` having synced first. |
| `ballast` | Helm chart `ballast` from `ghcr.io/tight-line/charts` (OCI), values in `dev/values/ballast-values.yaml` | `ballast` | [Ballast](https://github.com/Tight-Line/ballast) - auto-rightsizing operator. Measures real CPU/memory/ephemeral-storage usage per workload (via `metrics-server` and the kubelet Summary API) and applies rightsized requests/limits, either at admission or on already-running pods through the in-place pod resize API. This Application installs the operator, its CRDs (`WorkloadProfile`, `ClusterResourcePolicy`/`ResourcePolicy`, `MetricsSource`, `BallastConfig`), and its cert-manager-backed admission webhook - it is opt-in per workload via a `ballast.tightlinesoftware.com/mode` label on the workload's pod template (set through `defaultPodOptions.labels` in that app-template Application's own values file, not here). **Nothing is enrolled any more** (2026-12-05): Ballast sized pods from idle usage - memory and ephemeral-storage limits far below what imports, unpacking and page loads need - and OOM-killed or evicted Homepage, qBittorrent and Sonarr. Every workload now uses the resources in its own values file. Bundles its own Valkey instance (PVC-backed, `local-path`) for usage history. Depends on `cert-manager` having synced first (the chart's own self-signed Issuer/Certificate for its webhook's serving certificate) and `metrics-server` having synced first (its default `MetricsSource` needs the Metrics API to actually read from). |
| `bazarr` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/bazarr-values.yaml` | `media` | Subtitle automation - watches the Sonarr/Radarr libraries and fetches matching subtitles. See [Media stack](https://pcenicni.dev/Nikflix/services/media-stack-deployment/). |
| `bazarr-anime` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/bazarr-anime-values.yaml` | `media` | A second Bazarr, for the anime Sonarr/Radarr (`bazarr-anime.lab.pcenicni.dev`). See [Media stack](https://pcenicni.dev/Nikflix/services/media-stack-deployment/). |
| `cert-manager` | Helm chart `cert-manager` from the jetstack chart repository, values in `dev/values/cert-manager-values.yaml` | `cert-manager` | Issues and renews TLS certificates. Brought under GitOps at the chart version already running (`cert-manager-v1.21.0`) - see [Applications brought under GitOps](#applications-brought-under-gitops). `cluster-issuers` depends on this. Syncs with `ServerSideApply=true`, same annotation-size reasoning as `kube-prometheus-stack`. |
| `headlamp` | Helm chart `headlamp` from the Headlamp chart repository, values in `dev/values/headlamp-values.yaml` | `headlamp` | Web-based Kubernetes dashboard. Brought under GitOps at the chart version already running (`headlamp-0.43.0`). SSO-wired against authentik - see [SSO / authentik](https://pcenicni.dev/Nikflix/services/identity/) and [Cluster-wide OIDC / RBAC](https://pcenicni.dev/Nikflix/services/identity/#kubernetes-sign-in-oidc-and-rbac). Depends on the `headlamp-oidc` SopsSecret and `sops-secrets-operator` having synced first. |
| `helpdesk` | Helm chart `erpnext` from the Frappe chart repository (`helm.erpnext.com`, generic for any Frappe app image), values in `dev/values/helpdesk-values.yaml` | `helpdesk` | [Frappe Helpdesk](https://frappe.io/helpdesk) - ticketing. Runs `ghcr.io/frappe/helpdesk` (Frappe + Telephony + Helpdesk) for every role: nginx, gunicorn, socket.io, three worker queues, scheduler. Brings its own MariaDB (the chart's `mariadb-sts`, official image) and Valkey cache/queue - no Bitnami images. The shared `sites` volume is `local-path` (ReadWriteOnce), so all Frappe pods run on that PV's node. Site `helpdesk.lab.pcenicni.dev`, created once by the `helpdesk-create-site` Job (fixed job names - the chart's default timestamped names would re-run on every ArgoCD sync). Frappe's own login page plus "Login with Nikflix" (OIDC via a Frappe Social Login Key named `authentik`; client credentials from the `helpdesk-oidc` SopsSecret, which exists in both the `authentik` and `helpdesk` namespaces), not forward-auth (it would also block the customer portal). MariaDB root and Administrator passwords come from the `helpdesk` SopsSecret. A third source, `dev/manifests/helpdesk/`, holds the `helpdesk-migrate` PostSync hook: it runs `bench migrate` when the image's app versions differ from the site's. ArgoCD ignores the pod templates of the fixed-name configure and create-site Jobs (immutable), so image upgrades do not fail the sync. |
| `homepage` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/homepage-values.yaml` | `homepage` | [Homepage](https://gethomepage.dev) - admin overview dashboard for every app in this cluster, grouped into sections (Media Requests, Arr Stack, Downloads, Apps, Monitoring, Platform) with live per-tile status widgets - see [Homepage](https://pcenicni.dev/Nikflix/services/homepage/). Serves `dash.lab.pcenicni.dev`. Deliberately *not* the bare `lab.pcenicni.dev` apex: that single-label name was shadowed by the Pangolin `*.pcenicni.dev` wildcard CNAME in the public Cloudflare zone (Pangolin is now removed; delete that record), so unlike every other `*.lab.pcenicni.dev` host (which cleanly NXDOMAINs if a client's DNS ever slips off the pi-hole override), the apex would need a permanent placeholder record to avoid falling through to Pangolin - and that placeholder itself is publicly resolvable/proxied, so any client that queries public DNS for it even briefly gets routed to a live Cloudflare edge with nothing behind it (a 522), instead of just failing to resolve like its siblings. `dash.` avoids that whole failure class the same way the rest of the stack does. Behind the same domain-level `media-authentik-forward-auth` Middleware the media stack uses (cross-namespace reference), since it surfaces status/tokens for every other admin tool. Depends on `authentik-outpost` having synced first, same as the media stack. |
| `isponsorblocktv` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/isponsorblocktv-values.yaml` | `isponsorblocktv` | [iSponsorBlockTV](https://github.com/dmunozv04/iSponsorBlockTV) - skips SponsorBlock segments and mutes/skips ads in the YouTube app on the paired TVs, over the YouTube Lounge API. No web UI, Service or Ingress; egress is DNS and HTTPS to the internet only. TVs are paired once with a TV code through `--setup-cli` (`kubectl exec`); the paired devices live in `config.json` on its `local-path` PVC, not in git. The container waits for that file before it starts the app. |
| `kube-prometheus-stack` | Helm chart `kube-prometheus-stack` from the Prometheus Community chart repository, values in `dev/values/kube-prometheus-stack-values.yaml` | `monitoring` | Metrics and dashboards. The chart installs Prometheus and Grafana. The dev cluster's values file disables Alertmanager and configures Grafana's `auth.generic_oauth` against authentik, mapping the `Grafana Admins`/`Grafana Editors`/`Grafana Viewers` authentik groups to Grafana's Admin/Editor/Viewer org roles. Syncs with `ServerSideApply=true` - the prometheus-operator CRDs this chart installs are too large for client-side apply's `last-applied-configuration` annotation (hits Kubernetes' 262144-byte annotation limit). |
| `loki` | Helm chart `loki` from the Grafana chart repository, values in `dev/values/loki-values.yaml` | `monitoring` | Log storage. Loki stores the logs that Alloy sends to it. The dev cluster's values file sets single-binary mode with filesystem storage. |
| `maintainerr` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/maintainerr-values.yaml` | `media` | [Maintainerr](https://maintainerr.info) - rule-based library cleanup. Uses Jellyfin watch data, Seerr requests and Sonarr/Radarr to remove or unmonitor media matching its rules (after an optional "leaving soon" collection). Serves `maintainerr.lab.pcenicni.dev` behind the shared forward-auth middleware (own authentik proxy provider on the media outpost). Connections are configured in its own Settings UI and stored on its `local-path` PVC. Not enrolled in Ballast. |
| `metallb` | Helm chart `metallb` from the official metallb chart repository, values in `dev/values/metallb-values.yaml` | `metallb-system` | Assigns LoadBalancer IPs on bare metal. Brought under GitOps at the chart version already running (`metallb-0.16.1`) - see [Applications brought under GitOps](#applications-brought-under-gitops). `metallb-pool` depends on this. Syncs with `ServerSideApply=true`. |
| `metrics-server` | Helm chart `metrics-server` from the official metrics-server chart repository, values in `dev/values/metrics-server-values.yaml` | `kube-system` | Kubernetes Metrics API (`kubectl top nodes`/`kubectl top pods`). Runs with `--kubelet-insecure-tls` - confirmed live as necessary: Talos's kubelet serving certs are valid but only SAN the node's hostname, not its IP, so scraping via `InternalIP` (this chart's default preferred address type) fails certificate verification otherwise. This only disables metrics-server's outbound verification of each kubelet's own cert; the Metrics API it serves to callers (`kubectl top`, Ballast, HPA) still goes over its own generated serving certificate. `ballast` depends on this for its default `kubernetesMetrics` `MetricsSource`. |
| `opengym` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/opengym-values.yaml` | `opengym` | Self-hosted gym and bodyweight workout tracker ([duartesantos8/opengym](https://github.com/duartesantos8/opengym)). Two containers in one pod: `api` (Go backend, port 3000, SQLite database on a `local-path` PVC at `/data`) and `web` (nginx frontend, port 80). They communicate over `localhost` since they share the same pod network namespace. Serves `gym.lab.pcenicni.dev`. Uses WebAuthn passkey authentication - NOT behind the shared `media-authentik-forward-auth` Middleware (passkeys are bound to the specific origin and the user interacts with the login flow directly, same reasoning as `vikunja`/`seerr`). No sync-order dependencies. |
| `profilarr` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/profilarr-values.yaml` | `media` | Configuration management for Sonarr/Radarr custom formats and quality profiles ([Dictionarry-Hub/profilarr](https://github.com/Dictionarry-Hub/profilarr)). Two containers in the pod: `main` (the web UI/API, port 6868) and `parser` (custom format/quality profile testing, reached over `localhost` rather than a Docker Compose service name). `AUTH=off` - sits behind the shared forward-auth middleware like the rest of the admin-tool apps, not Profilarr's own native OIDC support. See [Media stack](https://pcenicni.dev/Nikflix/services/media-stack-deployment/). |
| `prometheus-pve-exporter` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/prometheus-pve-exporter-values.yaml` | `monitoring` | Scrapes the separate "noble" Proxmox VE cluster (3 nodes, API at `192.168.10.10:8006`, reachable from this cluster's pods) over its API using a read-only `monitoring@pve`/`PVEAuditor` token, so kube-prometheus-stack's Prometheus can feed a Grafana "Proxmox via Prometheus" dashboard. Mounts the `pve-exporter-config` SopsSecret as `/etc/pve.yml`. Not a plain `/metrics` scrape - it's a blackbox-style multi-target exporter, so its values file's `serviceMonitor` block (native to this chart version, no raw manifest needed) hits `/pve?target=192.168.10.10` and relabels the scraped series' `instance` label to the actual Proxmox host. Depends on the `pve-exporter-config` SopsSecret and `sops-secrets-operator` having synced first. |
| `jellyfin-exporter` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/jellyfin-exporter-values.yaml`, plus raw manifests in `dev/manifests/jellyfin-exporter/` | `monitoring` | Prometheus exporter for Jellyfin (on the Mac mini, outside the cluster). Calls Jellyfin's API at `https://nikflix.ca` with a dedicated API key (the `jellyfin-exporter` SopsSecret, mounted as a file) and serves `jellyfin_*` metrics (server up, library counts, now playing, users, transcodes, storage, scheduled tasks) on `:9594`, scraped through the ServiceMonitor in its values file. The manifests folder holds the "Jellyfin" Grafana dashboard (the exporter's official dashboard, loaded by the Grafana sidecar). Depends on the `jellyfin-exporter` SopsSecret and `sops-secrets-operator` having synced first. |
| `prowlarr` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/prowlarr-values.yaml` | `media` | Indexer manager - one place to configure trackers/indexers, pushed out to Sonarr, Radarr, and the downloaders. See [Media stack](https://pcenicni.dev/Nikflix/services/media-stack-deployment/). |
| `qbittorrent` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/qbittorrent-values.yaml` | `media` | Torrent download client, routed through a PIA VPN via a gluetun sidecar container in the same pod. See [Media stack](https://pcenicni.dev/Nikflix/services/media-stack-deployment/). Depends on the `qbittorrent-vpn-credentials` SopsSecret and `sops-secrets-operator` having synced first. |
| `radarr` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/radarr-values.yaml` | `media` | Movie automation - same as Sonarr, for movies. See [Media stack](https://pcenicni.dev/Nikflix/services/media-stack-deployment/). |
| `radarr-anime` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/radarr-anime-values.yaml` | `media` | A second Radarr, for anime movies only (`radarr-anime.lab.pcenicni.dev`). See [Media stack](https://pcenicni.dev/Nikflix/services/media-stack-deployment/). |
| `sabnzbd` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/sabnzbd-values.yaml` | `media` | Usenet download client - no VPN needed (provider-based, not peer-to-peer). See [Media stack](https://pcenicni.dev/Nikflix/services/media-stack-deployment/). |
| `seerr` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/seerr-values.yaml` | `media` | User-facing request portal - approved requests get forwarded to Sonarr/Radarr. Replaces the former `jellyseerr` Application (seerr-team/seerr is the same project, renamed) - deployed as a fresh instance, not migrated. See [Media stack](https://pcenicni.dev/Nikflix/services/media-stack-deployment/). |
| `helpdesk-directory-sync` | Raw manifests in `dev/manifests/helpdesk-directory-sync/` (a CronJob plus its script) | `helpdesk` | Copies authentik accounts and `Family - <name>` groups into Helpdesk's request-form pickers every 15 minutes, with the read-only `helpdesk-directory` token, and keeps Helpdesk's n8n API user and ticket webhooks in place. See [Help desk requests](https://pcenicni.dev/Nikflix/services/help-desk-requests/). |
| `helpdesk-kb-sync` | Raw manifests in `dev/manifests/helpdesk-kb-sync/` (a CronJob plus `kb_sync.py` as a ConfigMap) | `helpdesk` | Publishes the Help Desk knowledge base from the private Forgejo repository `nikflix/helpdesk-articles` every 5 minutes: creates or updates categories and articles that differ from Git, archives articles that are not in Git, and changes nothing if the repository has an error. Runs `kb_sync.py` with Frappe's Python in the Helpdesk image against the site's `sites` volume, like `helpdesk-directory-sync`. Reads the repository through Traefik with the read-only token of the Forgejo user `helpdesk-sync` (SopsSecret `helpdesk-kb-sync`). See [Help Desk](https://pcenicni.dev/Nikflix/services/help-desk/#where-the-articles-live). |
| `n8n` | Raw manifests in `dev/manifests/n8n/` (Deployment, PVC, Service, Ingress, workflows built by `scripts/n8n/build_workflows.py`) | `n8n` | [n8n](https://n8n.io) self-service approvals: carries out approved Helpdesk requests (invite a user, family group change) in authentik. `n8n.lab.pcenicni.dev` behind forward-auth (Lab Admins). Approval requests go to Gotify (lab application Approvals). See [Help desk requests](https://pcenicni.dev/Nikflix/services/help-desk-requests/). |
| `gotify` | Raw manifests in `dev/manifests/gotify/` (Gotify, iGotify assistant, gotify-bridge) | `gotify` | [Gotify](https://gotify.net) push notifications with authentik sign-in (OIDC), the [iGotify](https://github.com/androidseb25/iGotify-Notification-Assistent) assistant for iPhones, and gotify-bridge (setup page `notify.nikflix.ca/setup`, lab-alert and announcement fan-out, personal notifications from n8n). See [Notifications (Gotify)](https://pcenicni.dev/Nikflix/services/notifications/). |
| `sla` | Helm chart `prometheus-blackbox-exporter` from the Prometheus Community chart repository (values in `dev/values/blackbox-exporter-values.yaml`) plus raw manifests in `dev/manifests/sla/` | `monitoring` | SLA tracking. The blackbox exporter probes every service once a minute (in-cluster health endpoint per app; Traefik ingress with TLS verified, the Kubernetes API, the Proxmox UIs and the NAS for the platform tier). A dedicated Prometheus (`Prometheus` resource `sla`, 400-day retention, ~0.6 GB/year) scrapes only those probes - the main Prometheus keeps 3 days and would need ~20 GB for 30. Grafana reads it through the `Prometheus (SLA)` datasource (uid `prometheus-sla`) for the **Uptime & SLA** dashboard (generated by `scripts/gen_sla_dashboard.py`): availability, SLA met/missed against a selectable target, error budget, total "everything up" time, per-service table, up/down timeline, probe latency, certificate expiry, node and Proxmox host uptime. Add a service by appending a target to the values file. |
| `authentik-branding` | Raw manifests in `dev/manifests/authentik-branding/` | `authentik` | ConfigMap with the login page's logo, favicon, background and fonts, mounted into the authentik server. The brand settings that use it are in the authentik blueprint - see [Identity: Login page](https://pcenicni.dev/Nikflix/services/identity/#login-page). |
| `cf-ddns` | Raw manifests in `dev/manifests/cf-ddns/` | `cf-ddns` | Cloudflare dynamic DNS for the records that point at the site's WAN IP (`nikflix.ca`, `vpn.pcenicni.dev`). |
| `bookorbit` | Raw manifests in `dev/manifests/bookorbit/` (BookOrbit, its PostgreSQL with pgvector, Ingress) | `bookorbit` | [BookOrbit](https://github.com/bookorbit/bookorbit): Books for Nikflix users at `books.nikflix.ca`. Read-only NFS library (`media/books`), authentik sign-in (OIDC, application **Books**). Needs the `bookorbit` SopsSecret. See [Books](https://pcenicni.dev/Nikflix/services/books/). |
| `dashboard` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/dashboard-values.yaml` | `dashboard` | The users' Homepage at `dash.nikflix.ca`: a link to every public Nikflix app. authentik forward-auth through the **Nikflix outpost**. Separate from the admin `homepage`. See [Dashboard](https://pcenicni.dev/Nikflix/services/dashboard/). |
| `listmonk` | Raw manifests in `dev/manifests/listmonk/` (listmonk, its PostgreSQL, the `listmonk-sync` CronJob, Ingress) | `listmonk` | [listmonk](https://listmonk.app) email announcements at `news.nikflix.ca`. Admin sign-in with authentik (Lab Admins). `listmonk-sync` copies authentik accounts and family groups into its lists. Needs the `listmonk` SopsSecret. See [Newsletter](https://pcenicni.dev/Nikflix/services/newsletter/). |
| `cilium` | Helm chart `cilium` from `helm.cilium.io`, values in `dev/values/cilium-values.yaml` | `kube-system` | CNI and kube-proxy replacement. Installed by hand during the Flannel cutover, then adopted. **Manual sync only** (no automated sync policy) - see the [Cilium migration](https://pcenicni.dev/Nikflix/operations/cilium-migration/). |
| `harbor` | Helm chart `harbor` from `helm.goharbor.io`, values in `dev/values/harbor-values.yaml` | `harbor` | Container registry at `registry.lab.pcenicni.dev`, with Trivy scanning and authentik OIDC. Depends on the `harbor-secrets` SopsSecret. |
| `kyverno`, `kyverno-policies` | Helm chart `kyverno` (values in `dev/values/kyverno-values.yaml`), plus raw ClusterPolicies in `dev/manifests/kyverno-policies/` | `kyverno` | Admission policy engine and its policies - see [Security](https://pcenicni.dev/Nikflix/current/security/#kyverno-policies). Policies need `kyverno` synced first. |
| `network-policies` | Raw manifests in `dev/manifests/network-policies/` | (per namespace) | Default-deny NetworkPolicies per app namespace, enforced by Cilium since 2026-12-04 - see [Security](https://pcenicni.dev/Nikflix/current/security/#network-policies). |
| `dispatcharr` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/dispatcharr-values.yaml` | `media` | IPTV tuner and guide for Jellyfin Live TV. UI at `dispatcharr.lab.pcenicni.dev` (forward-auth); LoadBalancer `dispatcharr-tuner` on `192.168.10.241:9191` for Jellyfin, allowed only from the Mac mini (`allow-jellyfin-dispatcharr` in `manifests/network-policies/media.yaml`). See [Media stack settings: Live TV](https://pcenicni.dev/Nikflix/services/media-stack/#live-tv-dispatcharr). |
| `rewindarr` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/rewindarr-values.yaml` | `media` | Per-user Jellyfin statistics and yearly Rewind (`rewind.nikflix.ca`, own sign-in through Jellyfin). Reads from Tracearr - see [Media stack settings: Rewindarr](https://pcenicni.dev/Nikflix/services/media-stack/#rewindarr). |
| `tracearr` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/tracearr-values.yaml` | `media` | Playback monitoring for Jellyfin, LAN only behind forward-auth (Lab Admins) - see [Media stack settings: Tracearr](https://pcenicni.dev/Nikflix/services/media-stack/#tracearr). |
| `wireguard` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/wireguard-values.yaml` | `wireguard` | wg-easy remote-access VPN: UDP 51820 on `192.168.10.244`, web UI `wg.lab.pcenicni.dev` behind forward-auth. |
| `netbird` | Helm chart `netbird` (version `2.0.1`) from `https://netbirdio.github.io/helms`, values in `dev/values/netbird-values.yaml` | `netbird` | NetBird mesh VPN server (management, signal, relay, dashboard) at `netbird.nikflix.ca`, public through Nginx Proxy Manager. STUN on UDP 3478 at `192.168.10.242`. Sign-in through the embedded IdP with authentik as a connector (provider slug `netbird`). Depends on `netbird-secrets` (`dev/manifests/secrets/netbird.yaml`) and on the authentik blueprint. NPM, UniFi, Pi-hole and dashboard settings are by hand - see [NetBird](https://pcenicni.dev/Nikflix/services/netbird/). |
| `sonarr` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/sonarr-values.yaml` | `media` | TV automation - tracks wanted episodes, searches indexers, sends grabs to a downloader, imports finished files. See [Media stack](https://pcenicni.dev/Nikflix/services/media-stack-deployment/). |
| `sonarr-anime` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/sonarr-anime-values.yaml` | `media` | A second Sonarr, for anime series only (`sonarr-anime.lab.pcenicni.dev`). See [Media stack](https://pcenicni.dev/Nikflix/services/media-stack-deployment/). |
| `sops-secrets-operator` | Helm chart `sops-secrets-operator` from the isindir chart repository, values in `dev/values/sops-secrets-operator-values.yaml` | `sops` | Watches `SopsSecret` custom resources cluster-wide and decrypts them into real Kubernetes Secrets - see [Secrets management](#secrets-management). |
| `traefik` | Helm chart `traefik` from the official traefik chart repository, values in `dev/values/traefik-values.yaml` | `traefik` | Ingress controller. Brought under GitOps at the chart version already running (`traefik-41.0.2`) - see [Applications brought under GitOps](#applications-brought-under-gitops). `ingress-apps` routes through this. Syncs with `ServerSideApply=true`. |
| `vikunja` | Helm chart `vikunja` from the OCI registry (`oci://ghcr.io/go-vikunja/helm-chart`, version `2.4.0`), values in `dev/values/vikunja-values.yaml` | `vikunja` | Self-hosted task manager ([vikunja.io](https://vikunja.io)) - todo lists and project boards. Single Go binary with embedded frontend, SQLite database on a `local-path` PVC. Serves `vikunja.lab.pcenicni.dev`. OIDC-wired against Authentik (provider slug `vikunja`, application slug `vikunja`) - see [SSO / authentik](https://pcenicni.dev/Nikflix/services/identity/). Local (username/password) auth is disabled; OIDC is the only login path. OIDC client_id and client_secret come from `vikunja-oidc-secret` (decrypted from `dev/manifests/secrets/vikunja-oidc-secret.yaml`). NOT behind the shared `media-authentik-forward-auth` Middleware - Vikunja has its own OIDC login flow (same reasoning as `seerr`). Depends on `sops-secrets-operator` having synced first (for `vikunja-oidc-secret`) and on `authentik`'s blueprint having synced first (for the provider/application to exist). |
| `forgejo` | Raw manifests in `dev/manifests/forgejo/` (Forgejo, its PostgreSQL, Ingress, SSH IngressRouteTCP) | `forgejo` | [Forgejo](https://forgejo.org) Git server at `git.lab.pcenicni.dev`, LAN only. Rootless image `code.forgejo.org/forgejo/forgejo`. The Forgejo work dir (repositories, LFS, attachments, `app.ini`, SSH host keys) is the NAS share `192.168.50.105:/export/forgejo-disk` (folder owned by UID/GID 1000; one disk, not the mergerfs pool, because git cannot write through NFS on mergerfs); PostgreSQL and the job queues are on `local-path`. Settings are `GITEA__*` environment variables (ConfigMap `forgejo-env`), applied to `app.ini` on every start. Sign-in is authentik OIDC only (Lab Admins; the `Forgejo Admins` group gives site admin) - the init container creates or updates the `Pcenicni.dev` sign-in source (its name is the button text). Git over SSH goes through Traefik's `ssh` entrypoint (port 22 on `192.168.10.240`) to Forgejo's built-in SSH server. Depends on the `forgejo` SopsSecrets (`dev/manifests/secrets/forgejo.yaml`). |
| `argocd` | Raw manifests (vendored upstream install manifest) in `dev/manifests/argocd/` | `argocd` | The rest of ArgoCD's own install, beyond what `argocd-config` manages - CRDs, controllers, RBAC. ArgoCD managing itself - see [Applications brought under GitOps](#applications-brought-under-gitops). |
| `argocd-config` | Raw manifests in `dev/manifests/argocd-config/` | `argocd` | Patches the `argocd-cm`, `argocd-rbac-cm`, and `argocd-cmd-params-cm` ConfigMaps that ArgoCD's own install created. Wires up OIDC login against authentik, maps the `ArgoCD Admins`/`ArgoCD Viewers` authentik groups to ArgoCD's built-in `admin`/`readonly` roles, and keeps `argocd-server` running in `--insecure` mode since Traefik terminates TLS. Also owns three `ServiceMonitor` resources (`servicemonitors.yaml`) for ArgoCD's `argocd-metrics`, `argocd-server-metrics`, and `argocd-notifications-controller-metrics` Services - the vendored `argocd` install creates those Services but no ServiceMonitor, so kube-prometheus-stack's Prometheus never scraped `argocd_*` metrics without these, leaving the community "ArgoCD" Grafana dashboard (ID 14584) empty. |
| `authentik-outpost` | Raw manifests in `dev/manifests/authentik-outpost/` | `authentik` | Deployment/Service for the media stack's authentik proxy outpost - see [SSO: authentik forward-auth](https://pcenicni.dev/Nikflix/services/media-stack-deployment/#sign-in-authentik-forward-auth). Not authentik-managed (no service-connection configured), so tracked like any other by-hand Deployment. Also carries its own ServiceMonitor for its `:9300` metrics port - most of the Grafana authentik dashboard's panels are `authentik_outpost_*` metrics that only this outpost exports, not the main server/worker (see `authentik`'s row above). Depends on the `authentik` Application's blueprint and the `authentik-outpost-media-token` SopsSecret. |
| `cluster-issuers` | Raw manifests in `dev/manifests/cluster-issuers/` | `cert-manager` | cert-manager `ClusterIssuer` resources. The manifests define a Let's Encrypt staging issuer and a Let's Encrypt production issuer, both through a Cloudflare DNS-01 challenge for the `pcenicni.dev` zone. |
| `coredns` | Raw manifests in `dev/manifests/coredns/` | `kube-system` | Patches the `coredns` ConfigMap Talos's own bootstrap installed, so pods resolve four `*.lab.pcenicni.dev` hostnames to Traefik's in-cluster IP directly instead of falling through to public DNS - see [SSO / authentik](https://pcenicni.dev/Nikflix/services/identity/). |
| `ingress-apps` | Raw manifests in `dev/manifests/ingress-apps/` | `default` (each resource sets its own namespace) | `Ingress` resources for ArgoCD, Headlamp, Grafana, and authentik. Each resource routes traffic through Traefik and requests a certificate from the `letsencrypt-prod` cluster issuer. |
| `media-forward-auth` | Raw manifests in `dev/manifests/media-forward-auth/` | `media` | Traefik `Middleware` for the media stack's authentik SSO - see [SSO: authentik forward-auth](https://pcenicni.dev/Nikflix/services/media-stack-deployment/#sign-in-authentik-forward-auth). Depends on `authentik-outpost` having synced first. |
| `metallb-pool` | Raw manifests in `dev/manifests/metallb-pool/` | `metallb-system` | MetalLB `IPAddressPool` and `L2Advertisement` resources. These resources give MetalLB the address range `192.168.10.240`–`192.168.10.245` to assign to `LoadBalancer` services. |
| `oidc-rbac` | Raw manifests in `dev/manifests/oidc-rbac/` | `default` (all resources are cluster-scoped) | `ClusterRoleBinding` resources granting Kubernetes RBAC to the cluster-wide `k8s-human-access` and `headlamp` OIDC identity spaces from the Talos `AuthenticationConfiguration` (live on all three control-plane nodes) - see [Cluster-wide OIDC / RBAC](https://pcenicni.dev/Nikflix/services/identity/#kubernetes-sign-in-oidc-and-rbac). |
| `secrets` | Raw manifests (SOPS-encrypted) in `dev/manifests/secrets/` | `authentik` (each resource sets its own namespace) | `SopsSecret` resources for authentik, Grafana, ArgoCD, and Headlamp's OIDC credentials, ArgoCD's database credentials - see [Secrets management](#secrets-management). Depends on `sops-secrets-operator` having synced first. |

Every Application above, except `cilium`, uses automated sync with
`prune: true` and `selfHeal: true`. `cilium` syncs by hand only (see the
comment in `dev/apps/cilium.yaml`). Automated sync means ArgoCD applies matching changes
from git automatically, removes resources that git no longer defines,
and reverts manual changes made directly in the cluster.

## Admin documentation for the apps

How each app is set up and run is on the docs site, not in this README:

| Topic | Page |
|---|---|
| authentik: blueprint and groups, login page, who may sign in to what, Kubernetes OIDC and RBAC, Jellyfin LDAP, the admin account | [Identity (authentik)](https://pcenicni.dev/Nikflix/services/identity/) |
| Media stack: charts, NAS storage, qBittorrent VPN, first-time setup, forward-auth | [Media stack deployment](https://pcenicni.dev/Nikflix/services/media-stack-deployment/) |
| Settings inside the media apps (not in git) | [Media stack settings](https://pcenicni.dev/Nikflix/services/media-stack/) |
| Notifications (Gotify): senders, tokens, announcements | [Notifications](https://pcenicni.dev/Nikflix/services/notifications/) |
| n8n workflows: what each one does, how to change them, the keys they use | [Automation (n8n)](https://pcenicni.dev/Nikflix/services/automation/) |
| Help Desk and its request forms | [Help Desk](https://pcenicni.dev/Nikflix/services/help-desk/), [Help Desk requests](https://pcenicni.dev/Nikflix/services/help-desk-requests/) |
| Homepage dashboard | [Homepage](https://pcenicni.dev/Nikflix/services/homepage/) |
| NetBird: sign-in, groups and policies, first-time setup, NPM and UniFi steps | [NetBird](https://pcenicni.dev/Nikflix/services/netbird/), [Add a machine to NetBird](https://pcenicni.dev/Nikflix/tutorials/add-a-machine-to-netbird/) |
| LAN DNS (Pi-hole wildcard) and the removed external-dns | [Networking: DNS](https://pcenicni.dev/Nikflix/reference/networking/#dns) |

## Secrets management

Every secret this repo needs (authentik's `secret_key`, its Postgres
credentials, its `akadmin` bootstrap password, and the OAuth2 client
id/secret pairs for the Grafana/ArgoCD/Headlamp integrations above) is
[SOPS](https://github.com/getsops/sops)-encrypted with
[age](https://github.com/FiloSottile/age) and committed as ciphertext under
`dev/manifests/secrets/` - never plaintext in git. `sops-secrets-operator`
(see the Applications table above) watches those `SopsSecret` custom
resources in-cluster and decrypts them into real `Secret` objects; the apps
that need them (authentik, Grafana, argocd-cm) reference those Secrets by
name, mostly via each chart's `existingSecret`/`envFromSecret` support or a
plain `secretKeyRef`.

`.sops.yaml` at the repo root scopes encryption to
`argocd/*/manifests/secrets/*.yaml` and to only the `data`/`stringData`
fields within them - everything else in those files (names, namespaces,
labels, comments) stays plaintext so diffs and reviews stay readable.

### Bootstrapping (once per cluster)

Like `cluster-issuers`' `cloudflare-api-token` Secret, the age decryption key
is a chicken-and-egg dependency: it has to exist in the cluster *before*
`sops-secrets-operator` can decrypt anything, so it can't itself be a
`SopsSecret`. Generate and install it by hand, once per cluster:

```sh
age-keygen -o age-key.txt
kubectl create namespace sops
kubectl -n sops create secret generic sops-age-key --from-file=keys.txt=age-key.txt
```

Save `age-key.txt` somewhere durable outside git (a password manager) - it's
the only way to decrypt or re-encrypt anything under `dev/manifests/secrets/`
in the future. Put the `# public key:` line `age-keygen` printed into
`.sops.yaml`'s `age:` field so `sops -e` encrypts against it.

### Editing an encrypted secret

```sh
export SOPS_AGE_KEY_FILE=/path/to/age-key.txt   # or ~/.config/sops/age/keys.txt
sops argocd/dev/manifests/secrets/authentik-config.yaml
```

`sops` decrypts to a scratch file, opens your `$EDITOR`, and re-encrypts on
save - the ciphertext in git never needs manual handling. To add a brand new
`SopsSecret`, write it as plaintext YAML first, then run
`sops --encrypt --in-place <file>` once.

## Bootstrap procedure

Use this procedure only once per cluster, when ArgoCD does not yet run
in that cluster. No GitOps method can deploy the first GitOps
controller, so this first step is a manual step.

1. Install ArgoCD in the cluster by hand.
2. Run these commands:
   ```sh
   kubectl apply -f argocd/bootstrap/root-app-shared.yaml
   kubectl apply -f argocd/bootstrap/root-app-dev.yaml
   ```
   Use `root-app-prod.yaml` instead of `root-app-dev.yaml` once the
   production cluster exists.

NOTE: Do not apply any other Application manifest in this repository
by hand. After step 2, ArgoCD creates and syncs every other
Application from git automatically.

After you apply the root Applications, ArgoCD reads them. Each root
Application points at one path in this git repository — `argocd/shared/apps`
or `argocd/dev/apps` (or `argocd/prod/apps`) — with `recurse: false`,
so it only reads Application manifests directly in that `apps/`
directory. It does not treat files under `values/` or `manifests/` as
separate Applications — each child Application reads those
directories as its own source. ArgoCD then creates each child
Application listed in the table above, and each child Application
syncs its own chart or manifests. This chain, from a root Application
down through the child Applications, is the app-of-apps pattern. It
also applies to the root Application manifests themselves: after the
first manual apply, ArgoCD reconciles future changes to them from git.

## Placeholders to check before you sync

Every Application manifest in `dev/apps/` and every
`bootstrap/root-app-*.yaml` sets `repoURL` to
`https://github.com/nikpcenicni/Nikflix.git`. If this repository is ever
forked or moved to a different remote, update `repoURL` in all of these
manifests to match — find every occurrence with `grep -rl 'repoURL:' argocd`.

NOTE: `authentik`, `secrets`, and `argocd-config` need the
`sops-secrets-operator` Application synced first, and that operator needs
the `sops-age-key` Secret bootstrapped by hand - see [Secrets
management](#secrets-management)'s "Bootstrapping" steps. Until that Secret
exists, `sops-secrets-operator`'s pod runs fine but every `SopsSecret`
fails to decrypt, and authentik's pods sit in `ContainerCreating` waiting on
Secrets that never appear.

NOTE: The `cluster-issuers` Application needs the `cert-manager` Application
synced first (for the CRDs and controller), and a secret named
`cloudflare-api-token` already in the cluster (see [Secrets
management](#secrets-management)).

NOTE: The `metallb-pool` Application needs the `metallb` Application synced
first, for MetalLB's CRDs and controller.

NOTE: The `ballast` Application needs the `cert-manager` Application synced
first (for its own self-signed Issuer/Certificate that backs its admission
webhook's serving certificate) and the `metrics-server` Application synced
first (so its default `MetricsSource` has the Metrics API to read from).

## Applications brought under GitOps

ArgoCD, cert-manager, MetalLB, Traefik, and Headlamp were all originally
installed by hand, before this repo tracked them as Applications. Each is
now onboarded (`argocd`, `cert-manager`, `metallb`, `traefik`, `headlamp` in
the table above), pinned to the exact chart/manifest version already
running, so onboarding was a no-op sync against the live cluster rather
than a redeploy.

cert-manager, MetalLB, and Traefik are plain Helm-chart Applications, the
same pattern as `alloy` or `kube-prometheus-stack` - see [Helm-chart
Applications](#applications-dev) above. Their values files reproduce
exactly what `helm get values <release> -n <namespace>` showed for the
by-hand install, so the first sync changes nothing.

ArgoCD itself is the interesting case, since it means ArgoCD manages its
own install. `dev/manifests/argocd/install.yaml` is a vendored copy of the
official install manifest for the exact version already running, with five
resources deliberately removed - `argocd-cm`, `argocd-rbac-cm`, and
`argocd-cmd-params-cm` (already fully owned by `argocd-config`, which
patches in real OIDC/RBAC/insecure-mode config), and `argocd-secret` /
`argocd-notifications-secret` (hold live runtime state - the admin
password hash, JWT signing key, and notification credentials - that
ArgoCD generates itself; re-applying upstream's empty placeholder version
of either would wipe that out and break login). See the comment at the
top of that file for how to carry this forward on a future ArgoCD upgrade.
