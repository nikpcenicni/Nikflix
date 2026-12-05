# Media Stack Architecture (target state)

This document describes the application layer on top of
[talos.md](talos.md): the *arr stack and Jellyfin. Like talos.md, this
document is a target-state design. The Talos-side apps (Seerr, Sonarr,
Radarr, Prowlarr, qBittorrent, SABnzbd, Bazarr, and Profilarr) already run
on the development cluster, with interim storage. See
[Media stack settings](../../operations/media-stack.md) for how those apps
are set up today, and the
[argocd README's media stack section](https://github.com/nikpcenicni/Nikflix/blob/main/argocd/README.md#media-stack)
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
| Seerr request router | CronJob that moves pending anime requests in Seerr to the anime instances | Talos | No |
| Profilarr | Configuration management for Sonarr/Radarr custom formats and quality profiles | Talos | No |
| Jellyfin | Media server — transcodes and streams the finished library to clients | **Mac Mini** | No |

[Homepage](https://github.com/nikpcenicni/Nikflix/blob/main/argocd/README.md#homepage) gives every app in this table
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
reached through a second NIC on each VM. That network is retired: the
Proxmox nodes have two NICs, and the 1GbE NIC is reserved for corosync.
See [Networking](../networking.md#storage-traffic-and-the-nas).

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

### Import behavior: move, not hardlink

The Sonarr and Radarr config moves completed downloads into the library,
instead of creating a hardlink to them. A hardlink is cheaper: it only
changes metadata and completes instantly. However, a hardlink
requires `downloads/` and `library/` to sit on the same filesystem.
Moving the file avoids that constraint, at the cost of an actual file
copy across the NAS's own filesystem.

The qBittorrent config stops seeding and removes the torrent once it
meets its seeding goal (ratio or time), instead of seeding indefinitely.
Combined with move-based import, this setting keeps `downloads/` from
accumulating completed torrents that have already moved into the
library. Without this setting, a torrent could keep seeding a file that
no longer needs to exist in `downloads/` at all.

## Anime

Anime has its own Sonarr and Radarr, as the
[TRaSH Guides](https://trash-guides.info/) recommend. Anime releases need
their own release groups, custom formats, naming and absolute episode
numbers, which conflict with the regular profiles. The anime instances
share the NAS mounts and download clients with the main instances, but
use their own library folders and download categories.

Seerr can send a request only to its default server, or to a server the
requester picks. Its override rules cannot change the server. So a
small router moves each pending anime request to the anime server before
an admin approves it. See
[Media stack settings: Request router](../../operations/media-stack.md#request-router).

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
    Note over JS: router moves a pending anime request<br/>to the anime Sonarr/Radarr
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
ingress-nginx and cert-manager setup from
[talos.md](talos.md#core-platform-applications). This covers Seerr,
Sonarr, Radarr, Prowlarr, Bazarr, qBittorrent, and SABnzbd. This app tier
has no separate ingress layer.

The Mac Mini running Jellyfin is not part of the Talos or Proxmox network
design in [proxmox.md](proxmox.md) or [talos.md](talos.md) at all. The
Mac Mini sits on VLAN 10 (Management), alongside the Talos VMs' own
management IP addresses.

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
