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

Three VLANs carry the Proxmox cluster. The others hold devices the cluster
depends on.

| VLAN | Name | Subnet | Gateway | DHCP | On node ports | Carries |
|---|---|---|---|---|---|---|
| 10 | Management | `192.168.10.0/24` | `192.168.10.1` | On; reserve `.10`-`.60`, `.101`-`.126`, `.160`, `.240`-`.245` | Native on `nic1` | Proxmox GUI/API/SSH, Talos VMs, K8s API, MetalLB, corosync fallback |
| 80 | Storage | `192.168.80.0/24` | `.1` (nodes do not use it) | Off for node and VM IPs | Native on `nic2` | Storage traffic; Longhorn later |
| 100 | Corosync | `10.10.100.0/24` | `.1` (nodes do not use it) | Off | Native on `nic0` | Proxmox cluster heartbeat (`link0`) |
| 50 | Legacy NAS | `192.168.50.0/24` | TBD | TBD | - | Interim OMV NAS `192.168.50.105` |
| 1 | Default LAN | `192.168.1.0/24` | TBD | TBD | - | Pi-hole `192.168.1.127`, TBD |
| TBD | TBD | TBD | TBD | TBD | - | Wi-Fi / IoT / guest? |

## Device inventory

| Device | Model | Role | Mgmt IP | Location | Source |
|---|---|---|---|---|---|
| Switch Pro XG 8 PoE | UniFi USW-Pro-XG-8-PoE | Core switch | TBD | Rack 1, U1 | Rack 1 |
| Flex 2.5GbE PoE | UniFi USW-Flex-2.5G-8-PoE | Raspberry Pi switch | TBD | Rack 1, U3 | Rack 1 |
| Flex A | UniFi USW-Flex-2.5G-8 | Node primary NICs (1GbE) | TBD | Rack 1, U6 | Rack 1 |
| Flex B | UniFi USW-Flex-2.5G-8 | Node secondary NICs (2.5GbE) | TBD | Rack 1, U8 | Rack 1 |
| helium | HP EliteDesk 800 Mini | Proxmox node 1 (founder) | `192.168.10.10` | Rack 1, U9 | Ansible inventory, Rack 1 |
| neon | HP EliteDesk 800 Mini | Proxmox node | `192.168.10.20` | Rack 1, U10 | Ansible inventory, Rack 1 |
| argon | HP EliteDesk 800 Mini | Proxmox node | `192.168.10.30` | Rack 1, U11 | Ansible inventory, Rack 1 |
| EliteDesk U12–U15 | HP EliteDesk 800 Mini | Not in the cluster yet (host names TBD) | TBD | Rack 1, U12–U15 | Rack 1 |
| Raspberry Pi × 8 | TBD | TBD (Pi-holes and Home Assistant may be among them) | TBD | Rack 1, U4–U5 | Rack 1 |
| Mac Mini | Mac Mini M4 | Jellyfin | TBD | Rack 2, U1–U2 | Rack 2, media-stack.md |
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

### Cabled NICs (Rack 1)

Rack 1 cables two NICs on each node. Port N on Flex A and Flex B goes to
the node in U(N + 8).

| Node | Slot | NIC | Switch | Port | Panel B | Native VLAN | Speed | Verified |
|---|---|---|---|---|---|---|---|---|
| helium | U9 | 1GbE onboard | Flex A | 1 | #1 | TBD | 1G | no |
| helium | U9 | 2.5GbE M.2 (A+E) | Flex B | 1 | #9 | TBD | 2.5G | no |
| neon | U10 | 1GbE onboard | Flex A | 2 | #2 | TBD | 1G | no |
| neon | U10 | 2.5GbE M.2 (A+E) | Flex B | 2 | #10 | TBD | 2.5G | no |
| argon | U11 | 1GbE onboard | Flex A | 3 | #3 | TBD | 1G | no |
| argon | U11 | 2.5GbE M.2 (A+E) | Flex B | 3 | #11 | TBD | 2.5G | no |

### Configured NICs (Ansible inventory)

The Ansible inventory and [Proxmox architecture](architecture/proxmox.md)
still configure three NICs per node, one per network. Rack 1 cables only
two. Map each configured NIC to a cabled NIC, or change the design. See
[Open items](#open-items).

| Node | NIC | Hardware (inventory) | MAC | Network | Native VLAN | IP | Rack 1 match |
|---|---|---|---|---|---|---|---|
| helium | `nic0` | 1GbE onboard (r8169) | TBD | Corosync | 100 | `10.10.100.10` | TBD |
| helium | `nic1` / `vmbr0` | 2.5GbE onboard (r8169) | TBD | Management | 10 | `192.168.10.10` | TBD |
| helium | `nic2` | 2.5GbE USB (r8152) | `00:e0:4c:68:01:59` | Storage | 80 | `192.168.80.10` | TBD |
| neon | `nic0` | 1GbE onboard (r8169) | TBD | Corosync | 100 | `10.10.100.20` | TBD |
| neon | `nic1` / `vmbr0` | 2.5GbE onboard (r8169) | TBD | Management | 10 | `192.168.10.20` | TBD |
| neon | `nic2` | 2.5GbE USB (r8152) | TBD | Storage | 80 | `192.168.80.20` | TBD |
| argon | `nic0` | 1GbE onboard (r8169) | TBD | Corosync | 100 | `10.10.100.30` | TBD |
| argon | `nic1` / `vmbr0` | 2.5GbE onboard (r8169) | TBD | Management | 10 | `192.168.10.30` | TBD |
| argon | `nic2` | 2.5GbE USB (r8152) | TBD | Storage | 80 | `192.168.80.30` | TBD |

Planned nodes use the same addressing: `krypton`, `xenon`, and `radon` get
`.40`, `.50`, and `.60` in each subnet. To read a node's NICs, run
`ip -br link` and `ethtool -i <nic>` on the node, or
`cat /usr/local/lib/systemd/network/50-pmx-nic*.link`.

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

### Flex A (Rack 1, U6) - node primary NICs

| Port | Connected device | Native VLAN | Tagged VLANs | Speed | Verified |
|---|---|---|---|---|---|
| 1 | helium, 1GbE onboard | TBD | none | 1G | no |
| 2 | neon, 1GbE onboard | TBD | none | 1G | no |
| 3 | argon, 1GbE onboard | TBD | none | 1G | no |
| 4–7 | EliteDesk U12–U15, 1GbE onboard | TBD | none | 1G | no |
| 10G uplink | Core switch port 5 | TBD | all | 10G | no |

### Flex B (Rack 1, U8) - node secondary NICs

| Port | Connected device | Native VLAN | Tagged VLANs | Speed | Verified |
|---|---|---|---|---|---|
| 1 | helium, 2.5GbE M.2 | TBD | none | 2.5G | no |
| 2 | neon, 2.5GbE M.2 | TBD | none | 2.5G | no |
| 3 | argon, 2.5GbE M.2 | TBD | none | 2.5G | no |
| 4–7 | EliteDesk U12–U15, 2.5GbE M.2 | TBD | none | 2.5G | no |
| 10G uplink | Core switch port 4 | TBD | all | 10G | no |

### Flex 2.5GbE PoE (Rack 1, U3)

| Port | Connected device | Native VLAN | Tagged VLANs | Speed | Verified |
|---|---|---|---|---|---|
| 1–8 | Raspberry Pi 1–8 | TBD | TBD | 1G | no |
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

- [ ] **Two NICs or three?** The inventory configures `nic0` (corosync,
      VLAN 100, to the Cloud Gateway Fiber), `nic1` (management, VLAN 10),
      and `nic2` (storage, VLAN 80). Rack 1 cables a 1GbE NIC to Flex A
      and a 2.5GbE NIC to Flex B, and nothing to the gateway. Decide where
      corosync runs, then fill in **Rack 1 match** and the native VLANs.
- [ ] **NIC hardware does not match.** The inventory lists two Realtek
      onboard NICs and a USB 2.5GbE NIC. Rack 1 lists one 1GbE onboard NIC
      and an M.2 2.5GbE adapter. Run `ethtool -i` on each node and correct
      the wrong side.
- [ ] **helium RAM does not match.** The live node reports 15.5 GiB. Rack
      1 lists U9 with one 8 GB module. Correct the rack page.
- [ ] Record the native VLAN for each port in the switch tables above.
- [ ] Identify NAS 1 and NAS 2, and the interim OMV NAS location.
- [ ] Record the Raspberry Pi roles. Confirm whether the Pi-holes and Home
      Assistant run on them.
- [ ] Fill in the VLAN 1 and VLAN 50 gateways and DHCP, and list any other
      VLANs (Wi-Fi, IoT, guest).
- [ ] Record the onboard NIC MACs for helium, neon, and argon.

## Change log

| Date | Change |
|---|---|
| 2026-11-21 | Page created from the repo and the June 2026 README map |
| 2026-12-04 | Reconciled with the rack pages. Cabling now lives on the rack pages. helium, neon, and argon are Rack 1 U9–U11. Legacy map reduced to rows outside Racks 1 and 2 |
