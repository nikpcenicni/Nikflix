# ArgoCD app-of-apps

This directory holds the GitOps configuration for every cluster's
[core platform applications](../docs/architecture/talos.md#core-platform-applications).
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
│   ├── apps/
│   ├── values/
│   └── manifests/
├── dev/                       # Applications specific to the development cluster
│   ├── apps/
│   │   ├── alloy.yaml
│   │   ├── authentik.yaml
│   │   ├── ballast.yaml
│   │   ├── bazarr.yaml
│   │   ├── bazarr-anime.yaml
│   │   ├── cert-manager.yaml
│   │   ├── headlamp.yaml
│   │   ├── homepage.yaml
│   │   ├── kube-prometheus-stack.yaml
│   │   ├── loki.yaml
│   │   ├── metallb.yaml
│   │   ├── metrics-server.yaml
│   │   ├── opengym.yaml
│   │   ├── profilarr.yaml
│   │   ├── prometheus-pve-exporter.yaml
│   │   ├── prowlarr.yaml
│   │   ├── qbittorrent.yaml
│   │   ├── radarr.yaml
│   │   ├── radarr-anime.yaml
│   │   ├── sabnzbd.yaml
│   │   ├── seerr.yaml
│   │   ├── sonarr.yaml
│   │   ├── sonarr-anime.yaml
│   │   ├── sops-secrets-operator.yaml
│   │   ├── traefik.yaml
│   │   ├── vikunja.yaml
│   │   ├── argocd.yaml
│   │   ├── argocd-config.yaml
│   │   ├── authentik-outpost.yaml
│   │   ├── cluster-issuers.yaml
│   │   ├── coredns.yaml
│   │   ├── ingress-apps.yaml
│   │   ├── media-forward-auth.yaml
│   │   ├── metallb-pool.yaml
│   │   ├── oidc-rbac.yaml
│   │   └── secrets.yaml
│   ├── values/
│   │   ├── alloy-values.yaml
│   │   ├── authentik-values.yaml
│   │   ├── ballast-values.yaml
│   │   ├── bazarr-values.yaml
│   │   ├── bazarr-anime-values.yaml
│   │   ├── cert-manager-values.yaml
│   │   ├── headlamp-values.yaml
│   │   ├── homepage-values.yaml
│   │   ├── kube-prometheus-stack-values.yaml
│   │   ├── loki-values.yaml
│   │   ├── metallb-values.yaml
│   │   ├── metrics-server-values.yaml
│   │   ├── opengym-values.yaml
│   │   ├── profilarr-values.yaml
│   │   ├── prometheus-pve-exporter-values.yaml
│   │   ├── prowlarr-values.yaml
│   │   ├── qbittorrent-values.yaml
│   │   ├── radarr-values.yaml
│   │   ├── radarr-anime-values.yaml
│   │   ├── sabnzbd-values.yaml
│   │   ├── seerr-values.yaml
│   │   ├── sonarr-values.yaml
│   │   ├── sonarr-anime-values.yaml
│   │   ├── sops-secrets-operator-values.yaml
│   │   ├── traefik-values.yaml
│   │   └── vikunja-values.yaml
│   └── manifests/
│       ├── argocd/              # vendored copy of ArgoCD's own install manifest
│       ├── argocd-config/
│       ├── authentik-outpost/
│       ├── cluster-issuers/
│       ├── coredns/
│       ├── ingress-apps/
│       ├── media-forward-auth/
│       ├── metallb-pool/
│       ├── oidc-rbac/
│       └── secrets/            # SOPS-encrypted SopsSecret resources - see "Secrets management" below
└── prod/                      # Applications specific to the production cluster (empty scaffold)
    ├── apps/
    ├── values/
    └── manifests/
```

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

- **Helm-chart Applications** (`alloy`, `authentik`,
  `kube-prometheus-stack`, `loki`, `sops-secrets-operator` in `dev/`) each
  use two sources: a Helm chart from an upstream chart repository, and this
  git repository for the matching values file in that cluster's `values/`.
  ArgoCD calls this a
  [multi-source Application](https://argo-cd.readthedocs.io/en/stable/user-guide/multiple_sources/).
- **Raw-manifest Applications** (`argocd`, `argocd-config`,
  `authentik-outpost`, `cluster-issuers`, `coredns`,
  `ingress-apps`, `media-forward-auth`, `metallb-pool`,
  `oidc-rbac`, `secrets` in `dev/`) each use one source: a directory of
  plain Kubernetes manifests under that cluster's `manifests/`.

## Applications (dev)

| Application | Deploys | Namespace | Purpose |
|---|---|---|---|
| `alloy` | Helm chart `alloy` from the Grafana chart repository, values in `dev/values/alloy-values.yaml` | `monitoring` | Per-node log shipper. Alloy runs as a DaemonSet on every node and sends pod logs to Loki. |
| `authentik` | Helm chart `authentik` from the authentik chart repository, values in `dev/values/authentik-values.yaml` | `authentik` | Identity provider (SSO). Serves `auth.lab.pcenicni.dev`. Its values file embeds a declarative [blueprint](https://docs.goauthentik.io/customize/blueprints/) (`authentik-blueprints` ConfigMap) that creates the OAuth2/OIDC provider, application, and RBAC groups for Grafana, ArgoCD, and Headlamp - see [SSO / authentik](#sso--authentik). The server and worker pods each expose their own `:9300` metrics endpoint; `server.metrics`/`worker.metrics` (chart-native `enabled`/`serviceMonitor.enabled`, not raw manifests) turn on the Service + ServiceMonitor pair for each, feeding a Grafana authentik dashboard. Depends on `sops-secrets-operator` and `secrets` having synced first. |
| `ballast` | Helm chart `ballast` from `ghcr.io/tight-line/charts` (OCI), values in `dev/values/ballast-values.yaml` | `ballast` | [Ballast](https://github.com/Tight-Line/ballast) - auto-rightsizing operator. Measures real CPU/memory/ephemeral-storage usage per workload (via `metrics-server` and the kubelet Summary API) and applies rightsized requests/limits, either at admission or on already-running pods through the in-place pod resize API. This Application installs the operator, its CRDs (`WorkloadProfile`, `ClusterResourcePolicy`/`ResourcePolicy`, `MetricsSource`, `BallastConfig`), and its cert-manager-backed admission webhook - it is opt-in per workload via a `ballast.tightlinesoftware.com/mode` label on the workload's pod template (set through `defaultPodOptions.labels` in that app-template Application's own values file, not here). **Nothing is enrolled any more** (2026-12-05): Ballast sized pods from idle usage - memory and ephemeral-storage limits far below what imports, unpacking and page loads need - and OOM-killed or evicted Homepage, qBittorrent and Sonarr. Every workload now uses the resources in its own values file. Bundles its own Valkey instance (PVC-backed, `local-path`) for usage history. Depends on `cert-manager` having synced first (the chart's own self-signed Issuer/Certificate for its webhook's serving certificate) and `metrics-server` having synced first (its default `MetricsSource` needs the Metrics API to actually read from). |
| `bazarr` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/bazarr-values.yaml` | `media` | Subtitle automation - watches the Sonarr/Radarr libraries and fetches matching subtitles. See [Media stack](#media-stack). |
| `bazarr-anime` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/bazarr-anime-values.yaml` | `media` | A second Bazarr, for the anime Sonarr/Radarr (`bazarr-anime.lab.pcenicni.dev`). See [Media stack](#media-stack). |
| `cert-manager` | Helm chart `cert-manager` from the jetstack chart repository, values in `dev/values/cert-manager-values.yaml` | `cert-manager` | Issues and renews TLS certificates. Brought under GitOps at the chart version already running (`cert-manager-v1.21.0`) - see [Applications brought under GitOps](#applications-brought-under-gitops). `cluster-issuers` depends on this. Syncs with `ServerSideApply=true`, same annotation-size reasoning as `kube-prometheus-stack`. |
| `headlamp` | Helm chart `headlamp` from the Headlamp chart repository, values in `dev/values/headlamp-values.yaml` | `headlamp` | Web-based Kubernetes dashboard. Brought under GitOps at the chart version already running (`headlamp-0.43.0`). SSO-wired against authentik - see [SSO / authentik](#sso--authentik) and [Cluster-wide OIDC / RBAC](#cluster-wide-oidc--rbac). Depends on the `headlamp-oidc` SopsSecret and `sops-secrets-operator` having synced first. |
| `helpdesk` | Helm chart `erpnext` from the Frappe chart repository (`helm.erpnext.com`, generic for any Frappe app image), values in `dev/values/helpdesk-values.yaml` | `helpdesk` | [Frappe Helpdesk](https://frappe.io/helpdesk) - ticketing. Runs `ghcr.io/frappe/helpdesk` (Frappe + Telephony + Helpdesk) for every role: nginx, gunicorn, socket.io, three worker queues, scheduler. Brings its own MariaDB (the chart's `mariadb-sts`, official image) and Valkey cache/queue - no Bitnami images. The shared `sites` volume is `local-path` (ReadWriteOnce), so all Frappe pods run on that PV's node. Site `helpdesk.lab.pcenicni.dev`, created once by the `helpdesk-create-site` Job (fixed job names - the chart's default timestamped names would re-run on every ArgoCD sync). Frappe's own login page plus "Login with authentik" (OIDC via a Frappe Social Login Key named `authentik`; client credentials from the `helpdesk-oidc` SopsSecret, which exists in both the `authentik` and `helpdesk` namespaces), not forward-auth (it would also block the customer portal). MariaDB root and Administrator passwords come from the `helpdesk` SopsSecret. |
| `homepage` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/homepage-values.yaml` | `homepage` | [Homepage](https://gethomepage.dev) - admin overview dashboard for every app in this cluster, grouped into sections (Media Requests, Arr Stack, Downloads, Apps, Monitoring, Platform) with live per-tile status widgets - see [Homepage](#homepage). Serves `dash.lab.pcenicni.dev`. Deliberately *not* the bare `lab.pcenicni.dev` apex: that single-label name was shadowed by the Pangolin `*.pcenicni.dev` wildcard CNAME in the public Cloudflare zone (Pangolin is now removed; delete that record), so unlike every other `*.lab.pcenicni.dev` host (which cleanly NXDOMAINs if a client's DNS ever slips off the pi-hole override), the apex would need a permanent placeholder record to avoid falling through to Pangolin - and that placeholder itself is publicly resolvable/proxied, so any client that queries public DNS for it even briefly gets routed to a live Cloudflare edge with nothing behind it (a 522), instead of just failing to resolve like its siblings. `dash.` avoids that whole failure class the same way the rest of the stack does. Behind the same domain-level `media-authentik-forward-auth` Middleware the media stack uses (cross-namespace reference), since it surfaces status/tokens for every other admin tool. Depends on `authentik-outpost` having synced first, same as the media stack. |
| `kube-prometheus-stack` | Helm chart `kube-prometheus-stack` from the Prometheus Community chart repository, values in `dev/values/kube-prometheus-stack-values.yaml` | `monitoring` | Metrics and dashboards. The chart installs Prometheus and Grafana. The dev cluster's values file disables Alertmanager and configures Grafana's `auth.generic_oauth` against authentik, mapping the `Grafana Admins`/`Grafana Editors`/`Grafana Viewers` authentik groups to Grafana's Admin/Editor/Viewer org roles. Syncs with `ServerSideApply=true` - the prometheus-operator CRDs this chart installs are too large for client-side apply's `last-applied-configuration` annotation (hits Kubernetes' 262144-byte annotation limit). |
| `loki` | Helm chart `loki` from the Grafana chart repository, values in `dev/values/loki-values.yaml` | `monitoring` | Log storage. Loki stores the logs that Alloy sends to it. The dev cluster's values file sets single-binary mode with filesystem storage. |
| `maintainerr` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/maintainerr-values.yaml` | `media` | [Maintainerr](https://maintainerr.info) - rule-based library cleanup. Uses Jellyfin watch data, Seerr requests and Sonarr/Radarr to remove or unmonitor media matching its rules (after an optional "leaving soon" collection). Serves `maintainerr.lab.pcenicni.dev` behind the shared forward-auth middleware (own authentik proxy provider on the media outpost). Connections are configured in its own Settings UI and stored on its `local-path` PVC. Not enrolled in Ballast. |
| `metallb` | Helm chart `metallb` from the official metallb chart repository, values in `dev/values/metallb-values.yaml` | `metallb-system` | Assigns LoadBalancer IPs on bare metal. Brought under GitOps at the chart version already running (`metallb-0.16.1`) - see [Applications brought under GitOps](#applications-brought-under-gitops). `metallb-pool` depends on this. Syncs with `ServerSideApply=true`. |
| `metrics-server` | Helm chart `metrics-server` from the official metrics-server chart repository, values in `dev/values/metrics-server-values.yaml` | `kube-system` | Kubernetes Metrics API (`kubectl top nodes`/`kubectl top pods`). Runs with `--kubelet-insecure-tls` - confirmed live as necessary: Talos's kubelet serving certs are valid but only SAN the node's hostname, not its IP, so scraping via `InternalIP` (this chart's default preferred address type) fails certificate verification otherwise. This only disables metrics-server's outbound verification of each kubelet's own cert; the Metrics API it serves to callers (`kubectl top`, Ballast, HPA) still goes over its own generated serving certificate. `ballast` depends on this for its default `kubernetesMetrics` `MetricsSource`. |
| `opengym` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/opengym-values.yaml` | `opengym` | Self-hosted gym and bodyweight workout tracker ([duartesantos8/opengym](https://github.com/duartesantos8/opengym)). Two containers in one pod: `api` (Go backend, port 3000, SQLite database on a `local-path` PVC at `/data`) and `web` (nginx frontend, port 80). They communicate over `localhost` since they share the same pod network namespace. Serves `gym.lab.pcenicni.dev`. Uses WebAuthn passkey authentication - NOT behind the shared `media-authentik-forward-auth` Middleware (passkeys are bound to the specific origin and the user interacts with the login flow directly, same reasoning as `vikunja`/`seerr`). No sync-order dependencies. |
| `profilarr` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/profilarr-values.yaml` | `media` | Configuration management for Sonarr/Radarr custom formats and quality profiles ([Dictionarry-Hub/profilarr](https://github.com/Dictionarry-Hub/profilarr)). Two containers in the pod: `main` (the web UI/API, port 6868) and `parser` (custom format/quality profile testing, reached over `localhost` rather than a Docker Compose service name). `AUTH=off` - sits behind the shared forward-auth middleware like the rest of the admin-tool apps, not Profilarr's own native OIDC support. See [Media stack](#media-stack). |
| `prometheus-pve-exporter` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/prometheus-pve-exporter-values.yaml` | `monitoring` | Scrapes the separate "noble" Proxmox VE cluster (3 nodes, API at `192.168.10.10:8006`, reachable from this cluster's pods) over its API using a read-only `monitoring@pve`/`PVEAuditor` token, so kube-prometheus-stack's Prometheus can feed a Grafana "Proxmox via Prometheus" dashboard. Mounts the `pve-exporter-config` SopsSecret as `/etc/pve.yml`. Not a plain `/metrics` scrape - it's a blackbox-style multi-target exporter, so its values file's `serviceMonitor` block (native to this chart version, no raw manifest needed) hits `/pve?target=192.168.10.10` and relabels the scraped series' `instance` label to the actual Proxmox host. Depends on the `pve-exporter-config` SopsSecret and `sops-secrets-operator` having synced first. |
| `prowlarr` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/prowlarr-values.yaml` | `media` | Indexer manager - one place to configure trackers/indexers, pushed out to Sonarr, Radarr, and the downloaders. See [Media stack](#media-stack). |
| `qbittorrent` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/qbittorrent-values.yaml` | `media` | Torrent download client, routed through a PIA VPN via a gluetun sidecar container in the same pod. See [Media stack](#media-stack). Depends on the `qbittorrent-vpn-credentials` SopsSecret and `sops-secrets-operator` having synced first. |
| `radarr` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/radarr-values.yaml` | `media` | Movie automation - same as Sonarr, for movies. See [Media stack](#media-stack). |
| `radarr-anime` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/radarr-anime-values.yaml` | `media` | A second Radarr, for anime movies only (`radarr-anime.lab.pcenicni.dev`). See [Media stack](#media-stack). |
| `sabnzbd` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/sabnzbd-values.yaml` | `media` | Usenet download client - no VPN needed (provider-based, not peer-to-peer). See [Media stack](#media-stack). |
| `seerr` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/seerr-values.yaml` | `media` | User-facing request portal - approved requests get forwarded to Sonarr/Radarr. Replaces the former `jellyseerr` Application (seerr-team/seerr is the same project, renamed) - deployed as a fresh instance, not migrated. See [Media stack](#media-stack). |
| `seerr-request-router` | Raw manifests in `dev/manifests/seerr-request-router/` (a CronJob plus its script and rules) | `media` | Moves pending Seerr requests for anime to the anime Sonarr/Radarr, every 2 minutes. See [Media stack](#media-stack). |
| `helpdesk-directory-sync` | Raw manifests in `dev/manifests/helpdesk-directory-sync/` (a CronJob plus its script) | `helpdesk` | Copies authentik accounts and `Family - <name>` groups into Helpdesk's request-form pickers every 15 minutes, with the read-only `helpdesk-directory` token, and keeps Helpdesk's n8n API user and ticket webhooks in place. See [Help desk requests](../docs/operations/helpdesk-requests.md). |
| `n8n` | Raw manifests in `dev/manifests/n8n/` (Deployment, PVC, Service, Ingress, workflows built by `scripts/n8n/build_workflows.py`) | `n8n` | [n8n](https://n8n.io) self-service approvals: carries out approved Helpdesk requests (invite a user, family group change) in authentik. `n8n.lab.pcenicni.dev` behind forward-auth (Lab Admins). Approval requests go to ntfy `lab-approvals`. See [Help desk requests](../docs/operations/helpdesk-requests.md). |
| `ntfy-provisioner` | Raw manifests in `dev/manifests/ntfy-provisioner/` (Deployment, Service, Ingress, `provisioner.py`) | `ntfy` | ntfy has no OIDC: this creates an ntfy account for every active authentik account (read-only on its own `u-<username>` topic and `nikflix-announcements`), deletes it when the authentik account goes, and serves `https://notify.nikflix.ca`, where users sign in with authentik and set their ntfy password. See [Get notifications](../docs/tutorials/notifications.md). |
| `sla` | Helm chart `prometheus-blackbox-exporter` from the Prometheus Community chart repository (values in `dev/values/blackbox-exporter-values.yaml`) plus raw manifests in `dev/manifests/sla/` | `monitoring` | SLA tracking. The blackbox exporter probes every service once a minute (in-cluster health endpoint per app; Traefik ingress with TLS verified, the Kubernetes API, the Proxmox UIs and the NAS for the platform tier). A dedicated Prometheus (`Prometheus` resource `sla`, 400-day retention, ~0.6 GB/year) scrapes only those probes - the main Prometheus keeps 3 days and would need ~20 GB for 30. Grafana reads it through the `Prometheus (SLA)` datasource (uid `prometheus-sla`) for the **Uptime & SLA** dashboard (generated by `scripts/gen_sla_dashboard.py`): availability, SLA met/missed against a selectable target, error budget, total "everything up" time, per-service table, up/down timeline, probe latency, certificate expiry, node and Proxmox host uptime. Add a service by appending a target to the values file. |
| `sonarr` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/sonarr-values.yaml` | `media` | TV automation - tracks wanted episodes, searches indexers, sends grabs to a downloader, imports finished files. See [Media stack](#media-stack). |
| `sonarr-anime` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/sonarr-anime-values.yaml` | `media` | A second Sonarr, for anime series only (`sonarr-anime.lab.pcenicni.dev`). See [Media stack](#media-stack). |
| `sops-secrets-operator` | Helm chart `sops-secrets-operator` from the isindir chart repository, values in `dev/values/sops-secrets-operator-values.yaml` | `sops` | Watches `SopsSecret` custom resources cluster-wide and decrypts them into real Kubernetes Secrets - see [Secrets management](#secrets-management). |
| `traefik` | Helm chart `traefik` from the official traefik chart repository, values in `dev/values/traefik-values.yaml` | `traefik` | Ingress controller. Brought under GitOps at the chart version already running (`traefik-41.0.2`) - see [Applications brought under GitOps](#applications-brought-under-gitops). `ingress-apps` routes through this. Syncs with `ServerSideApply=true`. |
| `vikunja` | Helm chart `vikunja` from the OCI registry (`oci://ghcr.io/go-vikunja/helm-chart`, version `2.4.0`), values in `dev/values/vikunja-values.yaml` | `vikunja` | Self-hosted task manager ([vikunja.io](https://vikunja.io)) - todo lists and project boards. Single Go binary with embedded frontend, SQLite database on a `local-path` PVC. Serves `vikunja.lab.pcenicni.dev`. OIDC-wired against Authentik (provider slug `vikunja`, application slug `vikunja`) - see [SSO / authentik](#sso--authentik). Local (username/password) auth is disabled; OIDC is the only login path. OIDC client_id and client_secret come from `vikunja-oidc-secret` (decrypted from `dev/manifests/secrets/vikunja-oidc-secret.yaml`). NOT behind the shared `media-authentik-forward-auth` Middleware - Vikunja has its own OIDC login flow (same reasoning as `seerr`). Depends on `sops-secrets-operator` having synced first (for `vikunja-oidc-secret`) and on `authentik`'s blueprint having synced first (for the provider/application to exist). |
| `ntfy` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/ntfy-values.yaml` | `ntfy` | Push notifications ([ntfy.sh](https://ntfy.sh)) for Grafana alerts, ArgoCD, authentik, the media apps and Proxmox. Serves `ntfy.lab.pcenicni.dev` with ntfy's own login (not forward-auth). See [Notifications (ntfy)](#notifications-ntfy). |
| `argocd` | Raw manifests (vendored upstream install manifest) in `dev/manifests/argocd/` | `argocd` | The rest of ArgoCD's own install, beyond what `argocd-config` manages - CRDs, controllers, RBAC. ArgoCD managing itself - see [Applications brought under GitOps](#applications-brought-under-gitops). |
| `argocd-config` | Raw manifests in `dev/manifests/argocd-config/` | `argocd` | Patches the `argocd-cm`, `argocd-rbac-cm`, and `argocd-cmd-params-cm` ConfigMaps that ArgoCD's own install created. Wires up OIDC login against authentik, maps the `ArgoCD Admins`/`ArgoCD Viewers` authentik groups to ArgoCD's built-in `admin`/`readonly` roles, and keeps `argocd-server` running in `--insecure` mode since Traefik terminates TLS. Also owns three `ServiceMonitor` resources (`servicemonitors.yaml`) for ArgoCD's `argocd-metrics`, `argocd-server-metrics`, and `argocd-notifications-controller-metrics` Services - the vendored `argocd` install creates those Services but no ServiceMonitor, so kube-prometheus-stack's Prometheus never scraped `argocd_*` metrics without these, leaving the community "ArgoCD" Grafana dashboard (ID 14584) empty. |
| `authentik-outpost` | Raw manifests in `dev/manifests/authentik-outpost/` | `authentik` | Deployment/Service for the media stack's authentik proxy outpost - see [SSO: authentik forward-auth](#sso-authentik-forward-auth-domain-level). Not authentik-managed (no service-connection configured), so tracked like any other by-hand Deployment. Also carries its own ServiceMonitor for its `:9300` metrics port - most of the Grafana authentik dashboard's panels are `authentik_outpost_*` metrics that only this outpost exports, not the main server/worker (see `authentik`'s row above). Depends on the `authentik` Application's blueprint and the `authentik-outpost-media-token` SopsSecret. |
| `cluster-issuers` | Raw manifests in `dev/manifests/cluster-issuers/` | `cert-manager` | cert-manager `ClusterIssuer` resources. The manifests define a Let's Encrypt staging issuer and a Let's Encrypt production issuer, both through a Cloudflare DNS-01 challenge for the `pcenicni.dev` zone. |
| `coredns` | Raw manifests in `dev/manifests/coredns/` | `kube-system` | Patches the `coredns` ConfigMap Talos's own bootstrap installed, so pods resolve four `*.lab.pcenicni.dev` hostnames to Traefik's in-cluster IP directly instead of falling through to public DNS - see [SSO / authentik](#sso--authentik). |
| `ingress-apps` | Raw manifests in `dev/manifests/ingress-apps/` | `default` (each resource sets its own namespace) | `Ingress` resources for ArgoCD, Headlamp, Grafana, and authentik. Each resource routes traffic through Traefik and requests a certificate from the `letsencrypt-prod` cluster issuer. |
| `media-forward-auth` | Raw manifests in `dev/manifests/media-forward-auth/` | `media` | Traefik `Middleware` for the media stack's authentik SSO - see [SSO: authentik forward-auth](#sso-authentik-forward-auth-domain-level). Depends on `authentik-outpost` having synced first. |
| `metallb-pool` | Raw manifests in `dev/manifests/metallb-pool/` | `metallb-system` | MetalLB `IPAddressPool` and `L2Advertisement` resources. These resources give MetalLB the address range `192.168.10.240`–`192.168.10.245` to assign to `LoadBalancer` services. |
| `oidc-rbac` | Raw manifests in `dev/manifests/oidc-rbac/` | `default` (all resources are cluster-scoped) | `ClusterRoleBinding` resources granting Kubernetes RBAC to the cluster-wide `k8s-human-access` and `headlamp` OIDC identity spaces from the Talos `AuthenticationConfiguration` (live on all three control-plane nodes) - see [Cluster-wide OIDC / RBAC](#cluster-wide-oidc--rbac). |
| `secrets` | Raw manifests (SOPS-encrypted) in `dev/manifests/secrets/` | `authentik` (each resource sets its own namespace) | `SopsSecret` resources for authentik, Grafana, ArgoCD, and Headlamp's OIDC credentials, ArgoCD's database credentials - see [Secrets management](#secrets-management). Depends on `sops-secrets-operator` having synced first. |

Every Application above uses automated sync with `prune: true` and
`selfHeal: true`. This setting means ArgoCD applies matching changes
from git automatically, removes resources that git no longer defines,
and reverts manual changes made directly in the cluster.

## SSO / authentik

`authentik-blueprints` (in `dev/values/authentik-values.yaml`) declaratively
creates, for each of Grafana, ArgoCD, and Headlamp: an OAuth2/OIDC provider
and application in authentik, plus one or more RBAC groups. Group
*membership* is not managed by GitOps - after authentik first syncs, assign
real users to the `Grafana Admins`/`Editors`/`Viewers`, `ArgoCD
Admins`/`Viewers`, and `Headlamp Admins` groups by hand in the authentik UI.
The bootstrap `akadmin` superuser is seeded into each app's admin group
automatically, so it has working admin access to every app from the start.

### Login page

The default brand uses `nikflix-authentication-flow` (blueprint
`login-flow.yaml` in `dev/values/authentik-values.yaml`): username (or
email) and password on **one page**, so password managers fill both at
once. Then the usual MFA check (if the user has a device) and login. It
reuses authentik's default password, MFA and login stages. authentik's
own two-page `default-authentication-flow` is left untouched as a
fallback: `https://auth.lab.pcenicni.dev/if/flow/default-authentication-flow/`.
To go back, set the brand's authentication flow to it (*System → Brands*)
and remove the brand entry from `login-flow.yaml`.

**Branding**, themed after `https://pcenicni.dev`: the brand entry in
`login-flow.yaml` sets the title `pcenicni.dev`, the logo (the site's
"p." mark plus the domain), the favicon, the login background and the
custom CSS (the site's GitHub-dark palette, `#36bcf7` accent, Inter and
Fira Code, terminal-style `$` heading, bordered card). It follows the
viewer's light/dark preference, like the site. The files are in the
`authentik-branding` ConfigMap (`dev/manifests/authentik-branding/`,
Application `authentik-branding`), mounted into the authentik server at
`/web/dist/assets/pcenicni` and served as
`/static/dist/assets/pcenicni/<file>`. The fonts are self-hosted (SIL
Open Font License), so the login page loads nothing from third parties.
authentik applies the custom CSS inside each component's shadow DOM,
where some browsers (Chrome) ignore `@font-face`; they then fall back to
the system font. The footer link to `pcenicni.dev` is a system setting
(*System → Settings → Footer links*), not in a blueprint.

### Who may sign in to what (application access)

Every application except Helpdesk is bound to **one** expression policy
in the blueprint (`nikflix-access-*`, at the end of `system-apps.yaml`).
The app is open only if the user is in one of the policy's groups **and**
the request is not on a `nikflix.ca` host. So the lab apps show on
`auth.lab.pcenicni.dev` and are hidden on the public `auth.nikflix.ca`
login, where only Helpdesk and Requests show. Forward-auth and OIDC sign-ins for the
lab apps run on `auth.lab.pcenicni.dev`, so they still work. (One policy
per app instead of a binding per group: in "any" mode several bindings
can only be OR-ed, not combined with the host check. The per-group
bindings were deleted on 2026-12-05.)

`AUTHENTIK_CACHE__TIMEOUT_APPLICATION_POLICIES` is `0`: authentik
otherwise caches each user's app list per user and client IP for 24
hours, regardless of host, so one login would decide the tiles on the
other.

App list groups: **Media** (arr apps, download clients, Profilarr,
Maintainerr, Seerr's proxy app, `media-stack`), **Admin** (ArgoCD,
Grafana, Harbor, Headlamp, `k8s-human-access`, WireGuard), **Apps**
(Homepage, Vikunja, Helpdesk, Requests). Set in the blueprint
(application `group`). *Requests* is a link-only tile (no provider, no
binding) to the public Seerr at `https://request.nikflix.ca`, so every
user sees it, on both logins. *Media stack* and *Kubernetes Human Access*
are hidden from the list (`meta_hide`); they still work.

Who may sign in (on `auth.lab.pcenicni.dev`):

| Applications | Groups that may sign in | Role inside the app comes from |
|---|---|---|
| Sonarr, Radarr (and anime), Prowlarr, Bazarr (and anime), qBittorrent, SABnzbd, Profilarr, Maintainerr, Seerr's proxy app, `media-stack`, Homepage, WireGuard UI, Vikunja | `authentik Admins`, `Lab Admins` | The app itself (forward-auth apps have no roles) |
| ArgoCD | the above, plus `ArgoCD Admins`, `ArgoCD Viewers` | `argocd-rbac-cm` `policy.csv` (no default role) |
| Grafana | the above, plus `Grafana Admins`, `Grafana Editors`, `Grafana Viewers` | `role_attribute_path` (Viewer if none matches) |
| Harbor | the above, plus `Harbor Admins`, `Harbor Developers` | `Harbor Admins` is Harbor's admin group |
| Headlamp, `k8s-human-access` | the above, plus `Headlamp Admins`, `Kubernetes Admins` | Kubernetes RBAC (`dev/manifests/oidc-rbac/`) |
| Helpdesk | everyone (no binding, on purpose) | Helpdesk: new users are customers |

- **`Lab Admins`** is the access group for the admin apps. Its members
  are managed by hand (UI), not in the blueprint: a blueprint sets a
  group's member list exactly on every apply (about hourly), which would
  remove hand-added members. Being in `Lab Admins` lets you sign in; it
  does not make you an admin inside ArgoCD, Grafana, Harbor or
  Kubernetes. For that, add the user to the app's role group too.
- **`authentik Admins`** (superuser) has only `akadmin`. It is on every
  binding, so `akadmin` can never be locked out.
- **`Legacy`** holds the groups copied from the legacy authentik (see
  [authentik user migration](../docs/operations/authentik-user-migration.md)).
  They grant nothing here. On 2026-12-05 the empty, duplicate and typo
  groups were deleted (including `arrs`, which stored an arr password in
  its attributes) and `ldapservice` was removed from `authentik Admins`.
- To give someone access to an app: add them to `Lab Admins` (admin
  apps) and, where it applies, to the app's role group. To add a new app:
  bind it to the matching `nikflix-access-*` policy in the blueprint, and
  give it a `group`. An app that should also show on `auth.nikflix.ca`
  needs a policy without the host check (or no binding, like Helpdesk).

Grafana and ArgoCD are fully wired: both read the `groups` claim authentik's
default `profile` scope mapping returns, from their own app-level OIDC
config (`grafana.ini`'s `auth.generic_oauth` and `argocd-cm`'s
`oidc.config`/`argocd-rbac-cm`'s `policy.csv` respectively) - no cluster-level
changes needed beyond `coredns` (below).

Both the OAuth2 authorization code exchange (Grafana → authentik) and the
OIDC callback validation (ArgoCD → authentik) happen server-to-server,
*from inside the cluster*, not from the user's browser. Pods therefore need
`auth.lab.pcenicni.dev` (and the other three `*.lab.pcenicni.dev` hosts) to
resolve to Traefik's in-cluster LoadBalancer IP the same way a LAN client's
browser does via split-horizon DNS on the LAN's own resolver - the `coredns`
Application (see the table above) makes the cluster self-sufficient for this
instead of depending on whatever DNS server the Talos node itself happens to
use. Without it, these hostnames fall through to public DNS from inside the
cluster and pods land on an unrelated host, which surfaces as a confusing
TLS certificate mismatch (Grafana) or a token/callback failure (ArgoCD), not
an obvious DNS error.

Headlamp is now fully wired too, the same way `k8s-human-access` is (see
[Cluster-wide OIDC / RBAC](#cluster-wide-oidc--rbac) below): its own OIDC
client config lives in `dev/values/headlamp-values.yaml`, pointed at the
`headlamp-oidc-secret` Secret that `dev/manifests/secrets/headlamp-oidc.yaml`
decrypts, and the Kubernetes API server trusts its issuer via the
`headlamp` `jwt[]` entry in `development/talos/patches/cp-*.yaml` (a Talos
machine config change, applied by hand per `development/talos/README.md` -
out of scope for this GitOps tree, but done). Headlamp forwards its OIDC
`id_token` straight to the Kubernetes API server as a Bearer token on every
request - confirmed against Headlamp's own docs before wiring any of this.

## Cluster-wide OIDC / RBAC

`development/talos/patches/cp-{helium,argon,neon}.yaml` defines a Talos
`AuthenticationConfiguration` for this cluster - live on all three
control-plane nodes (applied by hand, one node at a time, each with the
reboot Talos required for the change; confirmed directly via `talosctl
read /var/lib/kube-apiserver/authentication-config.yaml` on all three
afterward). It has two JSON Web Token (JWT) authenticator entries that
trust this cluster's own authentik as the issuer - see the
comments in those patch files, and the "Kubernetes human access" blueprint
entry in `dev/values/authentik-values.yaml`, for the authentik-side
OAuth2Provider/Application config. `oidc-rbac` (raw manifests in
`dev/manifests/oidc-rbac/`) is the RBAC half. Without `oidc-rbac`, a valid
token from that issuer authenticates but grants zero permissions.

- **`k8s-human-access`** - direct human and CLI `kubectl` access (public
  client with Proof Key for Code Exchange (PKCE), kubelogin-style). The
  `sub`/`groups` claims carry no prefix, so the authentik group
  `Kubernetes Admins` becomes the literal Kubernetes group
  `Kubernetes Admins`. This entry binds to `cluster-admin`. This binding
  gives the repo owner no new access. The repo owner already has
  `cluster-admin`-equivalent access today, through the X.509 admin
  kubeconfig (`development/talos/kubeconfig`). This binding is only a
  second front door onto that same access level. Revisit this binding if
  `Kubernetes Admins` ever gains a member who is not the repo owner.

- **`headlamp`** - the Headlamp web dashboard's own OIDC login (see [SSO /
  authentik](#sso--authentik) above). Same `claimMappings` shape as
  `k8s-human-access` (`sub`/`groups`, no prefix). This identity space
  needs a real, generic `oidc-rbac` binding - `headlamp-oidc-cluster-admin`, bound to
  `cluster-admin` for the same reason `k8s-human-access` is (the repo
  owner already has that access today through the X.509 admin
  kubeconfig; this is a second front door onto the same level, not an
  expansion of it). Verified before this entry was added: Headlamp's
  own docs confirm it forwards its OIDC `id_token` straight to the
  Kubernetes API server as a Bearer token on every request, before this
  entry was added, not after a live failure.

Both `jwt[]` entries' OIDC discovery depends on `kube-apiserver` being
able to reach `auth.lab.pcenicni.dev` with a certificate it actually
trusts - not automatic on this cluster, and worth understanding since it
failed live twice for two different reasons before working:

- `kube-apiserver`'s static pod runs `hostNetwork: true`, so it uses this
  Talos node's own DNS resolver, not the cluster's pi-hole split-horizon
  DNS that pod-network components get through the `coredns` Application.
  That resolver answers `auth.lab.pcenicni.dev` with a public IP, not
  Traefik's in-cluster LoadBalancer IP (`192.168.10.240`). Each
  control-plane patch carries a `StaticHostConfig` document mapping that
  hostname straight to the LoadBalancer IP, bypassing the resolver
  entirely for just this one name.
- That alone was not enough: `StaticHostConfig` only edits the Talos
  **host's** own `/etc/hosts`, and `hostNetwork: true` only shares the
  network namespace, not the filesystem - `kube-apiserver`'s own
  container still has its own separate, kubelet/containerd-generated
  `/etc/hosts` that never inherits the host's. Each patch also bind-mounts
  the host's real `/etc/hosts` straight over the container's own, through
  `cluster.apiServer.extraVolumes` (the same mechanism the
  `AuthenticationConfiguration` file itself uses) - confirmed there is no
  `hostAliases` field or equivalent in Talos's own generated static pod
  manifest to hook into instead.

Group *membership* for `Kubernetes Admins` works the same way as every
other authentik group in this document - see [Granting app access to
other users](#granting-app-access-to-other-users).

## DNS / external-dns

`coredns` (above) makes hostnames resolve correctly *from inside* the
cluster. LAN clients (a browser, `curl`, another machine) get the other
direction - a working record for `*.lab.pcenicni.dev` - from a wildcard
DNS entry on pi-hole (`192.168.1.127`), not from this repo:
`misc.dnsmasq_lines` on that pi-hole carries
`address=/.lab.pcenicni.dev/192.168.10.240` (Traefik's in-cluster
LoadBalancer IP), added directly through pi-hole's own v6 REST API. This
matches at any subdomain depth (dnsmasq's `address=/domain/ip` is a
suffix match, not the single-label match a standard DNS `*.domain`
wildcard would give), so hostnames at any depth under
`lab.pcenicni.dev` resolve with no extra automation.

Every other `lab.pcenicni.dev` name already in pi-hole's plain "Local DNS
Records" list (the rest of the home lab - NAS, other VMs, the separate
`noble` cluster, non-Kubernetes services) still resolves to its own
explicit IP, unaffected: dnsmasq always prefers an exact record over a
wildcard match, confirmed live before relying on it. The real tradeoff,
accepted deliberately: a typo'd or not-yet-registered
`*.lab.pcenicni.dev` host now silently resolves to this dev cluster's
Traefik instead of failing with a clean NXDOMAIN.

**`external-dns` (the Helm-chart Application that used to automate the
per-Ingress-host side of this) has been removed, temporarily.** It
watched every Ingress cluster-wide and wrote a matching individual
record to pi-hole's `hosts` list for each one - fully superseded now by
the wildcard above for anything reachable only on the LAN. The plan
going forward is a split between internal-only apps (covered by the
wildcard, same as today) and a small set of externally-exposed apps
(starting with authentik, meant to be reachable from outside the LAN
under `auth.pcenicni.dev` and, with dual tenancy, `auth.nikflix.ca`) -
`external-dns` (or an equivalent) is expected to come back scoped to
just that second, smaller set once that work is actually planned out.
Until then, nothing in this repo manages individual pi-hole records -
the wildcard is the whole story. The removed Application's old
`policy: upsert-only`/`registry: noop` reasoning (this pi-hole has many
hand-managed entries with no per-record ownership tracking to safely
diff against) still applies whenever it comes back.

Its pi-hole API credentials (`dev/manifests/secrets/pihole.yaml`, a
SopsSecret for the `external-dns` namespace) were removed too: with no
`external-dns` namespace, that SopsSecret failed every `secrets` sync.
Restore it from git history (commit `4a10390`) when external-dns
comes back.

## Notifications (ntfy)

`ntfy` (namespace `ntfy`, `https://ntfy.nikflix.ca` from anywhere, and
`https://ntfy.lab.pcenicni.dev` on the LAN) is the one
place every app sends notifications to. Subscribe with the ntfy phone app
or the web app, as user `nik` (password in `~/.config/ntfy/credentials`
on the admin Mac). Step-by-step guide for users and admins, including how
to give someone a read-only account:
[Get notifications (ntfy)](../docs/tutorials/notifications.md).
Every active authentik account also gets an ntfy account automatically,
from `ntfy-provisioner` (`dev/manifests/ntfy-provisioner/`), with read
access to its own `u-<username>` topic and `nikflix-announcements`; users
set their password at `https://notify.nikflix.ca` (authentik sign-in).

- **Access:** anonymous access is denied. Users, the ACL and tokens are
  provisioned from the `ntfy-auth` SopsSecret
  (`dev/manifests/secrets/ntfy.yaml`): `nik` is admin; `gsdavidp` may
  only *read* `lab-*` (and announcements, `u-gsdavidp`); `publisher` may
  only *write* to `lab-*` topics, with one token per sender (`grafana`,
  `argocd`, `authentik`, `media`, `proxmox`, `n8n`) so one can be revoked alone.
- **Topics:**

  | Topic | From |
  |---|---|
  | `lab-alerts` | Grafana alerting |
  | `lab-argocd` | ArgoCD (sync failed, app degraded) |
  | `lab-auth` | authentik (configuration errors, failed logins) |
  | `lab-media` | Sonarr, Radarr (and anime), Prowlarr, SABnzbd, Maintainerr, Profilarr |
  | `lab-subtitles` | Bazarr (and anime): every downloaded subtitle. Its own topic so it can be muted |
  | `lab-requests` | Seerr |
  | `lab-proxmox` | Proxmox VE (backups, replication, updates, fencing) |
  | `lab-approvals` | n8n: Helpdesk requests waiting for approval, their results, failed workflows |
  | `nikflix-announcements` | Admins (server news, maintenance windows). Every user reads it |
  | `u-<username>` | n8n: each user's own Help Desk ticket replies and status, and Seerr request and issue updates. Only that user (and admins) can read it |

- **Grafana alerting** is provisioned in
  `dev/values/kube-prometheus-stack-values.yaml` (`grafana.alerting`):
  contact point `ntfy` (webhook to `lab-alerts?template=grafana`, token
  from the `grafana-ntfy` SopsSecret), the default policy (group by folder
  and alert name, repeat every 4 hours), and the *Lab alerts* rules:

  | Rule | Fires when |
  |---|---|
  | Service down | An SLA uptime probe (`probe_success`, SLA Prometheus) fails for 5 minutes |
  | Kubernetes node not ready | A node is not Ready for 5 minutes |
  | Pod restarting repeatedly | A pod restarts more than 3 times in 15 minutes |
  | Disk almost full | A node filesystem has less than 10% free for 15 minutes |
  | Proxmox node down | `pve_up` for a Proxmox node is 0 for 5 minutes |

  Provisioned alerting is read-only in the Grafana UI: change it in git.
- **ArgoCD** (`dev/manifests/argocd-config/argocd-config.yaml`,
  `argocd-notifications-cm`): an ntfy webhook, and a global subscription
  that sends every Application's sync failures (`on-sync-failed`) and
  Degraded health (`on-health-degraded`) to `lab-argocd`. The token is in
  `argocd-notifications-secret` (SopsSecret). Both objects are excluded
  from the vendored `install.yaml`.
- **authentik** (blueprint `notifications.yaml` in
  `dev/values/authentik-values.yaml`): a webhook transport `ntfy` (JSON
  body mapping for ntfy, Bearer token from the `authentik-ntfy`
  SopsSecret via `NTFY_AUTHENTIK_TOKEN`) and the rule `nikflix-notify-ntfy`
  for the `authentik Admins` group: configuration errors, policy and
  property-mapping exceptions, system exceptions and update notices go to
  `lab-auth`.
- **Media apps** (set in each app's own database through its API on
  2026-12-05, all with the `media` token, server
  `http://ntfy.ntfy.svc.cluster.local`):

  | App | How | Events |
  |---|---|---|
  | Sonarr, Radarr (and anime) | *Settings → Connect → ntfy* | Import, upgrade, health error (not warnings), health restored, manual interaction, app update. Not grabs |
  | Prowlarr | *Settings → Notifications → ntfy* | Health error, health restored, app update |
  | SABnzbd | *Config → Notifications → Apprise*, `ntfy://…/lab-media?token=…` | Failed, disk full, quota, error, new login, other. Not "complete" (the arr apps report imports) |
  | Bazarr (and anime) | *Settings → Notifications*, Apprise provider `ntfy` | Subtitle downloaded (topic `lab-subtitles`) |
  | Seerr | *Settings → Notifications → Ntfy*, token auth | Pending approval, auto-approved, available, failed, issue created (topic `lab-requests`) |
  | Seerr (personal) | *Settings → Notifications → Webhook* to `http://n8n.n8n.svc.cluster.local:5678/webhook/seerr-request-update`, header `X-Nikflix-Secret` (the n8n Secret's `SEERR_WEBHOOK_SECRET`) | Request received, approved, auto-approved, declined, available, failed; issue comment, resolved, reopened. n8n sends each to the requester's `u-<username>` topic |
  | Maintainerr | *Settings → Notifications*, agent ntfy, linked to the three rules | About to be handled, handled, rule or collection failed, update available |
  | Profilarr | *Settings → Notifications*, service ntfy | Sync failed or partial, drift detected, backup / database / upgrade / rename / cleanup failed |

- **Proxmox VE** (`ansible/playbooks/notifications.yml`): a webhook target
  `ntfy` and the matcher `ntfy-all` (every notification), cluster-wide.
  The token is not in git:
  `NTFY_PROXMOX_TOKEN=tk_... ansible-playbook playbooks/notifications.yml`.
- **Not connected:** qBittorrent (no notification support beyond running
  a program; SABnzbd and the arr apps already cover downloads), Harbor and
  Vikunja (per-project webhooks only), Helpdesk, Homepage.
- **In cluster**, apps publish to `http://ntfy.ntfy.svc.cluster.local`;
  the `allow-ntfy-egress` NetworkPolicies let `argocd`, `authentik` and
  `media` reach it (`monitoring` allows all egress).
- **Reachability:** LAN and WireGuard only. `upstream-base-url` is
  `https://ntfy.sh`, so the iOS app gets instant pushes: ntfy.sh only
  receives a poll request with a message ID, never the message.

## Media stack

`seerr`, `sonarr`, `radarr`, `sonarr-anime`, `radarr-anime`, `prowlarr`,
`qbittorrent`, `sabnzbd`, `bazarr`, `bazarr-anime`, and `profilarr` (all in the `media` namespace) are the Talos-side
half of [docs/architecture/media-stack.md](../docs/architecture/media-stack.md).
Jellyfin itself runs on a Mac Mini outside the cluster and outside this
GitOps tree entirely - see that doc for why. All eleven Applications use the
generic [bjw-s/app-template](https://github.com/bjw-s-labs/helm-charts)
chart, since none of these images ship an official Helm chart.

### Storage: NAS-backed, not Longhorn

Each app's own config (SQLite databases, settings) uses a small `local-path`
PVC, the same stand-in every other dev-cluster app uses - see
[Applications brought under GitOps](#applications-brought-under-gitops).
Longhorn is deliberately not part of this: see
[talos.md's storage section](../docs/architecture/talos.md#storage-longhorn-on-dedicated-per-node-ssds)
and its Open Questions for why Longhorn stays deferred until real per-node
SSDs are working.

The shared library and download-staging areas are NFS mounts straight to
the NAS - `sonarr-values.yaml`, `radarr-values.yaml`, `bazarr-values.yaml`,
`qbittorrent-values.yaml`, and `sabnzbd-values.yaml` each declare these as
`persistence.<name>.type: nfs` entries (chart-native, no PVC/StorageClass
involved). The NFS server is `192.168.50.105` - an old NAS on VLAN 50
(OpenMediaVault), standing in until the target-state NAS (the MS-03 on VLAN 10, per
[media-stack.md](../docs/reference/architecture/media-stack.md#storage-shared-nas-library))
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
[media-stack.md's storage section](../docs/architecture/media-stack.md#storage-shared-nas-library)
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
[Media stack settings: NAS user and group](../docs/operations/media-stack.md#nas-user-and-group).

### Sharing the NAS with another media stack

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
| Anime roots | Sonarr `/data/media/anime`. Radarr `/data/media/movies-anime` is **not added yet**: the NAS folder is `root:root 755`. Fixed by the [NAS user and group](../docs/operations/media-stack.md#nas-user-and-group) steps; then add the root folder |

qBittorrent skips its WebUI login for the pod network
(`[WebUI] AuthSubnetWhitelist=10.244.0.0/16` in `qBittorrent.conf`), so
Sonarr, Radarr and Prowlarr connect without a password - the same
"authentik is the gate" model as Profilarr. Who can reach port 8080 at
all is limited by the `media` namespace NetworkPolicies.

### qBittorrent's VPN sidecar

`qbittorrent-values.yaml` runs two containers in one pod: `gluetun` (brings
up a PIA VPN tunnel) and `qbittorrent`. Containers in the same Kubernetes
pod already share a network namespace, so qBittorrent's traffic rides
through gluetun's tunnel automatically - no special sidecar wiring needed
beyond that. `gluetun` needs the `qbittorrent-vpn-credentials` SopsSecret
(`dev/manifests/secrets/qbittorrent-vpn.yaml`), which holds PIA account
credentials. Edit it with:

```sh
sops argocd/dev/manifests/secrets/qbittorrent-vpn.yaml
```

Sonarr, Radarr, and Bazarr don't need a VPN - only qBittorrent's torrent
swarm traffic exposes an IP address to peers; SABnzbd's Usenet traffic
doesn't. See
[media-stack.md's Components table](../docs/architecture/media-stack.md#components).

### First-time setup: all manual, through each app's web UI

None of these apps have a declarative bootstrap mechanism the way
authentik's blueprint ConfigMap does (see [SSO /
authentik](#sso--authentik)). This repository once shipped a
`media-bootstrap` Job that wired the apps together through their own REST
APIs. That Job did not work well, so this repository removed it.
Configure each app by hand, once, through its own web UI, after the
app's Application is healthy:

Status on 2026-12-04: everything below is done except indexers (add them
in Prowlarr - they sync to Sonarr and Radarr) and a usenet provider in
SABnzbd (Config > Servers).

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
    `dev/manifests/seerr-request-router/rules.json` to that rule's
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
    - In Profilarr (main Sonarr/Radarr): the two formats, the regexes
      *Dubbed* and *French Release Tags*, and their scores in every
      profile are local changes on the Dictionarry database (Profilarr's
      `pcd_ops` table, origin `user`), so a Profilarr sync keeps them.
      There, *No English Audio* uses the database's own *Dual Audio*
      regex, which does not count MULTi as dual audio. Edit them in
      Profilarr, not in Sonarr/Radarr. Radarr syncs nightly; Sonarr's
      sync is manual.
    - The anime instances are not in Profilarr; their copies of the two
      formats were set by hand through each app's API.
  - Subtitles, in both Bazarr instances: language profile *English +
    French*, the default for new series and movies and set on every
    existing one.
- **Tracearr** - moved from the legacy stack (Komodo on the `monitor` VM,
  `192.168.50.110`) on 2026-12-05. See
  [Media stack settings: Tracearr](../docs/operations/media-stack.md#tracearr).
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
  [Media stack settings: Rewindarr](../docs/operations/media-stack.md#rewindarr).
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
forward-auth](#sso-authentik-forward-auth-domain-level)). Each app's own
General settings page has an Authentication Required option. Disable it,
or leave the default value. This choice is optional and manual.
authentik's forward-auth still gates access at the Ingress level either
way.

### SSO: authentik forward-auth (domain level)

`sonarr`, `radarr`, `sonarr-anime`, `radarr-anime`, `prowlarr`, `bazarr`,
`bazarr-anime`, `qbittorrent`, `sabnzbd`, and `profilarr` sit behind authentik SSO - `seerr` deliberately doesn't, since it's the
app household members use directly. None of these apps support OIDC/SAML
natively, so this uses authentik's **forward-auth (domain level)** proxy
mode instead of the OAuth2 pattern [SSO / authentik](#sso--authentik)
describes for Grafana/ArgoCD/Headlamp: one login, via cookie_domain
`lab.pcenicni.dev`, covers every protected host - no separate login per
app.

The pieces, across three Applications:

- **`authentik`** (the blueprint) creates one `ProxyProvider` (mode
  `forward_domain`), one `Application`, and one `Outpost` DB object -
  see the "Media stack forward auth" entries in `dev/values/authentik-values.yaml`.
- **`authentik-outpost`** deploys the actual outpost pod (raw manifests in
  `dev/manifests/authentik-outpost/`) - `ghcr.io/goauthentik/proxy`,
  version-pinned to match the authentik server/worker exactly. This isn't
  authentik-managed (no Docker/Kubernetes service-connection configured),
  so it's a plain Deployment/Service tracked like any other app here.
- **`media-forward-auth`** is a Traefik `Middleware` CRD
  (`dev/manifests/media-forward-auth/`) pointing at the outpost's
  `/outpost.goauthentik.io/auth/traefik` endpoint. Each protected app's
  Ingress references it via the
  `traefik.ingress.kubernetes.io/router.middlewares: media-authentik-forward-auth@kubernetescrd`
  annotation in its own values file.

**Bootstrapping the outpost token**: authentik auto-creates a service
account and API token for every Outpost, but that token can't be set
declaratively via blueprint - it's generated after the Outpost object
first exists. `dev/manifests/secrets/authentik-outpost-media-token.yaml`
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
`dev/values/authentik-values.yaml`. The Outpost serializer also requires
an explicit `config.authentik_host` despite the model having a default -
omitting it fails with a plain "This field is required."

## Homepage

`homepage` deploys [gethomepage/homepage](https://gethomepage.dev), an
admin overview dashboard for this cluster - `dash.lab.pcenicni.dev` (not
the bare `lab.pcenicni.dev` apex - see the Applications table entry above
for why: it collided with the Pangolin `*.pcenicni.dev` wildcard in the
public Cloudflare zone. Pangolin is now removed). Same
two-source `bjw-s/app-template` shape as the media stack (Homepage has no
Helm chart of its own), values in `dev/values/homepage-values.yaml`. Sits
behind `media-authentik-forward-auth` - the same domain-level SSO
Middleware the media stack uses (see [SSO: authentik forward-auth (domain
level)](#sso-authentik-forward-auth-domain-level) above), referenced
cross-namespace from the `homepage` namespace. Unlike `seerr`, this
dashboard is deliberately gated: it surfaces status and, for some tiles,
live counts/metadata for every other admin tool in the cluster. Depends on
`authentik-outpost` having synced first, for that Middleware's outpost
endpoint to exist.

### Config files

Homepage has no database - its entire configuration is four YAML files
plus `custom.css`, read from `/app/config/`. `dev/values/homepage-values.yaml` defines all
of them inline, under `configMaps.homepage-config.data`, and mounts each one
individually via a `subPath` volumeMount instead of mounting the whole
ConfigMap over `/app/config` - this keeps the rest of that directory part
of the container's own writable filesystem layer, matching how Homepage
expects to run:

- **`settings.yaml`** - title, card/block styles, and the `layout` block
  that defines each section (group) shown on the dashboard and its column
  count. No fixed `theme`: it follows the viewer's light/dark preference.
- **`services.yaml`** - one entry per section: Media Requests, Arr Stack,
  Downloads, Apps, Monitoring, Platform. Every tile's `href` is the app's public
  `*.lab.pcenicni.dev` hostname (what a human clicks), but every tile's
  `widget`/`siteMonitor` check target is the app's **in-cluster Service
  address** instead (what the Homepage pod itself queries) - the
  `coredns` Application (see [SSO / authentik](#sso--authentik) above)
  only patches in-cluster resolution for `auth`/`argocd`/`grafana`/
  `headlamp`, so every other `*.lab.pcenicni.dev` host doesn't
  resolve from inside the cluster at all, only from the pi-hole wildcard
  on the LAN.
- **`widgets.yaml`** - the header: a `~/nikflix` greeting styled as a
  terminal prompt, date/time, and search - no credentials.
- **`bookmarks.yaml`** - static links that aren't cluster Applications:
  this repository, the docs site, the three Proxmox web UIs, and
  pcenicni.dev.
- **`custom.css`** - the theme (see below). The favicon
  (`/images/favicon.svg`) is the same mark as pcenicni.dev, mounted from
  the same ConfigMap.

### Theme

Styled after [pcenicni.dev](https://pcenicni.dev): the same CSS tokens as
its `style.css` (GitHub-dark `#0d1117`/`#161b22`/`#30363d`, accent
`#36bcf7`, and its light palette), Fira Code for names and headings, Inter
for body text, `# group` headings with the hash in the accent colour, and
cards whose border turns accent and lift 2px on hover. `custom.css` keys
both palettes on the `html.dark`/`html.light` class Homepage sets. It
targets Homepage's semantic classes (`service-name`, `service-group-name`,
`service-block`, `bookmark-icon`, ...), so check them after a Homepage
major upgrade.

### Live status widgets and their credentials

`homepage-widget-tokens` (`dev/manifests/secrets/homepage-widget-tokens.yaml`,
SOPS-encrypted - see [Secrets management](#secrets-management)) holds one
`HOMEPAGE_VAR_*` key per app with a real, working Homepage widget type,
loaded into the pod's environment via `envFrom` and referenced from
`services.yaml` through Homepage's own `{{HOMEPAGE_VAR_*}}` templated-variable
substitution (https://gethomepage.dev/configs/service-widgets/) - never a
literal key in the ConfigMap. Values.yaml has to double-escape these as
`{{ "{{HOMEPAGE_VAR_X}}" }}` in the source, since the surrounding
`configMaps.*.data` content is itself passed through Helm's own `tpl`
function first - without the escape, Helm tries to evaluate
`{{HOMEPAGE_VAR_X}}` as a template function call and fails the render.

Sonarr, Radarr, Prowlarr, Bazarr, SABnzbd, and Seerr (via Homepage's
`overseerr` widget type - Seerr is a rename of the Overseerr-API-compatible
jellyseerr project, see the `seerr` row above) use each app's own API key,
read directly out of its running config (`config.xml`'s `<ApiKey>`,
`sabnzbd.ini`'s `api_key`, `settings.json`'s `main.apiKey`). Grafana and
authentik use a token minted specifically for this dashboard instead of an
existing credential:

- **Grafana** - a new Grafana service account (`homepage`, Viewer role)
  and token, created through Grafana's own HTTP API using the existing
  `grafana-admin-credentials` Secret (`kube-prometheus-stack`'s
  `admin.existingSecret`). The tile no longer uses it: the grafana
  widget's stats call (`/api/admin/stats`) needs Grafana *server* admin,
  which no service account can hold, so it always returned 401/403. The
  Grafana tile is now a `siteMonitor`, and the **Cluster** tile shows
  nodes ready, CPU, memory and firing alerts straight from Prometheus
  (`prometheusmetric` widget, no credential).
- **authentik** - a new internal service-account user (`homepage`, no
  staff/superuser access) and API token, created through `ak shell` the
  same way [SSO: authentik forward-auth (domain
  level)](#sso-authentik-forward-auth-domain-level)'s "Bootstrapping the
  outpost token" creates the media outpost's token. If the authentik
  tile's data looks limited because of this account's permission level,
  grant it more access by hand in the authentik UI (Directory -> Users ->
  `homepage`) instead of re-running this step.
- **Prometheus** - no credential at all; `kube-prometheus-stack`'s
  Prometheus has no auth in front of its in-cluster Service.

Two tiles have no real widget, and fall back to Homepage's `siteMonitor`
field (a generic reachability check, so the tile still shows a live
online/offline indicator) - see `homepage-values.yaml`'s comments on each
for the exact steps to upgrade them once a human supplies the missing
credential:

- **ArgoCD** - no known password for the local `admin` account (login here
  is OIDC-only via authentik, see [SSO / authentik](#sso--authentik)).
  Generate a token by hand with `argocd account generate-token` from an
  authenticated `argocd` CLI session, then add it as
  `HOMEPAGE_VAR_ARGOCD_API_KEY`.
- **qBittorrent** - its widget needs the WebUI username/password (not an
  API key), and its WebUI password was already changed from the chart
  default at some point - not recoverable from the PBKDF2 hash stored in
  its config. Set a known password by hand through qBittorrent's WebUI,
  then add `HOMEPAGE_VAR_QBITTORRENT_USERNAME`/
  `HOMEPAGE_VAR_QBITTORRENT_PASSWORD`.

Profilarr, Headlamp, Vikunja, openGym, Harbor and the WireGuard UI also use the `siteMonitor` fallback,
for a different reason: none of them have a Homepage widget type at all
(https://gethomepage.dev/widgets/) rather than a missing credential.

### Users migrated from the legacy authentik

On 2026-12-05 the users and groups of the legacy authentik
(`auth.pcenicni.ca`, authentik 2026.8 in Docker on `auth1`,
`192.168.50.190`) were copied into this one. They are data in authentik's
database, not in git.

- **51 users**, each with their existing password hash, so they sign in
  with the same password. Nobody had TOTP. Passkeys (WebAuthn) cannot
  move, because they are tied to the old domain: users register them
  again here.
- **Not copied:** `akadmin` (this authentik has its own), a test
  account, and one disabled account. Where several accounts shared one email, only the
  account with the most recent login was copied (five accounts were left
  out).
- **Groups:** 23 new groups with their parents. Members of the legacy
  `authentik Admins` and `Grafana Admins` groups were added to the
  existing groups of the same name. `ldapservice` (the legacy LDAP bind
  account) came in through `authentik Admins`; it was removed from that
  group the same day, so it is not a superuser.
- In authentik 2026.11 a password is a `PasswordDevice`
  (`authentik.stages.password.models`), not a field on the user. To copy
  a hash, use `PasswordDevice._store(user, hash)`.
- Since 2026-12-05 Jellyfin signs in through the
  [Jellyfin LDAP outpost](#jellyfin-ldap-outpost-for-jellyfins-ldap-plugin)
  here. The legacy authentik still runs, unused, until it is retired;
  accounts created or changed there after 2026-12-05 are not copied.
- The full procedure, the scripts (`scripts/authentik/`) and the problems
  met on the way are in
  [authentik user migration](../docs/operations/authentik-user-migration.md).

### Jellyfin LDAP (outpost for Jellyfin's LDAP plugin)

Jellyfin (Mac mini, `192.168.50.155`, published at `nikflix.ca`) signs
users in with its LDAP plugin. This authentik serves that through the
**Jellyfin LDAP outpost** (added and switched over 2026-12-05):

```
Jellyfin LDAP plugin --ldaps://ldap.lab.pcenicni.dev:636--> Traefik (192.168.10.240,
  "ldaps" TCP entrypoint, IP allow-list) --TLS passthrough--> authentik-outpost-jellyfin-ldap
  --> bind flow nikflix-ldap-bind-flow + access check (app "Jellyfin")
```

| Part | Where |
|---|---|
| Provider "Jellyfin LDAP", app "Jellyfin", group "Jellyfin Users", bind flow, `jellyfin-ldap` account | Blueprint (`values/authentik-values.yaml`, "Jellyfin LDAP" entries) |
| Bind account's app password | `manifests/secrets/authentik-jellyfin-ldap.yaml` (worker env `JELLYFIN_LDAP_BIND_PASSWORD`, set as the token key by the blueprint) |
| Outpost Deployment, Service, `IngressRouteTCP`, `MiddlewareTCP` allow-list, certificate | `manifests/authentik-outpost/jellyfin-ldap.yaml` |
| Outpost token | `manifests/secrets/authentik-outpost-jellyfin-ldap-token.yaml` |
| `ldaps` entrypoint (container 6636, Service 636) | `values/traefik-values.yaml` |

- **Name and certificate.** The `*.lab.pcenicni.dev` wildcard already
  points to Traefik, so no DNS record is needed. cert-manager issues
  `ldap.lab.pcenicni.dev`. The secret is mounted into the worker at
  `/certs/ldap.lab.pcenicni.dev`, and certificate discovery imports it as
  the keypair the provider serves (renewals update it).
- **Who may connect:** only `192.168.50.155` (and `127.0.0.1`, which is
  reachable only through `kubectl port-forward`). Add an address to the
  `MiddlewareTCP` to allow another host.
- **Who may sign in:** members of `Jellyfin Users`. Its members live in
  the database, not in git; at creation it got all 51 migrated users. To
  remove someone's Jellyfin access, remove them from the group.
- **Bind flow.** The outpost runs the provider's `authorization_flow`
  (the UI calls it "Bind flow") for every bind. It is
  `nikflix-ldap-bind-flow`: identification, password, login, and no MFA
  step (TV and phone apps cannot answer one). The bind account binds with
  an app password, and has a user binding on the app (it is not in
  `Jellyfin Users`, so Jellyfin's search does not list it) and
  `search_full_directory` on the provider.
- **Modes:** bind `direct` (each bind runs the flow: password changes and
  group removals apply at once); search `cached` (new users show up in
  searches after the outpost's next refresh, a few minutes).
- **Test** without the Mac mini:
  `kubectl -n traefik port-forward <traefik pod> 16636:6636`, then bind
  to `127.0.0.1:16636` with TLS server name `ldap.lab.pcenicni.dev`.

Jellyfin plugin settings (Dashboard -> Plugins -> LDAP-Auth):

| Setting | Value |
|---|---|
| LDAP Server | `ldap.lab.pcenicni.dev` |
| LDAP Port | `636` |
| Secure LDAP | on; StartTLS off; Skip SSL/TLS verification off |
| LDAP Bind User | `cn=jellyfin-ldap,ou=users,dc=ldap,dc=nikflix,dc=ca` (no spaces after the commas: the outpost matches the DN exactly, and a space gives "insufficient access") |
| LDAP Bind User Password | `JELLYFIN_LDAP_BIND_PASSWORD` from the secret above |
| LDAP Base DN for searches | `dc=ldap,dc=nikflix,dc=ca` |
| LDAP Search Filter | `(&(objectClass=user)(memberOf=cn=Jellyfin Users,ou=groups,dc=ldap,dc=nikflix,dc=ca))` |
| LDAP Search Attributes | `cn, mail, displayName` |
| LDAP Uid Attribute | `cn` (in authentik, `uid` is a hash, not the username) |
| LDAP Admin Filter | `(memberOf=cn=Lab Admins,ou=groups,dc=ldap,dc=nikflix,dc=ca)` or empty |
| Allow password change | off (authentik's LDAP is read-only) |

## Configuring the authentik admin account

### First login

Go to `https://auth.lab.pcenicni.dev/` and sign in as `akadmin` - the
`AUTHENTIK_BOOTSTRAP_PASSWORD` env var (see
`dev/values/authentik-values.yaml`) already created this account on first
boot, so there's no setup wizard to click through. Get the password by
decrypting `dev/manifests/secrets/authentik-config.yaml`:

```sh
sops -d dev/manifests/secrets/authentik-config.yaml | grep AUTHENTIK_BOOTSTRAP_PASSWORD
```

(see [Secrets management](#secrets-management) below for `SOPS_AGE_KEY_FILE`
setup). This value only creates `akadmin` the *first* time authentik starts
against an empty database - changing it in git afterward does nothing to the
already-created account. Rotate the account's actual password from inside
authentik instead (next section), not by editing this file.

### Secure the account after first login

Do these two things immediately after the first login, before creating or
inviting any other users:

1. **Change the `akadmin` password.** User menu (top right) → **Settings** →
   set a new password. This replaces the bootstrap password from git with
   one that exists only in authentik's database.
2. **Enable MFA (TOTP) on `akadmin`.** Same **Settings** page → **Add TOTP
   Authenticator**. `akadmin` is a superuser with unrestricted access to
   every app this cluster's SSO covers (see [SSO /
   authentik](#sso--authentik)) and to authentik's own admin interface, so
   treat it like a root account, not a day-to-day login.

### Day-to-day admin access

Prefer creating a personal admin user over sharing `akadmin` for regular
use. In authentik's admin interface: **Directory → Users → Create**, then
**Directory → Groups → authentik Admins → members** to add that user - this
is the same built-in superuser group `akadmin` belongs to, created
automatically by authentik itself (not by this repo's blueprint).

### Granting app access to other users

The `Grafana Admins`/`Editors`/`Viewers`, `ArgoCD Admins`/`Viewers`, and
`Headlamp Admins` groups the `authentik-blueprints` ConfigMap creates (see
[SSO / authentik](#sso--authentik)) start with no members except `akadmin`.
To give someone access to Grafana or ArgoCD: **Directory → Users → Create**
for them, then **Directory → Groups → <group name> → members** to add them
to the group matching the access level they need. Membership takes effect
on their next login - no sync or cluster change required, since this is
authentik-internal state, not something GitOps tracks.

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
