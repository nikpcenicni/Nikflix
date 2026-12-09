# Roadmap

<p class="lead">The state of the lab today, what was finished recently, and
all the pending work in one list. Last updated 2026-12-09.</p>

This page collects the open items from the other pages. The details stay
on those pages: follow the links. For the long-term plan (production
cluster, Longhorn, backups), see [Future stack](future/index.md#roadmap).

**Legend:** <span class="pill ok">Done</span> works and is tested ·
<span class="pill wip">In progress</span> started, or waiting on a step ·
<span class="pill plan">Planned</span> not started.

## Current state

| Area | Status | Today |
|---|---|---|
| Proxmox cluster `noble` | <span class="pill ok">Done</span> | 3 nodes (helium, neon, argon), hardened with Ansible. Corosync on two links. `nic2` carries the storage network (VLAN 110, `10.10.110.0/24`, cluster only) |
| Kubernetes `dev-noble` | <span class="pill ok">Done</span> | 6 Talos VMs, 2 per node. Cilium (no kube-proxy), NetworkPolicies enforced in every app namespace |
| GitOps and secrets | <span class="pill ok">Done</span> | ArgoCD app-of-apps with automated sync. SOPS + age for all secrets |
| Policy | <span class="pill wip">In progress</span> | Kyverno: 1 policy enforced, 2 in audit mode |
| Identity (authentik 2026.11) | <span class="pill ok">Done</span> | 51 users migrated from the legacy authentik. Every app restricted to groups. App list grouped (Media, Admin, Apps); lab apps hidden on `auth.nikflix.ca`. Single-page login, password reset by email, pcenicni.dev and Nikflix branding |
| Jellyfin logins | <span class="pill ok">Done</span> | Jellyfin's LDAP plugin uses the cluster's LDAP outpost (`ldaps://ldap.lab.pcenicni.dev:636`, LAN only) |
| Public access | <span class="pill wip">In progress</span> | `nikflix.ca` (Jellyfin), `auth`, `help`, `request`, `rewind`, `books`, `dash`, `news`, `notify` and `inotify.nikflix.ca` through Nginx Proxy Manager in the DMZ. `status.nikflix.ca` on a VPS. `pcenicni.ca`, `books.pcenicni.ca` and `rewind.pcenicni.ca` redirect to the new names. The old `jellyfin.pcenicni.ca` still works as an alias. Other legacy services still on `*.pcenicni.ca` |
| Media stack | <span class="pill wip">In progress</span> | Sonarr, Radarr and Bazarr (each with an anime instance), Prowlarr, Profilarr, qBittorrent (VPN), SABnzbd, Seerr, Maintainerr, Tracearr and Rewindarr. Downloading since 2026-12-06: 13 indexers and 2 Usenet servers copied from the legacy stack, library imported. n8n routes and approves every request. The legacy *arr apps and download clients are turned off (2026-12-06). Open: subtitle providers |
| Notifications | <span class="pill ok">Done</span> | Gotify at `notify.nikflix.ca` (authentik sign-in, iGotify for iPhones): Grafana alerts, ArgoCD, authentik, media apps, Proxmox, Help Desk and request updates |
| Monitoring | <span class="pill ok">Done</span> | Prometheus, Grafana (SSO), alert rules to Gotify |
| Network (UniFi) | <span class="pill wip">In progress</span> | VLANs, DHCP reservations and device names are correct. All VLANs are still in one firewall zone |
| Storage | <span class="pill wip">In progress</span> | Kubernetes uses `local-path` (not replicated). Interim OpenMediaVault NAS on VLAN 50 |
| Backups | <span class="pill plan">Planned</span> | Each app's own backup, copied by hand. See [Disaster recovery](operations/disaster-recovery.md) |

## Recently finished

<div class="nf-timeline" markdown>

<div class="step ok" markdown>
### Switch shop with Nikflix sign-in <span class="pill ok">Done</span> { data-toc-label="Switch shop with Nikflix sign-in" }
Aerofoil now runs our fork
([nikpcenicni/AeroFoil](https://github.com/nikpcenicni/AeroFoil)) with
authentik sign-in (OIDC), on 2026-12-08. Only **Switch Shop Users** and
**Lab Admins** get in; accounts are made at the first sign-in. Tinfoil
and CyberFoil use app passwords that users make in *Profile*. Local
password sign-in is off, and n8n no longer makes shop accounts. See
[Aerofoil: Sign-in](services/aerofoil.md#sign-in).
</div>

<div class="step ok" markdown>
### Forgejo and the knowledge base in Git <span class="pill ok">Done</span> { data-toc-label="Forgejo and the knowledge base in Git" }
Forgejo at `git.lab.pcenicni.dev` (LAN only, authentik sign-in only, Git
over SSH on port 22) with its repositories on the NAS, on 2026-12-07.
The Help Desk articles are now Markdown in the private repository
`nikflix/helpdesk-articles`, published to the Help Desk every 5 minutes
by the `helpdesk-kb-sync` CronJob. The repositories from the two legacy
Gitea servers (`192.168.50.203` and `.204`) were copied to the Forgejo org
`legacy-gitea`, and both Gitea servers were removed. See
[Help Desk: Where the articles live](services/help-desk.md#where-the-articles-live).
</div>

<div class="step ok" markdown>
### Live TV moved to the cluster <span class="pill ok">Done</span> { data-toc-label="Live TV moved" }
Dispatcharr (Jellyfin's tuner and guide, at `192.168.10.241:9191`) with
all its data, on 2026-12-06. m3u-editor was moved too, then removed:
nothing used it. See
[Live TV](services/media-stack.md#live-tv-dispatcharr).
</div>

<div class="step ok" markdown>
### Media stack downloading <span class="pill ok">Done</span> { data-toc-label="Media stack downloading" }
Download clients, Usenet servers and Prowlarr indexers copied from the
legacy stack. The media apps run as the NAS `media` group (1004). Only
the Dictionarry profiles: 1080p for series and older movies, 2160p
Efficient for new and Criterion movies. Anime movies moved to Radarr
(anime). n8n fixes blocked imports. See
[Media stack settings](services/media-stack.md).
</div>

<div class="step ok" markdown>
### Books, newsletter, dashboard and status page <span class="pill ok">Done</span> { data-toc-label="Books, newsletter, dashboard, status" }
BookOrbit at `books.nikflix.ca` with the legacy data, listmonk at
`news.nikflix.ca`, the users' dashboard at `dash.nikflix.ca`, and Gatus
at `status.nikflix.ca` on a VPS. See [Services](services/index.md).
</div>

<div class="step ok" markdown>
### Documentation re-architecture <span class="pill ok">Done</span> { data-toc-label="Documentation re-architecture" }
A *Services* tab with Identity, Help Desk, notifications, media stack and
Homepage pages, moved out of `argocd/README.md`. Home page counts are
generated. Help Desk: new *Getting help* category and articles, the
**Login with Nikflix** button, sample teams removed. See
[Writing the docs](reference/writing-docs.md).
</div>

<div class="step ok" markdown>
### Rewindarr moved to the cluster <span class="pill ok">Done</span> { data-toc-label="Rewindarr moved" }
For users at `rewind.nikflix.ca` (public since 2026-12-05) and
`rewind.lab.pcenicni.dev`. Reads from the cluster Tracearr. See
[Rewindarr](services/media-stack.md#rewindarr).
</div>

<div class="step ok" markdown>
### Tracearr moved to the cluster <span class="pill ok">Done</span> { data-toc-label="Tracearr moved" }
All history copied (5,785 sessions). LAN only, Lab Admins. See
[Tracearr](services/media-stack.md#tracearr).
</div>

<div class="step ok" markdown>
### Jellyfin on nikflix.ca and the cluster authentik <span class="pill ok">Done</span> { data-toc-label="Jellyfin on nikflix.ca" }
Jellyfin signs in through the cluster's LDAP outpost (group *Jellyfin
Users*). Seerr and Maintainerr use `https://nikflix.ca`. See
[Jellyfin LDAP](services/identity.md#jellyfin-ldap).
</div>

<div class="step ok" markdown>
### authentik clean-up <span class="pill ok">Done</span> { data-toc-label="authentik clean-up" }
User migration, Lab Admins and per-app access, app groups, per-host app
visibility, branding, password reset by email. See
[authentik user migration](operations/authentik-user-migration.md).
</div>

<div class="step ok" markdown>
### Notifications with Gotify <span class="pill ok">Done</span> { data-toc-label="Notifications with Gotify" }
One Gotify server for Grafana, ArgoCD, authentik, the media apps,
Proxmox and n8n, with authentik sign-in and personal updates for users.
Replaced ntfy on 2026-12-05.
</div>

<div class="step ok" markdown>
### Anime instances and request routing <span class="pill ok">Done</span> { data-toc-label="Anime instances" }
Sonarr, Radarr and Bazarr for anime. The n8n workflow *Media: route and
approve requests* puts each pending request on the anime or main server
(it replaced a CronJob on 2026-12-06). English audio required, French
second where possible. See [Media stack settings](services/media-stack.md).
</div>

<div class="step ok" markdown>
### Network audit and storage network <span class="pill ok">Done</span> { data-toc-label="Network audit" }
UniFi scan, the critical fixes, device names, and VLAN 110 for storage.
See [Networking](reference/networking.md#known-issues-unifi-scan-2026-12-05).
</div>

</div>

## Pending work

The **Needs** column says what the item needs. *Repo* items can be done
from this repository and the cluster. The other items need someone with
that access.

### 1. Security (do first)

| Item | Needs | Details |
|---|---|---|
| Rotate the Jellyfin LDAP bind password (it was shown in a chat session), then update it in the Jellyfin LDAP plugin | Repo, Jellyfin admin | [Jellyfin LDAP](services/identity.md#jellyfin-ldap) |
| Delete the Pangolin `*.pcenicni.dev` wildcard CNAME. A dangling wildcard allows a subdomain takeover | Cloudflare | [Port map: open items](reference/port-map.md#open-items) |
| Ask GitHub Support to purge the cached refs of pull requests #125 and #126 (they held user names that were removed from the history) | GitHub Support | [authentik user migration](operations/authentik-user-migration.md) |
| Bambuddy (`bambuddy.pcenicni.ca`) is public with its authentication service failing (HTTP 500/503). Disable NPM host 6 or fix it | Nginx Proxy Manager | [Legacy names](reference/networking.md#legacy-names) |

### 2. Retire the legacy stack

What moved, and what still runs on each legacy host, is on
[Legacy stack migration](operations/legacy-migration.md).

| Item | Needs | Details |
|---|---|---|
| Watch Jellyfin logins for 1–2 weeks (users who changed their password on the legacy authentik after 2026-12-05 use the old one or reset it) | — | [After the migration](operations/authentik-user-migration.md#after-the-migration) |
| Then stop the legacy authentik on `auth1` | `auth1` access | [After the migration](operations/authentik-user-migration.md#after-the-migration) |
| Tell users the new Jellyfin address `https://nikflix.ca`, and that passkeys must be registered again. Drafted as the listmonk campaign *Server move and new sign-in (Dec 31 - Jan 2)*, with the other new addresses and the 2026-12-31 to 2027-01-02 downtime | listmonk | [Newsletter](services/newsletter.md) |
| Point Bambuddy (`192.168.50.130`) at the cluster authentik (application *Bambuddy* is ready: issuer `https://auth.nikflix.ca/application/o/bambuddy/`, client in `secrets/bambuddy.yaml`), then stop the legacy authentik on `auth1` (containers stopped, restart `no`, volumes kept). Bambuddy moves to its own Pi later | SSH to `.130` | [Legacy stack migration](operations/legacy-migration.md#what-still-runs-on-the-legacy-stack) |
| Stop the Komodo Periphery agents on `192.168.50.140` and `media-server` (Komodo Core is stopped; SSH from the workstation was blocked by the UniFi IPS on 2026-12-07) | SSH | [Legacy stack migration](operations/legacy-migration.md#what-still-runs-on-the-legacy-stack) |
| Switch shop (moved 2026-12-07, SSO since 2026-12-08): tell `Zoe` and `gsdavidp` the new address `shop.nikflix.ca`, that they sign in with Nikflix, and that Tinfoil and CyberFoil need an app password from *Profile*. Connect once from Tinfoil as `admin` (new `Hauth`) | Users, a Switch | [Aerofoil: Open items](services/aerofoil.md#open-items) |
| Household apps (moved and published 2026-12-07): turn on HSTS in the NPM hosts `budget` and `ai.nikflix.ca`, and rotate the legacy OpenAI key (part of it was shown in a session) | Nginx Proxy Manager, OpenAI | [Household apps: Open items](services/household-apps.md#open-items) |
| After 30–60 days, remove the `jellyfin.pcenicni.ca` alias (check Nginx Proxy Manager logs first) | Nginx Proxy Manager | [Public cluster apps](reference/networking.md#public-cluster-apps-on-nikflixca) |
| Later, delete the stopped legacy BookOrbit stack on `media-server` (`192.168.50.150`) and its volumes `bookorbit-data`, `bookorbit-postgres-data` | `media-server` VM | [Books](services/books.md#data-from-the-legacy-app) |
| Later, delete the stopped legacy Rewindarr container and its Komodo stack on the arrs VM (its config stays in `/mnt/config/rewindarr`) | arrs VM | [Rewindarr](services/media-stack.md#rewindarr) |
| Later, delete the stopped legacy Tracearr container and its volumes on `monitor`, and its Komodo stack | Nginx Proxy Manager, `monitor` | [Tracearr](services/media-stack.md#tracearr) |

### 3. Media stack go-live

| Item | Needs | Details |
|---|---|---|
| Delete the legacy folders on the NAS shares (the legacy download clients are turned off since 2026-12-06) | NAS | [Legacy folders](services/media-stack.md#legacy-folders) |
| Subtitle providers in both Bazarr instances (the first searches send many *Subtitles* messages to Gotify) | Provider accounts | [Open items](services/media-stack.md#open-items) |

### 4. Network

| Item | Needs | Details |
|---|---|---|
| Firewall zones and rules (today all VLANs except Guest are in one zone). Do it in the maintenance window, 2026-12-31 to 2027-01-02 | UniFi admin | [Firewall zones (maintenance window)](reference/networking.md#firewall-zones-maintenance-window) |
| VLAN migration: household devices off VLAN 1, before the maintenance window (IoT moved to 30 and Guest created on 41 on 2026-12-06; give Home Assistant a reservation and update the *IoT Only* network list) | UniFi admin | [Migration from today's setup](reference/networking.md#migration-from-todays-unifi-setup) |
| Replace the `1.1.1.1` backup DNS with the two Pi-hole secondaries | Hardware, UniFi admin | [Known issues](reference/networking.md#known-issues-unifi-scan-2026-12-05) |
| Wi-Fi: WPA3 transition mode, printer to IoT | UniFi admin | [Known issues](reference/networking.md#known-issues-unifi-scan-2026-12-05) |
| Delete about 15 stale DHCP reservations | UniFi admin | [Known issues](reference/networking.md#known-issues-unifi-scan-2026-12-05) |
| Confirm which WAN uses gateway port 5 | UniFi admin | [Port map: open items](reference/port-map.md#open-items) |
| Argon `nic2` links at 1G (the others at 2.5G): check the cable | Hands on | [Port map: open items](reference/port-map.md#open-items) |
| Decide where the corosync (`nic0`) ports of the four new nodes go (the gateway has no free 1G ports) | Decision | [Port map: open items](reference/port-map.md#open-items) |

### 5. Hardware and records

| Item | Needs | Details |
|---|---|---|
| Record `mercury` (rack, hardware) and its VMs | Hands on | [Port map: open items](reference/port-map.md#open-items) |
| Two Pi-hole secondaries (slots 3–4) with Nebula Sync | Hardware, UniFi | [Port map: open items](reference/port-map.md#open-items) |
| Edge proxies (3 Pis, slots 5–7, Traefik and keepalived), the Bambuddy Pi (slot 8) and the `r1-services` PoE budget check | Hardware, UniFi | [Port map: open items](reference/port-map.md#open-items) |

### 6. Documentation

| Item | Needs | Details |
|---|---|---|
| Keep a clone of the Forgejo repository `nikflix/helpdesk-articles` outside the NAS (it is the only copy of the Help Desk articles besides the Help Desk itself) | Workstation | [Help Desk](services/help-desk.md#where-the-articles-live) |

### 7. Inactive accounts

Agreed on 2026-12-06: reminder after 180 days without use, deletion notice
30 days later, deletion after an admin approves it. Family members can
take over as family contact and keep or delete the account. History is
kept, anonymized. Go-live: end of Q1 2027.

| Item | Status | Details |
|---|---|---|
| Daily job in dry-run mode (authentik, Jellyfin and BookOrbit activity; report only) | <span class="pill plan">Planned</span> | [Inactive accounts](services/inactive-accounts.md#build-plan) |
| Email templates, family-member notice, Help Desk request for family contacts | <span class="pill plan">Planned</span> | [Inactive accounts](services/inactive-accounts.md#family-groups) |
| n8n approval, deletion and anonymization | <span class="pill plan">Planned</span> | [Inactive accounts](services/inactive-accounts.md#deletion) |
| Tell users about the rule (Help Desk article, next announcement) | <span class="pill plan">Planned</span> | [Inactive accounts](services/inactive-accounts.md#build-plan) |
| Go live (end of Q1 2027) | <span class="pill plan">Planned</span> | - |

### 8. Platform (long term)

| Item | Status | Details |
|---|---|---|
| **Prometheus data is not on its PVCs.** Both Prometheus instances (`kube-prometheus-stack` and the 400-day SLA one) mount their PVC with `subPath: prometheus-db`, which does not work with `local-path` on Talos: the data is in the kubelet's filesystem and is lost when the kubelet restarts (for example a Talos upgrade). Set `storageSpec.disableMountSubPath: true` for both. The history that exists now is lost once, either way | <span class="pill plan">Planned</span> | [Add an app](tutorials/add-an-app.md#2-write-the-values) |
| Enforce the two Kyverno audit policies, then make the Trivy CI scan fail the build | <span class="pill wip">In progress</span> | [Security](current/security.md#kyverno-policies) |
| Phase 1: two worker nodes (krypton and xenon, HP EliteDesk 800 G5), the workers and Longhorn on them, then the RAM shuffle (32 GB in each worker node, 8 GB in helium, neon and argon) | <span class="pill plan">Planned</span> | [Worker nodes and RAM shuffle](future/worker-nodes.md) |
| Phase 2 (optional): add radon and oganesson | <span class="pill plan">Planned</span> | [Add a Proxmox node](tutorials/add-a-node.md) |
| Phase 3: Longhorn on its own NVMe drives, when its virtual disks are more than 60% full | <span class="pill plan">Planned</span> | [Future stack](future/index.md#roadmap) |
| After Phase 3: BookOrbit read-aloud worker (builds read-along EPUBs from a book's EPUB and audiobook). CPU-heavy, so it waits for the dedicated worker nodes | <span class="pill plan">Planned</span> | [Books: Read-aloud worker](services/books.md#read-aloud-worker-planned) |
| Phase 4: backups to S3 on the NAS (Garage or SeaweedFS) | <span class="pill plan">Planned</span> | [Future stack](future/index.md#roadmap) |
| **Pixelfed and Mastodon instances (blocked until S3 runs on the new NAS).** Both keep their media (photos, video, avatars, cached remote media) in S3-compatible object storage, and that storage grows without limit as they federate, so they wait for S3 (Garage or SeaweedFS, Phase 4) on the target NAS (MS-03, VLAN 10), not the interim OpenMediaVault NAS. Then deploy each with authentik OIDC sign-in, a public `*.nikflix.ca` name through Nginx Proxy Manager, PostgreSQL and Redis in the cluster, and a media-cache clean-up job | <span class="pill plan">Planned</span> | [Future stack](future/index.md#roadmap) |
| Phase 5: production cluster cutover | <span class="pill plan">Planned</span> | [Production cluster](future/production.md) |
| **openNutrition (blocked until it supports OIDC).** Food, supplement and body-weight tracker from the makers of openGym ([duartesantos8/openNutrition](https://github.com/duartesantos8/openNutrition)), with a barcode scanner and Android and iPhone apps. It has only local accounts and passkeys today; OIDC with an operator-run identity provider is on its own list for later ([integration notes](https://github.com/duartesantos8/openNutrition/blob/main/docs/integration-opengym.md)). When it has OIDC, deploy it like Gym (OpenGym): public at `nutrition.nikflix.ca`, authentik sign-in only, a group *Nutrition Users* given through a Help Desk request, PostgreSQL 17 in the cluster, `OPENGYM_URL=https://gym.nikflix.ca` so people can link the two apps, and a dashboard tile and status check. Check each release for OIDC support | <span class="pill plan">Planned</span> | — |
| Optional: single sign-on button for the Jellyfin web player (on top of LDAP) | <span class="pill plan">Planned</span> | — |
| **Forgejo Actions runner: on hold (2026-12-07).** The Forgejo runner cannot start jobs as Kubernetes pods. It supports only Docker, LXC or *host* mode, and its official Kubernetes set-up is a privileged Docker-in-Docker sidecar: a job that breaks out of its container is root on the node (other pods' secrets, the kubelet's credentials), and it would need the cluster's first Kyverno `PolicyException`. Choose by what the runner will run. **Container builds, `container:` or services:** a runner on its own Proxmox VM outside the cluster, with Docker (a break-out reaches only that VM; Terraform and Ansible). **Tests, linting, scripts:** host mode in the cluster, unprivileged, no Docker. Docker-in-Docker in the cluster only on a dedicated worker node with nothing else on it | <span class="pill plan">Planned</span> | [Forgejo runner on Kubernetes](https://code.forgejo.org/forgejo/runner/src/branch/main/examples/kubernetes) |
| Find out why the NAS mergerfs pool dropped out on 2026-12-07 (`Transport endpoint is not connected`; every NAS share failed until the NAS restarted). If it happens again, save the kernel log (`journalctl -k -b`, look for `oom` and `mergerfs`) before you restart | <span class="pill plan">Planned</span> | [Media stack](services/media-stack.md) |
| Delete the unused OMV shared folder `forgejo` (on the pool). Forgejo uses `forgejo-disk` (one disk, `/export/forgejo-disk`): git cannot write through NFS on the mergerfs pool | <span class="pill plan">Planned</span> | — |

## Keep this page current

When you finish an item, delete its row here, mark it done on the page it
links to, and add a line under [Recently finished](#recently-finished)
if it is a large change. When you find new work, add a row in the right
group, with a link to where the details are.
