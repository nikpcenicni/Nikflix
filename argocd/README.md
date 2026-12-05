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
│   │   ├── bambuddy.yaml
│   │   ├── bazarr.yaml
│   │   ├── cert-manager.yaml
│   │   ├── eclipse-che.yaml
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
│   │   ├── sabnzbd.yaml
│   │   ├── seerr.yaml
│   │   ├── sonarr.yaml
│   │   ├── sops-secrets-operator.yaml
│   │   ├── spoolman.yaml
│   │   ├── traefik.yaml
│   │   ├── vikunja.yaml
│   │   ├── argocd.yaml
│   │   ├── argocd-config.yaml
│   │   ├── authentik-outpost.yaml
│   │   ├── che-cluster.yaml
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
│   │   ├── bambuddy-values.yaml
│   │   ├── bazarr-values.yaml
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
│   │   ├── sabnzbd-values.yaml
│   │   ├── seerr-values.yaml
│   │   ├── sonarr-values.yaml
│   │   ├── sops-secrets-operator-values.yaml
│   │   ├── spoolman-values.yaml
│   │   ├── traefik-values.yaml
│   │   └── vikunja-values.yaml
│   └── manifests/
│       ├── argocd/              # vendored copy of ArgoCD's own install manifest
│       ├── argocd-config/
│       ├── authentik-outpost/
│       ├── che-cluster/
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
  `authentik-outpost`, `che-cluster`, `cluster-issuers`, `coredns`,
  `ingress-apps`, `media-forward-auth`, `metallb-pool`,
  `oidc-rbac`, `secrets` in `dev/`) each use one source: a directory of
  plain Kubernetes manifests under that cluster's `manifests/`.

## Applications (dev)

| Application | Deploys | Namespace | Purpose |
|---|---|---|---|
| `alloy` | Helm chart `alloy` from the Grafana chart repository, values in `dev/values/alloy-values.yaml` | `monitoring` | Per-node log shipper. Alloy runs as a DaemonSet on every node and sends pod logs to Loki. |
| `authentik` | Helm chart `authentik` from the authentik chart repository, values in `dev/values/authentik-values.yaml` | `authentik` | Identity provider (SSO). Serves `auth.lab.pcenicni.dev`. Its values file embeds a declarative [blueprint](https://docs.goauthentik.io/customize/blueprints/) (`authentik-blueprints` ConfigMap) that creates the OAuth2/OIDC provider, application, and RBAC groups for Grafana, ArgoCD, and Headlamp - see [SSO / authentik](#sso--authentik). The server and worker pods each expose their own `:9300` metrics endpoint; `server.metrics`/`worker.metrics` (chart-native `enabled`/`serviceMonitor.enabled`, not raw manifests) turn on the Service + ServiceMonitor pair for each, feeding a Grafana authentik dashboard. Depends on `sops-secrets-operator` and `secrets` having synced first. |
| `ballast` | Helm chart `ballast` from `ghcr.io/tight-line/charts` (OCI), values in `dev/values/ballast-values.yaml` | `ballast` | [Ballast](https://github.com/Tight-Line/ballast) - auto-rightsizing operator. Measures real CPU/memory/ephemeral-storage usage per workload (via `metrics-server` and the kubelet Summary API) and applies rightsized requests/limits, either at admission or on already-running pods through the in-place pod resize API. This Application installs the operator, its CRDs (`WorkloadProfile`, `ClusterResourcePolicy`/`ResourcePolicy`, `MetricsSource`, `BallastConfig`), and its cert-manager-backed admission webhook - it is opt-in per workload via a `ballast.tightlinesoftware.com/mode` label on the workload's pod template (set through `defaultPodOptions.labels` in that app-template Application's own values file, not here). The full media stack (`bazarr`, `profilarr`, `seerr`, `prowlarr`, `qbittorrent`, `radarr`, `sabnzbd`, `sonarr`) is enrolled at `mode: resize`, the full measure+apply+resize lifecycle - convenience apps, not cluster-critical infra - as are `bambuddy` and `spoolman`. Nothing else is enrolled. Bundles its own Valkey instance (PVC-backed, `local-path`) for usage history. Depends on `cert-manager` having synced first (the chart's own self-signed Issuer/Certificate for its webhook's serving certificate) and `metrics-server` having synced first (its default `MetricsSource` needs the Metrics API to actually read from). |
| `bambuddy` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/bambuddy-values.yaml` | `bambuddy` | Print archive, monitoring, and queue manager for Bambu Lab printers ([maziggy/bambuddy](https://github.com/maziggy/bambuddy)). Built-in SQLite database and print archive on a `local-path` PVC. Plain pod networking: it connects out to each printer (MQTT/FTPS), so printers are added by IP (no SSDP discovery). One virtual printer (server modes only, not proxy mode) is exposed on its own MetalLB LoadBalancer Service pinned to `192.168.10.245` - add it in the slicer manually by that IP after importing Bambuddy's CA certificate. No widget type in Homepage, so its tile uses `siteMonitor`. Sits behind the shared forward-auth middleware. Enrolled in Ballast at `mode: resize`. |
| `bazarr` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/bazarr-values.yaml` | `media` | Subtitle automation - watches the Sonarr/Radarr libraries and fetches matching subtitles. See [Media stack](#media-stack). |
| `cert-manager` | Helm chart `cert-manager` from the jetstack chart repository, values in `dev/values/cert-manager-values.yaml` | `cert-manager` | Issues and renews TLS certificates. Brought under GitOps at the chart version already running (`cert-manager-v1.21.0`) - see [Applications brought under GitOps](#applications-brought-under-gitops). `cluster-issuers` depends on this. Syncs with `ServerSideApply=true`, same annotation-size reasoning as `kube-prometheus-stack`. |
| `eclipse-che` | Helm chart `eclipse-che` from the Eclipse Che chart repository (che-operator and the CheCluster Custom Resource Definitions (CRDs)) | `eclipse-che` | Installs the Che operator only. The `che-cluster` Application's `CheCluster` custom resource configures the actual instance. Single-source, not the usual two-source shape: this chart's `values.yaml` is empty, and nothing in it is templated, so there is no matching `dev/values/eclipse-che-values.yaml`. Depends on `cert-manager` having synced first, for the chart's own Issuer/Certificate pair for its admission webhook's serving certificate. Syncs with `ServerSideApply=true` - same annotation-size reasoning as `kube-prometheus-stack`. Its CRD is about 22,700 lines. |
| `headlamp` | Helm chart `headlamp` from the Headlamp chart repository, values in `dev/values/headlamp-values.yaml` | `headlamp` | Web-based Kubernetes dashboard. Brought under GitOps at the chart version already running (`headlamp-0.43.0`). SSO-wired against authentik - see [SSO / authentik](#sso--authentik) and [Cluster-wide OIDC / RBAC](#cluster-wide-oidc--rbac). Depends on the `headlamp-oidc` SopsSecret and `sops-secrets-operator` having synced first. |
| `homepage` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/homepage-values.yaml` | `homepage` | [Homepage](https://gethomepage.dev) - admin overview dashboard for every app in this cluster, grouped into sections (Media Requests, Arr Stack, Downloads, Monitoring, Platform) with live per-tile status widgets - see [Homepage](#homepage). Serves `dash.lab.pcenicni.dev`. Deliberately *not* the bare `lab.pcenicni.dev` apex: that single-label name was shadowed by the Pangolin `*.pcenicni.dev` wildcard CNAME in the public Cloudflare zone (Pangolin is now removed; delete that record), so unlike every other `*.lab.pcenicni.dev` host (which cleanly NXDOMAINs if a client's DNS ever slips off the pi-hole override), the apex would need a permanent placeholder record to avoid falling through to Pangolin - and that placeholder itself is publicly resolvable/proxied, so any client that queries public DNS for it even briefly gets routed to a live Cloudflare edge with nothing behind it (a 522), instead of just failing to resolve like its siblings. `dash.` avoids that whole failure class the same way the rest of the stack does. Behind the same domain-level `media-authentik-forward-auth` Middleware the media stack uses (cross-namespace reference), since it surfaces status/tokens for every other admin tool. Depends on `authentik-outpost` having synced first, same as the media stack. |
| `kube-prometheus-stack` | Helm chart `kube-prometheus-stack` from the Prometheus Community chart repository, values in `dev/values/kube-prometheus-stack-values.yaml` | `monitoring` | Metrics and dashboards. The chart installs Prometheus and Grafana. The dev cluster's values file disables Alertmanager and configures Grafana's `auth.generic_oauth` against authentik, mapping the `Grafana Admins`/`Grafana Editors`/`Grafana Viewers` authentik groups to Grafana's Admin/Editor/Viewer org roles. Syncs with `ServerSideApply=true` - the prometheus-operator CRDs this chart installs are too large for client-side apply's `last-applied-configuration` annotation (hits Kubernetes' 262144-byte annotation limit). |
| `loki` | Helm chart `loki` from the Grafana chart repository, values in `dev/values/loki-values.yaml` | `monitoring` | Log storage. Loki stores the logs that Alloy sends to it. The dev cluster's values file sets single-binary mode with filesystem storage. |
| `metallb` | Helm chart `metallb` from the official metallb chart repository, values in `dev/values/metallb-values.yaml` | `metallb-system` | Assigns LoadBalancer IPs on bare metal. Brought under GitOps at the chart version already running (`metallb-0.16.1`) - see [Applications brought under GitOps](#applications-brought-under-gitops). `metallb-pool` depends on this. Syncs with `ServerSideApply=true`. |
| `metrics-server` | Helm chart `metrics-server` from the official metrics-server chart repository, values in `dev/values/metrics-server-values.yaml` | `kube-system` | Kubernetes Metrics API (`kubectl top nodes`/`kubectl top pods`). Runs with `--kubelet-insecure-tls` - confirmed live as necessary: Talos's kubelet serving certs are valid but only SAN the node's hostname, not its IP, so scraping via `InternalIP` (this chart's default preferred address type) fails certificate verification otherwise. This only disables metrics-server's outbound verification of each kubelet's own cert; the Metrics API it serves to callers (`kubectl top`, Ballast, HPA) still goes over its own generated serving certificate. `ballast` depends on this for its default `kubernetesMetrics` `MetricsSource`. |
| `opengym` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/opengym-values.yaml` | `opengym` | Self-hosted gym and bodyweight workout tracker ([duartesantos8/opengym](https://github.com/duartesantos8/opengym)). Two containers in one pod: `api` (Go backend, port 3000, SQLite database on a `local-path` PVC at `/data`) and `web` (nginx frontend, port 80). They communicate over `localhost` since they share the same pod network namespace. Serves `gym.lab.pcenicni.dev`. Uses WebAuthn passkey authentication - NOT behind the shared `media-authentik-forward-auth` Middleware (passkeys are bound to the specific origin and the user interacts with the login flow directly, same reasoning as `vikunja`/`seerr`). No sync-order dependencies. |
| `profilarr` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/profilarr-values.yaml` | `media` | Configuration management for Sonarr/Radarr custom formats and quality profiles ([Dictionarry-Hub/profilarr](https://github.com/Dictionarry-Hub/profilarr)). Two containers in the pod: `main` (the web UI/API, port 6868) and `parser` (custom format/quality profile testing, reached over `localhost` rather than a Docker Compose service name). `AUTH=off` - sits behind the shared forward-auth middleware like the rest of the admin-tool apps, not Profilarr's own native OIDC support. See [Media stack](#media-stack). |
| `prometheus-pve-exporter` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/prometheus-pve-exporter-values.yaml` | `monitoring` | Scrapes the separate "noble" Proxmox VE cluster (3 nodes, API at `192.168.10.10:8006`, reachable from this cluster's pods) over its API using a read-only `monitoring@pve`/`PVEAuditor` token, so kube-prometheus-stack's Prometheus can feed a Grafana "Proxmox via Prometheus" dashboard. Mounts the `pve-exporter-config` SopsSecret as `/etc/pve.yml`. Not a plain `/metrics` scrape - it's a blackbox-style multi-target exporter, so its values file's `serviceMonitor` block (native to this chart version, no raw manifest needed) hits `/pve?target=192.168.10.10` and relabels the scraped series' `instance` label to the actual Proxmox host. Depends on the `pve-exporter-config` SopsSecret and `sops-secrets-operator` having synced first. |
| `prowlarr` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/prowlarr-values.yaml` | `media` | Indexer manager - one place to configure trackers/indexers, pushed out to Sonarr, Radarr, and the downloaders. See [Media stack](#media-stack). |
| `qbittorrent` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/qbittorrent-values.yaml` | `media` | Torrent download client, routed through a PIA VPN via a gluetun sidecar container in the same pod. See [Media stack](#media-stack). Depends on the `qbittorrent-vpn-credentials` SopsSecret and `sops-secrets-operator` having synced first. |
| `radarr` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/radarr-values.yaml` | `media` | Movie automation - same as Sonarr, for movies. See [Media stack](#media-stack). |
| `sabnzbd` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/sabnzbd-values.yaml` | `media` | Usenet download client - no VPN needed (provider-based, not peer-to-peer). See [Media stack](#media-stack). |
| `seerr` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/seerr-values.yaml` | `media` | User-facing request portal - approved requests get forwarded to Sonarr/Radarr. Replaces the former `jellyseerr` Application (seerr-team/seerr is the same project, renamed) - deployed as a fresh instance, not migrated. See [Media stack](#media-stack). |
| `sonarr` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/sonarr-values.yaml` | `media` | TV automation - tracks wanted episodes, searches indexers, sends grabs to a downloader, imports finished files. See [Media stack](#media-stack). |
| `sops-secrets-operator` | Helm chart `sops-secrets-operator` from the isindir chart repository, values in `dev/values/sops-secrets-operator-values.yaml` | `sops` | Watches `SopsSecret` custom resources cluster-wide and decrypts them into real Kubernetes Secrets - see [Secrets management](#secrets-management). |
| `spoolman` | Helm chart `app-template` from the bjw-s chart repository, values in `dev/values/spoolman-values.yaml` | `spoolman` | 3D printer filament spool inventory and usage tracking ([Donkie/Spoolman](https://github.com/Donkie/Spoolman)). Built-in SQLite database on a `local-path` PVC, with Spoolman's own nightly backup into the same volume. No native auth - sits behind the shared forward-auth middleware like the admin-tool apps. Enrolled in Ballast at `mode: resize`. |
| `traefik` | Helm chart `traefik` from the official traefik chart repository, values in `dev/values/traefik-values.yaml` | `traefik` | Ingress controller. Brought under GitOps at the chart version already running (`traefik-41.0.2`) - see [Applications brought under GitOps](#applications-brought-under-gitops). `ingress-apps` routes through this. Syncs with `ServerSideApply=true`. |
| `vikunja` | Helm chart `vikunja` from the OCI registry (`oci://ghcr.io/go-vikunja/helm-chart`, version `2.4.0`), values in `dev/values/vikunja-values.yaml` | `vikunja` | Self-hosted task manager ([vikunja.io](https://vikunja.io)) - todo lists and project boards. Single Go binary with embedded frontend, SQLite database on a `local-path` PVC. Serves `vikunja.lab.pcenicni.dev`. OIDC-wired against Authentik (provider slug `vikunja`, application slug `vikunja`) - see [SSO / authentik](#sso--authentik). Local (username/password) auth is disabled; OIDC is the only login path. OIDC client_id and client_secret come from `vikunja-oidc-secret` (decrypted from `dev/manifests/secrets/vikunja-oidc-secret.yaml`). NOT behind the shared `media-authentik-forward-auth` Middleware - Vikunja has its own OIDC login flow (same reasoning as `seerr`). Depends on `sops-secrets-operator` having synced first (for `vikunja-oidc-secret`) and on `authentik`'s blueprint having synced first (for the provider/application to exist). |
| `argocd` | Raw manifests (vendored upstream install manifest) in `dev/manifests/argocd/` | `argocd` | The rest of ArgoCD's own install, beyond what `argocd-config` manages - CRDs, controllers, RBAC. ArgoCD managing itself - see [Applications brought under GitOps](#applications-brought-under-gitops). |
| `argocd-config` | Raw manifests in `dev/manifests/argocd-config/` | `argocd` | Patches the `argocd-cm`, `argocd-rbac-cm`, and `argocd-cmd-params-cm` ConfigMaps that ArgoCD's own install created. Wires up OIDC login against authentik, maps the `ArgoCD Admins`/`ArgoCD Viewers` authentik groups to ArgoCD's built-in `admin`/`readonly` roles, and keeps `argocd-server` running in `--insecure` mode since Traefik terminates TLS. Also owns three `ServiceMonitor` resources (`servicemonitors.yaml`) for ArgoCD's `argocd-metrics`, `argocd-server-metrics`, and `argocd-notifications-controller-metrics` Services - the vendored `argocd` install creates those Services but no ServiceMonitor, so kube-prometheus-stack's Prometheus never scraped `argocd_*` metrics without these, leaving the community "ArgoCD" Grafana dashboard (ID 14584) empty. |
| `authentik-outpost` | Raw manifests in `dev/manifests/authentik-outpost/` | `authentik` | Deployment/Service for the media stack's authentik proxy outpost - see [SSO: authentik forward-auth](#sso-authentik-forward-auth-domain-level). Not authentik-managed (no service-connection configured), so tracked like any other by-hand Deployment. Also carries its own ServiceMonitor for its `:9300` metrics port - most of the Grafana authentik dashboard's panels are `authentik_outpost_*` metrics that only this outpost exports, not the main server/worker (see `authentik`'s row above). Depends on the `authentik` Application's blueprint and the `authentik-outpost-media-token` SopsSecret. |
| `che-cluster` | Raw manifests in `dev/manifests/che-cluster/` | `eclipse-che` | The `CheCluster` v2 custom resource that configures the actual Eclipse Che instance (dashboard at `che.lab.pcenicni.dev`) - see [Eclipse Che](#eclipse-che). Depends on `eclipse-che` (the operator/CRD), `devworkspace-operator` (che-operator's own reconcile hard-fails without it), `authentik`'s blueprint (the "Eclipse Che" OAuth2 provider/application), and `secrets`' `che-oauth-client-secret` SopsSecret having synced first. |
| `cluster-issuers` | Raw manifests in `dev/manifests/cluster-issuers/` | `cert-manager` | cert-manager `ClusterIssuer` resources. The manifests define a Let's Encrypt staging issuer and a Let's Encrypt production issuer, both through a Cloudflare DNS-01 challenge for the `pcenicni.dev` zone. |
| `coredns` | Raw manifests in `dev/manifests/coredns/` | `kube-system` | Patches the `coredns` ConfigMap Talos's own bootstrap installed, so pods resolve five `*.lab.pcenicni.dev` hostnames to Traefik's in-cluster IP directly instead of falling through to public DNS - see [SSO / authentik](#sso--authentik). |
| `devworkspace-operator` | Raw manifest (vendored upstream `combined.yaml`, v0.41.0) in `dev/manifests/devworkspace-operator/` | `devworkspace-controller` | CRDs and controller that che-operator hard-requires at runtime - discovered live during the Eclipse Che rollout when che-operator's manager and its `CheCluster` reconcile both failed with "no matches for kind DevWorkspaceOperatorConfig/DevWorkspaceRouting" without it. The `eclipse-che` Helm chart does not install this itself. Depends on `cert-manager` having synced first (its webhook's Certificate/Issuer). `eclipse-che` and `che-cluster` depend on this having synced first - no sync-wave is set, so che-operator crash-loops/reconcile-fails for a few minutes until this lands, then recovers on its own (same selfHeal-driven convergence as `cluster-issuers`/`authentik-outpost` elsewhere in this table). |
| `ingress-apps` | Raw manifests in `dev/manifests/ingress-apps/` | `default` (each resource sets its own namespace) | `Ingress` resources for ArgoCD, Headlamp, Grafana, and authentik. Each resource routes traffic through Traefik and requests a certificate from the `letsencrypt-prod` cluster issuer. |
| `media-forward-auth` | Raw manifests in `dev/manifests/media-forward-auth/` | `media` | Traefik `Middleware` for the media stack's authentik SSO - see [SSO: authentik forward-auth](#sso-authentik-forward-auth-domain-level). Depends on `authentik-outpost` having synced first. |
| `metallb-pool` | Raw manifests in `dev/manifests/metallb-pool/` | `metallb-system` | MetalLB `IPAddressPool` and `L2Advertisement` resources. These resources give MetalLB the address range `192.168.10.240`–`192.168.10.245` to assign to `LoadBalancer` services. |
| `oidc-rbac` | Raw manifests in `dev/manifests/oidc-rbac/` | `default` (all resources are cluster-scoped) | `ClusterRoleBinding` resources granting Kubernetes RBAC to the cluster-wide `k8s-human-access` and `headlamp` OIDC identity spaces from the Talos `AuthenticationConfiguration` (live on all three control-plane nodes) - see [Cluster-wide OIDC / RBAC](#cluster-wide-oidc--rbac). |
| `secrets` | Raw manifests (SOPS-encrypted) in `dev/manifests/secrets/` | `authentik` (each resource sets its own namespace) | `SopsSecret` resources for authentik, Grafana, ArgoCD, and Headlamp's OIDC credentials, ArgoCD's database credentials, pi-hole's API password, and Eclipse Che's OAuth2 client secret (`che-oauth-client-secret`, see [Eclipse Che](#eclipse-che)) - see [Secrets management](#secrets-management). Depends on `sops-secrets-operator` having synced first. |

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
request - confirmed against Headlamp's own docs before wiring any of this,
specifically to avoid repeating the mistake `che` made below.

## Cluster-wide OIDC / RBAC

`development/talos/patches/cp-{helium,argon,neon}.yaml` defines a Talos
`AuthenticationConfiguration` for this cluster - live on all three
control-plane nodes (applied by hand, one node at a time, each with the
reboot Talos required for the change; confirmed directly via `talosctl
read /var/lib/kube-apiserver/authentication-config.yaml` on all three
afterward). It has three JSON Web Token (JWT) authenticator entries that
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

A second entry, `che` (Eclipse Che's dashboard OIDC login), also exists
here. This repository briefly removed it, on the mistaken conclusion
(from reading only `pkg/deploy/gateway/gateway.go`) that che-operator
never forwards a user's own OIDC token to the Kubernetes API server on
plain Kubernetes. That conclusion was wrong, discovered live the first
time a real login actually reached this code path: che-dashboard's own
backend (`packages/dashboard-backend/src/routes/api/helpers/getToken.ts`,
used by every route via
`kubeConfigProvider.getKubeConfig(getToken(request))`) builds its
Kubernetes API client straight from the browser's forwarded Authorization
bearer header, on every platform - the `gateway.go` finding was about a
narrower, unrelated OpenShift-specific check inside the gateway itself,
not about the dashboard's own token handling. Removing the `che` entry
left `che-dashboard` presenting a token the apiserver had no way to
trust, producing a real `401 Unauthorized` ("Unable to list
devworkspaces"). The entry's `claimMappings` intentionally differ from
`k8s-human-access`: `username` maps the `name` claim (not `sub`), with no
prefix, because che-operator itself provisions per-user RBAC for a
Kubernetes `User` matching that exact claim unprefixed - confirmed live
by inspecting the `RoleBinding` che-operator had already created, bound
to `User "authentik Default Admin"` (Authentik's `name` field for the
`akadmin` account, not `sub`/`preferred_username`/email). The two
identity spaces still stay separated - not by username shape, but by
OIDC audience: a `che`-issued token's audience never matches
`k8s-human-access`'s expected audience, so it can never be used for that
tighter path regardless of claim mapping. No `oidc-rbac` ClusterRole/
ClusterRoleBinding exists for `che` identities - che-operator provisions
namespace-scoped RoleBindings itself per user, through `CheCluster`'s
`devEnvironments.user.clusterRoles` - see [Eclipse Che](#eclipse-che).

- **`headlamp`** - the Headlamp web dashboard's own OIDC login (see [SSO /
  authentik](#sso--authentik) above). Same `claimMappings` shape as
  `k8s-human-access` (`sub`/`groups`, no prefix) rather than `che`'s
  `name`-based one: Headlamp has no equivalent to che-operator's own
  per-user RBAC provisioning, so this identity space needs a real,
  generic `oidc-rbac` binding - `headlamp-oidc-cluster-admin`, bound to
  `cluster-admin` for the same reason `k8s-human-access` is (the repo
  owner already has that access today through the X.509 admin
  kubeconfig; this is a second front door onto the same level, not an
  expansion of it). Verified live, unlike `che`'s first attempt: Headlamp's
  own docs confirm it forwards its OIDC `id_token` straight to the
  Kubernetes API server as a Bearer token on every request, before this
  entry was added, not after a live failure.

All three `jwt[]` entries' OIDC discovery depends on `kube-apiserver` being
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

## Eclipse Che

Two Applications, split the same way as cert-manager and
cluster-issuers - one Application for the operator, one for the custom
resource:

- **`eclipse-che`** - the che-operator chart (Custom Resource Definitions
  (CRDs) and the controller only). Single-source, not the usual
  two-source Helm-chart shape: this chart's `values.yaml` is empty, and
  nothing in it is templated - see that Application's own comment for
  details. Depends on `cert-manager` having synced first. The chart's own
  `che-operator-selfsigned-issuer`/`che-operator-serving-cert` pair (an
  `Issuer` and a `Certificate` for the operator's own admission and
  conversion webhook) needs cert-manager's CRDs and controller to already
  exist.
- **`che-cluster`** - the `CheCluster` v2 custom resource
  (`dev/manifests/che-cluster/checluster.yaml`) that configures the Che
  instance, at `che.lab.pcenicni.dev`. Depends on `eclipse-che` having
  synced first, for the `CheCluster` CRD itself. It also depends on
  `authentik`'s blueprint (the "Eclipse Che" OAuth2 provider/application -
  see [SSO / authentik](#sso--authentik)) and on `secrets`'
  `che-oauth-client-secret` SopsSecret having synced first, for the OIDC
  config below to work.

Sized for this cluster's 6GiB-per-node capacity, rather than upstream's
stock example values:

- `components.cheServer`/`components.dashboard` pin explicit, conservative
  resource requests and limits, instead of the operator's own defaults
  (see `checluster.yaml`'s comments for the exact numbers and where they
  came from). `components.pluginRegistry.openVSXURL` and
  `components.devfileRegistry.disableInternalRegistry` point at the public
  upstream registries. This setup replaces an embedded OpenVSX registry, a
  Postgres database, and an internal devfile-registry pod - upstream's own
  recommended lightweight config, and a meaningful resource saving here.
- `devEnvironments.defaultContainerResources` and `.containerResourceCaps`
  bind every *workspace* container (not the platform components above) to
  a 512Mi/200m request and a 2Gi/1cpu limit. This is much lower than the
  512Mi-request/6Gi-limit range some upstream examples use. Adjust these
  values once a real workspace has run and its true resource footprint is
  known.
- `devEnvironments.storage.perUserStrategyPvcConfig.storageClass` sets
  `local-path` explicitly. `local-path` is this cluster's only
  StorageClass.
- `devEnvironments.user.clusterRoles` grants `che-user-workspace-edit` to
  each Che-provisioned user's own per-user-namespace `ServiceAccount`.
  `che-user-workspace-edit` is a `ClusterRole` defined as a second
  document in `checluster.yaml`. It aggregates the built-in `edit`
  ClusterRole's rule set, through the standard
  `rbac.authorization.k8s.io/aggregate-to-edit: "true"` selector.
  che-operator creates the binding automatically, as a namespace-scoped
  `RoleBinding` - not `cluster-admin` or `admin`. A workspace terminal
  that runs arbitrary devfile-supplied tooling does not need
  cluster-scoped or RBAC-escalation permissions to manage ordinary
  objects in its own namespace. See [Cluster-wide OIDC /
  RBAC](#cluster-wide-oidc--rbac) above, and the "Per-user delegation
  model" note below, for why this replaced the apiserver-OIDC approach
  staged there originally.

**Networking**: che-operator creates its **own** `Ingress` objects,
derived from `spec.networking.domain`, `hostname`, `annotations`, and
`ingressClassName`. This differs from every other app in this repository,
which gets a hand-written `Ingress` in `ingress-apps.yaml`. che-operator's
own `pkg/deploy/ingress.go` confirms this behavior directly; the CRD field
names alone do not confirm it. So `ingress-apps.yaml` has no
`che-cluster` entry. Instead, `checluster.yaml` sets
`ingressClassName: traefik` and
`cert-manager.io/cluster-issuer: letsencrypt-prod` directly. This gives
the same result the hand-written Ingresses in `ingress-apps.yaml` get.
A pi-hole wildcard DNS entry covers whatever hostname che-operator's
Ingress ends up using, including per-workspace subdomains, with no
per-host config at all - see [DNS / external-dns](#dns--external-dns)
below. `coredns` now has a fifth `che.lab.pcenicni.dev` entry, for the
same in-cluster-callback reason as the other four - see that
Application's manifest.

Per-workspace endpoints get their own subdomain under
`spec.networking.domain` (for example,
`<user>-<workspace>-<endpoint>.che.lab.pcenicni.dev`). This cluster has no
wildcard certificate for that subdomain pattern. `checluster.yaml` enables
`devEnvironments.networking.externalTLSConfig`, with the same
`cert-manager.io/cluster-issuer` annotation. So cert-manager issues a real
per-workspace certificate through the DNS-01 challenge instead. Expect a
delay of roughly one to five minutes before a new workspace's endpoints
are reachable over TLS for the first time. Watch Let's Encrypt's rate
limits if users create many workspaces in a short time window. A wildcard
certificate for `*.che.lab.pcenicni.dev` removes this kind of delay. This
repository does not add one now, to avoid introducing that machinery
speculatively. Revisit this decision if the delay becomes a problem in
practice.

**Still needs a real value from a human before login works**:
`spec.networking.auth.oAuthClientName` in `checluster.yaml` is an empty
placeholder. The CheCluster v2 CRD has no secret-reference mechanism for
this field (unlike `oAuthSecret`, which has one). So this field must hold
the literal OIDC client_id string, the same way `argocd-config.yaml`'s
`clientID` and `kube-prometheus-stack-values.yaml`'s `client_id` are
literal. Enter the same value here as `CHE_OAUTH_CLIENT_ID` in
`dev/manifests/secrets/authentik-oauth-clients.yaml`. Separately, enter
the matching `CHE_OAUTH_CLIENT_SECRET` value in
`dev/manifests/secrets/che-oauth-client-secret.yaml`, and run
`sops --encrypt --in-place` on that file. See that file's own header for
the exact steps.

**Per-user delegation model** (this note resolves the open cross-reference
flagged earlier in this section): che-dashboard's backend genuinely does
forward a logged-in user's own OIDC token straight to the Kubernetes API
server for per-request calls (confirmed from its actual source, not
assumed - see [Cluster-wide OIDC / RBAC](#cluster-wide-oidc--rbac) above
for the full story, including the wrong conclusion this repository
briefly drew from a narrower, unrelated check in
`pkg/deploy/gateway/gateway.go`). The `che` `AuthenticationConfiguration`
`jwt[]` entry on all three control-plane nodes exists specifically so the
apiserver trusts those forwarded tokens.

That per-request token use is layered on top of a separate delegation
chain che-operator also runs, per its own ["Configuring cluster roles for
users"](https://eclipse.dev/che/docs/stable/secure/configuring-cluster-roles-for-users/)
documentation, for provisioning: che-operator and che-server run as one
shared privileged service account. `components.cheServer.clusterRoles`
grants this service account the built-in `edit` ClusterRole directly - not
left unset, despite an earlier comment here claiming che-operator's own
defaults were sufficient. That assumption was wrong too, discovered on
the very first real per-user namespace provisioning attempt: Kubernetes'
own RBAC escalation-prevention rule blocked `che` from creating the
`che-user-workspace-edit` RoleBinding below it without holding `edit`
directly, and then blocked `che-operator` itself from granting `che`
that role, for the same reason one level up - fixed with a narrowly
scoped `bind` verb ClusterRole/ClusterRoleBinding for `che-operator` on
just the `edit` ClusterRole (RBAC's own documented mechanism for an
operator granting a role broader than what it holds - see
`checluster.yaml`'s comments for both fixes). This service account
provisions a per-user
namespace and a per-user `ServiceAccount`, with RBAC bound through
`devEnvironments.user.clusterRoles` (see the sizing list above). This
model does not rely on apiserver-level OIDC trust of the user's own
token. authentik's "Eclipse Che" OAuth2Provider is unaffected by any of
this. It only ever authenticates the Che *dashboard* login, a normal
`authorization_code` browser flow to `/api/oauth/callback`, which
che-server itself validates. This provider is never a source of
apiserver-trusted tokens, and nothing in its blueprint config
(`dev/values/authentik-values.yaml`) assumes otherwise.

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
wildcard would give), which is what lets Eclipse Che's dynamic
per-workspace hostnames (`<workspace>.che.lab.pcenicni.dev`, and
deeper) resolve with no extra automation at all - see [Eclipse
Che](#eclipse-che).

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

## Media stack

`seerr`, `sonarr`, `radarr`, `prowlarr`, `qbittorrent`, `sabnzbd`,
`bazarr`, and `profilarr` (all in the `media` namespace) are the Talos-side
half of [docs/architecture/media-stack.md](../docs/architecture/media-stack.md).
Jellyfin itself runs on a Mac Mini outside the cluster and outside this
GitOps tree entirely - see that doc for why. All eight Applications use the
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

| NFS export (OMV `/export/*` alias, not the raw `/srv/mergerfs/...` path) | Mounted at `/torrents` in | Mounted at `/usenet` in | Mounted at `/media` in |
|---|---|---|---|
| `/export/torrents` | qbittorrent, sonarr, radarr | - | - |
| `/export/usenet` | - | sabnzbd, sonarr, radarr | - |
| `/export/media` | - | - | sonarr, radarr, bazarr |

Sonarr and Radarr each mount all three, since either can import from
either download client, then move the finished file into `/media` (see
[media-stack.md's storage section](../docs/architecture/media-stack.md#storage-shared-nas-library)
for why the design moves completed downloads into the library instead of
hardlinking them). Sonarr's and Radarr's own root-folder settings get
pointed at `/media/tv` and `/media/movies` respectively through their web
UIs - see "First-time setup" below. `192.168.10.0/24` (the Talos VMs'
actual network) is already permitted on all three exports per
`/etc/exports` on the NAS - confirm against that file directly if a mount
ever fails unexpectedly.

`PUID`/`PGID` on every container are `1004`/`100`, matching the NAS's
`media` system account and the `users` group the existing data already
belongs to. `UMASK=002` on the apps that write into these exports keeps
newly-created files group-writable. Two of the three shares needed a
one-time permission fix before this would actually work - `media` and
`torrents` were `755` (owner-only write), while `usenet` already had the
right setgid + group-write pattern:

```sh
chmod -R g+w /srv/mergerfs/Pool/Data/media /srv/mergerfs/Pool/Data/torrents
chmod g+s /srv/mergerfs/Pool/Data/media /srv/mergerfs/Pool/Data/torrents
```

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

- **Sonarr** - set the root folder to `/media/tv`.
- **Radarr** - set the root folder to `/media/movies`.
- **Prowlarr** - add Sonarr and Radarr as Applications. Add qBittorrent
  and SABnzbd as Download Clients. Point each entry at the target app's
  in-cluster Service address: `sonarr.media.svc.cluster.local:8989`,
  `radarr.media.svc.cluster.local:7878`,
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

`sonarr`, `radarr`, `prowlarr`, `bazarr`, `qbittorrent`, `sabnzbd`, and
`profilarr` sit behind authentik SSO - `seerr` deliberately doesn't, since it's the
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

Homepage has no database - its entire configuration is four YAML files it
reads from `/app/config/`. `dev/values/homepage-values.yaml` defines all
four inline, under `configMaps.homepage-config.data`, and mounts each one
individually via a `subPath` volumeMount instead of mounting the whole
ConfigMap over `/app/config` - this keeps the rest of that directory part
of the container's own writable filesystem layer, matching how Homepage
expects to run:

- **`settings.yaml`** - title, theme, and the `layout` block that defines
  each section (group) shown on the dashboard and its column count.
- **`services.yaml`** - one entry per section: Media Requests, Arr Stack,
  Downloads, Monitoring, Platform. Every tile's `href` is the app's public
  `*.lab.pcenicni.dev` hostname (what a human clicks), but every tile's
  `widget`/`siteMonitor` check target is the app's **in-cluster Service
  address** instead (what the Homepage pod itself queries) - the
  `coredns` Application (see [SSO / authentik](#sso--authentik) above)
  only patches in-cluster resolution for `auth`/`argocd`/`grafana`/
  `headlamp`/`che`, so every other `*.lab.pcenicni.dev` host doesn't
  resolve from inside the cluster at all, only from the pi-hole wildcard
  on the LAN.
- **`widgets.yaml`** - the header info widgets (search bar, date/time) -
  no credentials, pure convenience.
- **`bookmarks.yaml`** - static links that aren't cluster Applications
  (currently just this repository on GitHub).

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
  `admin.existingSecret`).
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

Profilarr, Bambuddy, Headlamp, and Eclipse Che also use the `siteMonitor` fallback,
for a different reason: none of them have a Homepage widget type at all
(https://gethomepage.dev/widgets/) rather than a missing credential.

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
