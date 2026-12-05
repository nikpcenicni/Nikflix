# Networking and port map

This page is the reference for every network, address, and physical
connection the lab uses. The
[Proxmox cluster architecture](architecture/proxmox.md) page explains
why the network has this design.

## VLANs

| VLAN | Name | Subnet | Gateway | Tagging on node ports | Carries |
|---|---|---|---|---|---|
| 10 | Management | `192.168.10.0/24` | `192.168.10.1` | Native (untagged) on `nic1` | Proxmox GUI/API/SSH, Talos VMs, Kubernetes API and pod traffic, MetalLB service IPs, storage traffic (NFS, Longhorn later), corosync fallback (`link1`) |
| 100 | Corosync | `10.10.100.0/24` | `.1` exists, nodes do not use it | Native (untagged) on `nic0` | Proxmox cluster heartbeat (`link0`) only |
| 50 | Legacy NAS | `192.168.50.0/24` | - | - | Interim OpenMediaVault NAS that serves the media NFS shares |
| 80 | Storage (retired) | `192.168.80.0/24` | - | Not on any node port | Nothing. The nodes no longer have a storage NIC. Delete the network in UniFi when nothing else uses it |

!!! warning "Native VLANs, not tagged trunks"
    Every node-facing switch port sends and expects **untagged** frames.
    Set each port's native VLAN in UniFi. Do not configure `nic0.100` or
    `nic1.10` sub-interfaces on the node; tagged sub-interfaces come up but
    pass no traffic. Confirm with `tcpdump -e -i nic0` before you change
    this.

Turn off DHCP for the reserved node and VM addresses on every subnet
above, or reserve them outside the DHCP range.

### Why two networks per node

Each node has two NICs, and each port carries one native VLAN. So the
cluster uses two networks:

- **Corosync (VLAN 100) on the 1GbE NIC.** Corosync needs low and steady
  latency, not bandwidth. A dedicated link with no other traffic gives it
  that. If the link fails, corosync falls back to `link1` on VLAN 10.
- **Everything else (VLAN 10) on the 2.5GbE NIC.** VM, Kubernetes, and
  storage traffic need bandwidth, and share this link.

An earlier design had a third NIC per node for a storage network on
VLAN 80. See [Proxmox cluster architecture](architecture/proxmox.md#per-node-network-layout).

### Storage traffic and the NAS

| Storage | Network | Path from the nodes |
|---|---|---|
| Interim NAS (OpenMediaVault, `192.168.50.105`) | VLAN 50 | Routed through the Cloud Gateway Fiber |
| Target NAS (Minisforum MS-03, [Rack 2](../hardware/rack-2-nas.md)) | VLAN 10 (planned) | Same subnet as the nodes, through the core switch. No routing |
| Longhorn replication (not deployed) | VLAN 10 | Node to node on Flex B |

Put the target NAS on VLAN 10. Then NFS traffic stays on the switches
and does not pass the gateway's routing or its Intrusion Prevention
System (IPS). The IPS once blocked NFS from one node to the interim NAS
on VLAN 50.

## IP address plan

### Proxmox nodes

| Node | Location | Management (VLAN 10, `nic1` / `vmbr0`) | Corosync (VLAN 100, `nic0`) | Status |
|---|---|---|---|---|
| helium | Rack 1, U9 | `192.168.10.10` | `10.10.100.10` | Active, cluster founder |
| neon | Rack 1, U10 | `192.168.10.20` | `10.10.100.20` | Active |
| argon | Rack 1, U11 | `192.168.10.30` | `10.10.100.30` | Active |
| krypton | TBD | `192.168.10.40` | `10.10.100.40` | Planned |
| xenon | TBD | `192.168.10.50` | `10.10.100.50` | Planned |
| radon | TBD | `192.168.10.60` | `10.10.100.60` | Planned |

### Talos VMs (development cluster)

Each VM has one NIC, on `vmbr0` (VLAN 10).

| VM | VM ID | Host | Role | Management IP |
|---|---|---|---|---|
| talos-dev-cp-helium | 201 | helium | control plane | `192.168.10.121` |
| talos-dev-worker-helium | 202 | helium | worker | `192.168.10.122` |
| talos-dev-cp-neon | 203 | neon | control plane | `192.168.10.123` |
| talos-dev-worker-neon | 204 | neon | worker | `192.168.10.124` |
| talos-dev-cp-argon | 205 | argon | control plane | `192.168.10.125` |
| talos-dev-worker-argon | 206 | argon | worker | `192.168.10.126` |

The production design reserves `192.168.10.101`-`.106`. See
[Talos and Kubernetes](architecture/talos.md#cluster-topology).

### Cluster and service addresses

| Address | What it is | Set in |
|---|---|---|
| `192.168.10.160:6443` | Kubernetes API endpoint for `dev-noble` | `talosctl gen config`, `argocd/dev/values/cilium-values.yaml` |
| `192.168.10.240`-`.245` | MetalLB pool for `LoadBalancer` services | `argocd/dev/manifests/metallb-pool/` |
| `192.168.10.240` | Traefik ingress (every `*.lab.pcenicni.dev` host) | First address MetalLB assigns |
| `192.168.10.244` | WireGuard VPN (`wg.lab.pcenicni.dev`) | `argocd/dev/values/wireguard-values.yaml` |
| `192.168.10.245` | Bambuddy virtual printer | `argocd/dev/values/bambuddy-values.yaml` |

### Other devices the cluster depends on

| Device | Address | Why it matters |
|---|---|---|
| Pi-hole (primary) | `192.168.1.127` | LAN DNS. Holds the `*.lab.pcenicni.dev` → `192.168.10.240` wildcard |
| Interim NAS (OpenMediaVault) | `192.168.50.105` | NFS exports `/export/media`, `/export/torrents`, `/export/usenet` for the media stack |
| Mac Mini M4 ([Rack 2](../hardware/rack-2-nas.md)) | DHCP / reserved in UniFi | Runs Jellyfin outside the cluster. 10GbE to core switch port 1 |
| Minisforum MS-03 ([Rack 2](../hardware/rack-2-nas.md)) | TBD (VLAN 10 planned) | Target NAS: 24-bay SAS shelves through an LSI 9400-16e HBA |

## Physical port map

Each Proxmox node has two NICs. Each NIC goes to its own network on its
own switch. Both switches are in [Rack 1](../hardware/rack-1-compute.md).

```mermaid
graph TB
    GW["UniFi Cloud Gateway Fiber<br/>router"]
    Core["UniFi Switch Pro XG 8 PoE<br/>core switch · Rack 1, U1"]
    FA["Flex A · Rack 1, U6<br/>native VLAN 100 (corosync)"]
    FB["Flex B · Rack 1, U8<br/>native VLAN 10 (management)"]
    GW <-->|"fiber trunk · 10G"| Core
    Core <-->|"10G uplink · port 5"| FA
    Core <-->|"10G uplink · port 4"| FB
    subgraph nodes["helium · neon · argon (Rack 1, U9–U11)"]
        N0["nic0 · 1GbE onboard"]
        N1["nic1 · 2.5GbE M.2 → vmbr0"]
    end
    N0 ---|"ports 1–3"| FA
    N1 ---|"ports 1–3"| FB
```

### Per-node cabling

Port N on Flex A and Flex B goes to the node in Rack 1 U(N + 8). The
cables pass through Patch panel B (U7).

| Node | NIC | Hardware | Connects to | Native VLAN | Address |
|---|---|---|---|---|---|
| helium | `nic0` | 1GbE onboard | Flex A port 1 (Panel B #1) | 100 | `10.10.100.10` |
| helium | `nic1` (`vmbr0`) | 2.5GbE M.2 adapter | Flex B port 1 (Panel B #9) | 10 | `192.168.10.10` |
| neon | `nic0` | 1GbE onboard | Flex A port 2 (Panel B #2) | 100 | `10.10.100.20` |
| neon | `nic1` (`vmbr0`) | 2.5GbE M.2 adapter | Flex B port 2 (Panel B #10) | 10 | `192.168.10.20` |
| argon | `nic0` | 1GbE onboard | Flex A port 3 (Panel B #3) | 100 | `10.10.100.30` |
| argon | `nic1` (`vmbr0`) | 2.5GbE M.2 adapter | Flex B port 3 (Panel B #11) | 10 | `192.168.10.30` |

### Per-switch port assignments

The cabling of every switch port is on the rack pages:
[Rack 1 - Compute](../hardware/rack-1-compute.md) and
[Rack 2 - NAS](../hardware/rack-2-nas.md). The native VLAN of every port
is in the [Port and VLAN map](port-map.md). Update the rack page when a
cable moves.

When you add `krypton`, `xenon`, or `radon`, cable them the same way:
`nic0` to a Flex A port (VLAN 100), `nic1` to the same port number on
Flex B (VLAN 10).

## DNS

| Who asks | Resolver | How `*.lab.pcenicni.dev` resolves |
|---|---|---|
| LAN clients | Pi-hole `192.168.1.127` | dnsmasq wildcard `address=/.lab.pcenicni.dev/192.168.10.240`. Exact local records win over the wildcard |
| Pods | CoreDNS | `argocd/dev/manifests/coredns/` points selected hosts straight at Traefik |
| kube-apiserver (host network) | Node resolver | `StaticHostConfig` in each `cp-*.yaml` patch maps `auth.lab.pcenicni.dev` → `192.168.10.240` |

TLS certificates come from Let's Encrypt through a Cloudflare DNS-01
challenge on the `pcenicni.dev` zone, so no inbound port forward is
needed for certificates.

## Inbound from the internet

Every web app is LAN-only. The only service built for outside access is
WireGuard (UDP `51820` on `192.168.10.244`). To use it from outside,
forward WAN UDP 51820 to `192.168.10.244:51820` on the gateway.

!!! note "Change for your lab"
    Replace the subnets, node IPs, MetalLB range, the Pi-hole wildcard,
    and the domain. Search the repository with
    `grep -rn '192.168.10\|lab.pcenicni.dev' ansible development argocd`.
