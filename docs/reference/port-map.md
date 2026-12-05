---
title: Port and VLAN map
description: VLANs, addressing, and the native VLAN on each switch port. Cabling lives on the rack pages.
---

# Port and VLAN map

<p class="lead">The VLAN plan and the native VLAN on each switch port.</p>

The physical cabling (which cable goes to which port) is on the rack
pages: [Rack 1 - Compute](../hardware/rack-1-compute.md) and
[Rack 2 - NAS](../hardware/rack-2-nas.md). When a cable moves, change the
rack page first, then this page.

## How to use this page

- **Cabling** comes from the rack pages. Do not record a port here that
  the rack page does not show.
- **`TBD`** means the repo does not know the value. Read it from the UniFi
  console (*Devices → switch → Ports*). List every gap with
  `grep -n TBD docs/reference/port-map.md`.
- **Verified:** `no` until you check the port in UniFi and the link is up,
  then `yes`. Use `mismatch` if the port is cabled differently from the
  rack page.
- **Native VLAN** is the untagged VLAN on the port. Every Proxmox node port
  must be native, not tagged (see [why](../faq.md)).
- Add a line to the [change log](#change-log) each time you change this page.

## VLAN plan

Two VLANs carry the Proxmox cluster: 100 for corosync and 10 for
everything else. VLAN 80 (storage) is retired, because each node now has
two NICs, not three. The other VLANs hold infrastructure, household
clients, and servers. These are the names and IDs in UniFi today, with
the planned changes.

| VLAN | UniFi name | Subnet | Gateway | DHCP | On node ports | Carries | Status |
|---|---|---|---|---|---|---|---|
| 1 | Default | `192.168.1.0/24` | `.1` | On, pool `.100`-`.254` | - | UniFi devices, Pi-hole `192.168.1.127`, U7 Lite (native) | Exists |
| 10 | Management | `192.168.10.0/24` | `192.168.10.1` | On; reserve `.10`-`.70`, `.101`-`.126`, `.160`, `.240`-`.245` | Native on `nic1` (2.5GbE, Flex B) | Proxmox GUI/API/SSH, Talos VMs, K8s API and pod traffic, MetalLB, storage traffic, corosync fallback (`link1`) | Exists |
| 20 | Primary | `192.168.20.0/24` | `.1` | On, pool `.100`-`.254` | - | Household devices. Tagged on the U7 Lite port | Exists |
| 30 | IoT | `192.168.30.0/24` | `.1` | On, pool `.100`-`.254` | - | Smart-home devices. Tagged on the U7 Lite port | Planned (move from 40) |
| 40 | Guest | `192.168.40.0/24` | `.1` | On, pool `.100`-`.254` | - | Visitor Wi-Fi, internet only. Tagged on the U7 Lite port | Planned (IoT today) |
| 50 | Internal | `192.168.50.0/24` | TBD | TBD | - | Interim OMV NAS `192.168.50.105` | Exists |
| 60 | DMZ | `192.168.60.0/24` | TBD | TBD | - | Internet-facing services | Exists |
| 80 | Storage | `192.168.80.0/24` | `.1` (nodes do not use it) | Off | None (was `nic2`) | Nothing | Delete |
| 100 | corosync | `10.10.100.0/24` | `.1` (nodes do not use it) | Off | Native on `nic0` (1GbE, Flex A) | Proxmox cluster heartbeat (`link0`) only | Exists |

The order and the migration are in
[Networking: VLAN layout](networking.md#vlan-layout).

## Device inventory

| Device | Model | Role | Mgmt IP | Location | Source |
|---|---|---|---|---|---|
| Switch Pro XG 8 PoE | UniFi USW-Pro-XG-8-PoE | Core switch | TBD | Rack 1, U1 | Rack 1 |
| Flex 2.5GbE PoE | UniFi USW-Flex-2.5G-8-PoE | Raspberry Pi switch | TBD | Rack 1, U3 | Rack 1 |
| Flex A | UniFi USW-Flex-2.5G-8 | Corosync switch: node `nic0` 1GbE (VLAN 100) | TBD | Rack 1, U6 | Rack 1 |
| Flex B | UniFi USW-Flex-2.5G-8 | Management switch: node `nic1` 2.5GbE (VLAN 10) | TBD | Rack 1, U8 | Rack 1 |
| helium | HP EliteDesk 800 Mini | Proxmox node 1 (founder) | `192.168.10.10` | Rack 1, U9 | Ansible inventory, Rack 1 |
| neon | HP EliteDesk 800 Mini | Proxmox node | `192.168.10.20` | Rack 1, U10 | Ansible inventory, Rack 1 |
| argon | HP EliteDesk 800 Mini | Proxmox node | `192.168.10.30` | Rack 1, U11 | Ansible inventory, Rack 1 |
| krypton, xenon, radon, oganesson | HP EliteDesk 800 Mini | Planned Proxmox nodes | `192.168.10.40`, `.50`, `.60`, `.70` | Rack 1, U12–U15 | Rack 1, proxmox.md |
| Raspberry Pi × 8 | TBD | TBD (Pi-holes and Home Assistant may be among them) | TBD | Rack 1, U4–U5 | Rack 1 |
| Mac Mini | Mac Mini M4 | Jellyfin, public as `nikflix.ca` | VLAN 10, TBD | Rack 2, U1–U2 | Rack 2, media-stack.md |
| DMZ reverse proxy | Raspberry Pi (TBD which) | Public entry point for web services | `192.168.60.10` (planned) | Rack 1, U4–U5 | networking.md |
| MS-03 | Minisforum MS-03 + LSI 9400-16e | Storage host for the 24-bay SAS shelves | TBD | Rack 2, U3–U4 | Rack 2 |
| NAS 1, NAS 2 | TBD | 10GbE storage on core ports 2 and 3 | TBD | TBD | Rack 1 |
| NAS (OMV, interim) | TBD | NFS for the media stack | `192.168.50.105` | TBD | argocd README |
| Cloud Gateway Fiber | UniFi Cloud Gateway Fiber | Router, WAN | TBD | TBD (rack 3?) | proxmox.md |
| Pi-hole (primary) | TBD | LAN DNS and lab wildcard | `192.168.1.127` | TBD | argocd README |
| Pi-hole 02, 03 | TBD | Secondary DNS | TBD | TBD | June README |
| Home Assistant | TBD | Home automation | TBD | TBD | June README |
| U7 Lite | UniFi U7 Lite | Wi-Fi access point | TBD | TBD | June README |
| Flex Mini | UniFi Switch Flex Mini | 1GbE edge switch | TBD | Not in Rack 1 or 2 | June README |

## Proxmox node NICs

Each node has two NICs. Each NIC carries one network, native (untagged),
because tagged sub-interfaces did not pass traffic (see
[why](../faq.md)). Thus, the storage network joins the management network.

| NIC | Hardware | Switch | Native VLAN | Network | Carries |
|---|---|---|---|---|---|
| `nic0` | 1GbE onboard | Flex A (Rack 1, U6) | 100 | Corosync | Corosync `link0` only |
| `nic1` / `vmbr0` | 2.5GbE M.2 adapter | Flex B (Rack 1, U8) | 10 | Management | Proxmox GUI/API/SSH, Talos VMs, Kubernetes, MetalLB, storage traffic, corosync `link1` fallback |

**Why this split:**

- Corosync needs low and steady latency, not bandwidth. A dedicated 1GbE
  link with no other traffic gives it that. If the link fails, corosync
  falls back to `link1` on VLAN 10.
- VM, Kubernetes, and storage traffic need bandwidth. They share the
  2.5GbE link.
- No workload uses VLAN 80 today. Longhorn is not deployed, and the NAS is
  on VLAN 50 through the gateway. When Longhorn arrives, its replication
  shares the 2.5GbE link with VM traffic.

### Per-node NICs

Port N on Flex A and Flex B goes to the node in U(N + 8). The IPs come
from `ansible/inventory/`.

| Node | Slot | NIC | Hardware | Switch | Port | Panel B | Native VLAN | IP | Verified |
|---|---|---|---|---|---|---|---|---|---|
| helium | U9 | `nic0` | 1GbE onboard | Flex A | 1 | #1 | 100 | `10.10.100.10` | no |
| helium | U9 | `nic1` / `vmbr0` | 2.5GbE M.2 (A+E) | Flex B | 1 | #9 | 10 | `192.168.10.10` | no |
| neon | U10 | `nic0` | 1GbE onboard | Flex A | 2 | #2 | 100 | `10.10.100.20` | no |
| neon | U10 | `nic1` / `vmbr0` | 2.5GbE M.2 (A+E) | Flex B | 2 | #10 | 10 | `192.168.10.20` | no |
| argon | U11 | `nic0` | 1GbE onboard | Flex A | 3 | #3 | 100 | `10.10.100.30` | no |
| argon | U11 | `nic1` / `vmbr0` | 2.5GbE M.2 (A+E) | Flex B | 3 | #11 | 10 | `192.168.10.30` | no |

EliteDesks U12 to U15 are the planned nodes `krypton`, `xenon`, `radon`,
and `oganesson`. They use the same layout on Flex A and Flex B ports 4 to
7, and get `.40`, `.50`, `.60`, and `.70` in each subnet. To read a node's NICs, run
`ip -br link` and `ethtool -i <nic>` on the node, or
`cat /usr/local/lib/systemd/network/50-pmx-nic*.link`.

### Retired addresses

These addresses were on `nic2` (VLAN 80) and on the planned storage NIC of
each Talos VM. Ansible and Terraform no longer configure them. Free them
in UniFi.

| Use | Addresses |
|---|---|
| Node storage IPs (`pve_storage_ip`) | `192.168.80.10`, `.20`, `.30` |
| Talos VM storage IPs (`development/terraform/locals.tf`) | `192.168.80.121`-`.126` |
| helium `nic2` MAC (`pve_nic2_mac_override`) | `00:e0:4c:68:01:59` (old USB NIC) |

## Per-switch port tables

One table per switch, one row per cabled port. The ports and speeds come
from the rack pages. Fill in the VLANs from UniFi, then set **Verified**.

### Switch Pro XG 8 PoE (Rack 1, U1)

| Port | Connected device | Native VLAN | Tagged VLANs | Speed | Verified |
|---|---|---|---|---|---|
| 1 | Mac Mini M4 (Rack 2) | TBD | TBD | 10G | no |
| 2 | NAS 1 | TBD | TBD | 10G | no |
| 3 | NAS 2 | TBD | TBD | 10G | no |
| 4 | Flex B (10G uplink) | TBD | all | 10G | no |
| 5 | Flex A (10G uplink) | TBD | all | 10G | no |
| SFP+ 9 | Flex 2.5GbE PoE (SFP+ uplink) | TBD | all | 10G | no |
| SFP+ 10 | Fiber trunk (far end TBD, likely Cloud Gateway Fiber) | TBD | all | 10G | no |

Ports 6 to 8 go to Panel A with no device behind them.

### Flex A (Rack 1, U6) - corosync, VLAN 100

| Port | Connected device | Native VLAN | Tagged VLANs | Speed | Verified |
|---|---|---|---|---|---|
| 1 | helium, `nic0` 1GbE | 100 | none | 1G | no |
| 2 | neon, `nic0` 1GbE | 100 | none | 1G | no |
| 3 | argon, `nic0` 1GbE | 100 | none | 1G | no |
| 4–7 | krypton, xenon, radon, oganesson (U12–U15), `nic0` 1GbE | 100 | none | 1G | no |
| 10G uplink | Core switch port 5 | TBD | all | 10G | no |

### Flex B (Rack 1, U8) - management, VLAN 10

| Port | Connected device | Native VLAN | Tagged VLANs | Speed | Verified |
|---|---|---|---|---|---|
| 1 | helium, `nic1` 2.5GbE | 10 | none | 2.5G | no |
| 2 | neon, `nic1` 2.5GbE | 10 | none | 2.5G | no |
| 3 | argon, `nic1` 2.5GbE | 10 | none | 2.5G | no |
| 4–7 | krypton, xenon, radon, oganesson (U12–U15), `nic1` 2.5GbE | 10 | none | 2.5G | no |
| 10G uplink | Core switch port 4 | TBD | all | 10G | no |

### Flex 2.5GbE PoE (Rack 1, U3)

| Port | Connected device | Native VLAN | Tagged VLANs | Speed | Verified |
|---|---|---|---|---|---|
| 1–8 | Raspberry Pi 1–8. One of them is the DMZ reverse proxy (native VLAN 60) | TBD | TBD | 1G | no |
| SFP+ uplink | Core switch SFP+ 9 | TBD | all | 10G | no |

### Cloud Gateway Fiber

Not in Rack 1 or Rack 2.

| Port | Connected device | Native VLAN | Tagged VLANs | Speed | Verified |
|---|---|---|---|---|---|
| WAN | ISP | - | - | TBD | no |
| TBD | Fiber trunk from core switch SFP+ 10 (likely) | TBD | all | 10G | no |

## Legacy map

The README port table from 2026-06-28 is reconciled against the rack
pages. These rows changed or are gone:

- **Switch Pro XG 8 PoE:** the Mac Mini moved from port 3 to port 1. The
  NAS links moved from ports 1–2 to ports 2–3 (NAS 1 and NAS 2). The Flex
  switches moved from ports 7–8 to ports 4–5 (Flex B and Flex A) and SFP+
  9 (Flex PoE). Port 10 now goes to the fiber trunk.
- **Flex 2.5GbE PoE:** ports 1–8 now go to eight Raspberry Pis. The Flex
  Mini on port 8 is gone from this switch. The uplink is now SFP+ to core
  SFP+ 9.
- **Flex 2.5GbE (Talos-01 to Talos-04 rows):** replaced by Flex A and
  Flex B, which carry the EliteDesk NICs.
- **Flex Mini (Talos onboard rows):** the nodes no longer use it.
- **Cloud Gateway Fiber ports 6–7 to core ports 9–10:** replaced by one
  fiber trunk from core SFP+ 10.

These rows are not in Rack 1 or Rack 2. Confirm them when you document
Rack 3, then delete this section.

| Switch | Port | Connected device (June) | Still true? | Now |
|---|---|---|---|---|
| Cloud Gateway Fiber | 1 | NAS 2.5GbE (port 1) | ? | |
| Cloud Gateway Fiber | 2 | NAS 2.5GbE (port 2) | ? | |
| Cloud Gateway Fiber | 4 | U7 Lite | ? | |
| Cloud Gateway Fiber | 5 | WAN | ? | |
| Flex Mini | 5 | Flex 2.5GbE PoE (port 8) | ? | |

## Open items

- [x] **Migrate the code to two NICs.** Ansible, Terraform, and the docs
      now describe two NICs per node.
- [x] **Roll out on the nodes.** Done 2026-12-05 on helium, neon and
      argon: the old `nic2` storage config and naming rule are removed,
      `nic2` is down with no address, and both corosync links are
      connected on every node. `nic0` and `nic1` already had the right
      names.
- [x] Delete VLAN 80 in UniFi (gone by the 2026-12-05 scan).
- [x] Native VLANs, from the UniFi scan (2026-12-05): the `nic0` ports
      are on the **Cloud Gateway Fiber** ports 1-3 (native corosync, tagged
      Block All), the `nic1` ports on Flex `…:84:20` ports 1-3 (native
      Management). The `nic2` ports (USB adapters, kept) are on Flex
      `…:b8:da` ports 1-3. See
      [Set the corosync switch ports](networking.md#set-the-corosync-switch-ports).
- [ ] Fix the other gaps from the UniFi scan, including the **LDAPS
      internet forward that Jellyfin uses**. See
      [Known issues](networking.md#known-issues-unifi-scan-2026-12-05).
- [x] Record the MACs of `nic0` and `nic1` on each node (2026-12-05):

      | Node | `nic0` (1GbE, RTL8111) | `nic1` (2.5GbE, RTL8125) |
      |---|---|---|
      | helium | `e8:d8:d1:4c:16:32` | `00:e0:4c:68:14:73` |
      | neon | `e8:d8:d1:40:3f:0e` | `00:e0:4c:68:19:f7` |
      | argon | `04:0e:3c:9b:ab:a8` | `00:e0:4c:68:14:87` |
- [ ] **helium RAM does not match.** The live node reports 15.5 GiB. Rack
      1 lists U9 with one 8 GB module. Correct the rack page.
- [ ] Record the native VLAN of the uplink ports and the other switches.
- [ ] Identify NAS 1 and NAS 2, and the interim OMV NAS location.
- [ ] Record the Raspberry Pi roles. Confirm whether the Pi-holes and Home
      Assistant run on them.
- [ ] Fill in the VLAN 50 and VLAN 60 gateways and DHCP.
- [ ] Follow the [VLAN migration](networking.md#migration-from-todays-unifi-setup):
      IoT from 40 to 30, Guest on 40, delete Storage (80), household
      devices off VLAN 1, then the firewall rules.
- [ ] Record the U7 Lite switch port (native VLAN 1, tagged 20, 30, 40).
- [ ] **Delete the Pangolin `*.pcenicni.dev` wildcard CNAME** in
      Cloudflare. Pangolin is removed, and a dangling wildcard allows a
      subdomain takeover.
- [ ] **Publish Jellyfin at `nikflix.ca`** (see
      [Inbound from the internet](networking.md#inbound-from-the-internet)):
      pick the proxy Pi and set its Flex PoE port to native VLAN 60;
      reserve a fixed VLAN 10 address for the Mac Mini; install Caddy;
      forward WAN TCP 443 to `192.168.60.10`; add the firewall rule
      `192.168.60.10` → Mac Mini `8096`; add the `nikflix.ca` DNS records.

## Change log

| Date | Change |
|---|---|
| 2026-11-21 | Page created from the repo and the June 2026 README map |
| 2026-12-04 | Reconciled with the rack pages. Cabling now lives on the rack pages. helium, neon, and argon are Rack 1 U9–U11. Legacy map reduced to rows outside Racks 1 and 2 |
| 2026-12-05 | Two NICs per node: `nic0` 1GbE on Flex A for corosync (VLAN 100), `nic1` 2.5GbE on Flex B for everything else (VLAN 10). VLAN 80 retired |
| 2026-12-05 | Ansible, Terraform, and the network docs moved to two NICs. VLAN 80 retired in code |
| 2026-12-05 | Added planned client VLANs 20 (Wi-Fi), 30 (IoT), and 40 (Guest). Planned nodes krypton, xenon, radon, oganesson mapped to Rack 1 U12–U15 |
| 2026-12-05 | VLAN plan matched to the real UniFi networks (Default 1, Management 10, Primary 20, IOT 40, Internal 50, DMZ 60, Storage 80, corosync 100). Logical layout: IoT moves to 30, Guest added on 40, Storage deleted |
| 2026-12-05 | Public ingress: DMZ reverse proxy `192.168.60.10` (planned), Jellyfin published as `nikflix.ca` |
| 2026-12-05 | Pangolin removed. The DMZ reverse proxy replaces it. Delete its wildcard record |
| 2026-12-05 | `nic2` retired on all three nodes (config removed, link down). Only VLAN 80's UniFi deletion is left |
| 2026-12-05 | `nic2` kept after all (USB adapters, pinned by MAC). LLDP and a UniFi scan found the real ports: `nic0` on the gateway ports 1-3, `nic1` and `nic2` on two Flex switches. Talos VM reservations added, VLAN 10 DHCP pool `.130`-`.159`, AMP forward removed. Remaining gaps, including the LDAPS forward, in [Known issues](networking.md#known-issues-unifi-scan-2026-12-05) |
