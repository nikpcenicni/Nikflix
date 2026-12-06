# Media Stack Architecture (target state)

This document describes the application layer on top of
[talos.md](talos.md): the *arr stack and Jellyfin. Like talos.md, this
document is a target-state design. The Talos-side apps (Seerr, Sonarr,
Radarr and Bazarr with their anime instances, Prowlarr, qBittorrent,
SABnzbd, Profilarr, Maintainerr, Tracearr and Rewindarr) already run on
the development cluster, with interim storage (`local-path` for config,
the OpenMediaVault NAS on VLAN 50 for media). See
[Media stack settings](../../services/media-stack.md) for how those apps
are set up today, and the
[Media stack deployment](../../services/media-stack-deployment.md)
for what runs today and how it differs from this design.

One component runs outside the Talos cluster's scope. Jellyfin runs on a
Mac Mini, not as a Talos workload. Hardware-accelerated transcoding,
Quick Sync on Intel or VideoToolbox on Apple Silicon, is straightforward
on bare metal. Running Jellyfin on Talos would otherwise mean Graphics
Processing Unit (GPU) passthrough into a VM. Everything else — the *arr
stack, both download clients, subtitle automation, and the request
portal — runs as regular Kubernetes workloads on Talos. The same ArgoCD
instance described in
[talos.md's Core platform applications](talos.md#core-platform-applications)
manages these workloads through GitOps.

## Components

| App | Purpose | Runs on | VPN |
|-----|---------|---------|-----|
| Seerr | User-facing request portal — approved requests get forwarded to Sonarr/Radarr | Talos | No |
| Sonarr | TV automation — tracks wanted episodes, searches indexers, sends grabs to a downloader, imports finished files | Talos | No |
| Radarr | Same as Sonarr, for movies | Talos | No |
| Sonarr (anime), Radarr (anime) | Separate instances for anime series and anime movies, with their own library folders, naming and profiles | Talos | No |
| Prowlarr | Indexer manager — one place to configure trackers/indexers, pushed out to Sonarr, Radarr, and the downloaders | Talos | No |
| qBittorrent | Torrent download client | Talos | **Yes** — routed through a VPN sidecar (e.g. gluetun) using **PIA** |
| SABnzbd | Usenet download client | Talos | No — provider-based, not peer-to-peer, no swarm IP exposure |
| Bazarr | Subtitle automation — watches the Sonarr/Radarr libraries, fetches matching subtitles. A second Bazarr serves the anime instances, because one Bazarr connects to only one Sonarr and one Radarr | Talos | No |
| Maintainerr | Rule-based library cleanup from Jellyfin watch data, Seerr requests and Sonarr/Radarr | Talos | No |
| Request approval (n8n) | Workflow that puts each pending Seerr request on the correct Sonarr/Radarr (anime or not) and approves it | Talos | No |
| Profilarr | Configuration management for Sonarr/Radarr custom formats and quality profiles | Talos | No |
| Tracearr | Playback monitoring for Jellyfin (streams, history). Admins only | Talos | No |
| Rewindarr | Each user's watch statistics and yearly Rewind, from Tracearr's data | Talos | No |
| Jellyfin | Media server — transcodes and streams the finished library to clients | **Mac Mini** | No |

[Homepage](../../services/homepage.md) gives every app in this table
its own status tile, alongside the rest of the cluster's admin tools - it
is a cluster-wide dashboard, not a media-stack component, so it isn't
covered further here.

Only qBittorrent needs a Virtual Private Network (VPN). Torrent swarms
expose each participant's IP address to every peer; Usenet does not
expose IP addresses this way. Routing only that one client's egress
through a VPN sidecar, rather than a cluster-wide VPN, keeps the
networking for every other component simple.

Each *arr app's config, its SQLite databases and settings, is small and
stateful. This config must survive pod rescheduling. A Longhorn
Persistent Volume Claim (PVC) per app backs this config, the same
mechanism [talos.md's platform apps](talos.md#core-platform-applications)
use. The media library itself is bulk storage. The library lives
elsewhere, not on Longhorn — see [Storage](#storage-shared-nas-library)
below.

## Storage: shared NAS library

The media library is what Jellyfin serves, and what Sonarr and Radarr
import files into. This library lives on the Network Attached Storage
(NAS). Both sides mount the library: the *arr stack's Talos worker VMs,
and the Mac Mini running Jellyfin. Each side mounts the library over a
different protocol, both on VLAN 10:

- **Network File System (NFS), for the Talos side (Linux).** The *arr
  stack pods run on Talos worker VMs. Each VM has one NIC, on VLAN 10
  (`vmbr0` on the node's 2.5GbE `nic1`). The NFS mount uses that NIC.
- **Server Message Block (SMB), for the Mac Mini.** The design chose SMB
  over NFS specifically because of past reliability issues with macOS's
  NFS client.

The target NAS is the Minisforum MS-03 in
[Rack 2](../../hardware/rack-2-nas.md). It sits on VLAN 10, the same
subnet as the Talos VMs and the Mac Mini, so NFS and SMB traffic stays on
the switches and does not pass through the gateway. Both sides share one
library; neither side holds a copy. Each side has only a different mount
path into the same library.

An earlier design put the NAS on a separate storage network (VLAN 80),
reached through a second NIC on each VM. That network is deleted. The
storage network that replaced it (VLAN 110) connects only the Proxmox
hosts today. See [Networking](../networking.md#storage-traffic-and-the-nas).

```mermaid
graph TB
    NAS["Target NAS · MS-03<br/>VLAN 10"]
    NAS -->|SMB| MacMini["Mac Mini (Jellyfin)<br/>VLAN 10"]
    NAS -->|NFS| Workers["Talos worker VMs<br/>*arr stack pods<br/>VLAN 10"]
```

```mermaid
graph LR
    subgraph NAS["NAS"]
        Downloads[("downloads/<br/>in-progress + completed")]
        Library[("media library/<br/>tv, movies")]
    end

    subgraph Talos["Talos cluster (workers)"]
        QBT["qBittorrent"]
        SAB["SABnzbd"]
        Sonarr["Sonarr / Radarr"]
        Bazarr["Bazarr"]
    end

    subgraph MacMini["Mac Mini"]
        Jellyfin["Jellyfin"]
    end

    QBT -->|"writes (NFS)"| Downloads
    SAB -->|"writes (NFS)"| Downloads
    Sonarr -->|"imports/renames/moves (NFS)"| Downloads
    Sonarr -->|"into (NFS)"| Library
    Bazarr -->|"subtitle files (NFS)"| Library
    Jellyfin -->|"reads (SMB)"| Library
```

This library uses the same NAS already used for Longhorn's S3 backup
target in [talos.md](talos.md#backup). The media library is a second,
unrelated share on the NAS: it holds bulk media files, not Longhorn
snapshots.

### Import behavior: copy, not hardlink

Sonarr and Radarr copy completed downloads into the library, instead of
creating a hardlink to them. A hardlink is cheaper: it only changes
metadata and completes instantly. However, a hardlink requires the
downloads and the library to be on the same filesystem export. The
downloads and the library are separate NFS exports on purpose, so the
import is a full copy.

qBittorrent stops each torrent when it completes (share ratio limit
`0`), and Sonarr or Radarr removes the download after the import. The
download folders thus hold only downloads in progress or waiting for
import. See
[Media stack settings: Copies, not hardlinks](../../services/media-stack.md#copies-not-hardlinks).

## Anime

Anime has its own Sonarr and Radarr, as the
[TRaSH Guides](https://trash-guides.info/) recommend. Anime releases need
their own release groups, custom formats, naming and absolute episode
numbers, which conflict with the regular profiles. The anime instances
share the NAS mounts and download clients with the main instances, but
use their own library folders and download categories.

Seerr can send a request only to its default server, or to a server the
requester picks. Its override rules cannot change the server. So an n8n
workflow moves each pending request to the correct server and approves
it. See
[Media stack settings: Request approval](../../services/media-stack.md#request-approval).

## Request → playback flow

```mermaid
sequenceDiagram
    participant U as User
    participant JS as Seerr
    participant Ar as Sonarr / Radarr
    participant Pr as Prowlarr
    participant DL as qBittorrent (VPN) / SABnzbd
    participant NAS as NAS
    participant JF as Jellyfin

    U->>JS: request a movie/show
    Note over JS: n8n puts each pending request on the correct<br/>Sonarr/Radarr (anime or not) and approves it
    JS->>Ar: forward approved request
    Ar->>Pr: search indexers
    Pr-->>Ar: results
    Ar->>DL: send grab
    DL->>NAS: write to downloads/
    Ar->>NAS: detect completion, move + rename into library/
    NAS-->>JF: new file visible over SMB
    JF-->>U: available to stream
```

Bazarr does not appear in this sequence directly. Bazarr runs on its own
schedule. It watches the library for content that is missing subtitles,
instead of reacting to each import.

## Networking

Ingress into the *arr stack's web User Interfaces (UIs) reuses the same
Traefik and cert-manager setup as every other app (see
[talos.md](talos.md#core-platform-applications)). This covers every app in
[Components](#components) except Jellyfin. This app tier has no separate
ingress layer.

The Mac Mini running Jellyfin is not part of the Talos or Proxmox network
design in [proxmox.md](proxmox.md) or [talos.md](talos.md) at all. In the
target design, the Mac Mini sits on VLAN 10 (Management), alongside the
Talos VMs' own management IP addresses. Today it is on VLAN 50
(`192.168.50.155`), like the interim NAS.

**Remote access.** Jellyfin is public at `nikflix.ca`. The Mac Mini stays
on VLAN 10. A reverse proxy in the DMZ (VLAN 60) takes the internet
traffic, and one firewall rule lets that proxy reach only the Mac Mini's
Jellyfin port. Jellyfin handles its own login, so its client apps keep
working. See
[Networking: Inbound from the internet](../networking.md#inbound-from-the-internet).

The *arr stack's NFS traffic also runs over VLAN 10. See
[Storage](#storage-shared-nas-library) above.

## Open questions

This document has no outstanding open questions. The VPN provider (PIA)
and the NAS protocols (NFS for Talos, SMB for the Mac Mini) are settled
above. The network placement for each component, and the import and
seeding behavior, are also settled above.
