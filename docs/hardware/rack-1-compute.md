# Rack 1: Compute

Rack 1 is the compute rack. It holds the core switch, two patch panels,
three access switches, eight Raspberry Pi boards, and seven HP mini PCs
(three ProDesk 400 G5 in place, four EliteDesk planned and not bought
yet). This document records the rack as it is now. Rack 1 is one of
three physical racks. See [README.md](README.md) for the other racks and
for the links between racks.

The rack layout (frame, units, parts) comes from the
[MiniRackBuilder plan](https://minirackbuilder.com/b/yg68hc4v5f). The
**network connections come from UniFi and LLDP** (scan of 2026-12-05):
see [Logical connectivity](#logical-connectivity) and
[Switch port maps](#switch-port-maps). Where the builder plan differs
from UniFi, UniFi wins: the patch-panel and cable tables below are the
plan, not the verified state.
[Known gaps and conflicts](#known-gaps-and-conflicts) lists the open
items.

## Summary

| Item | Value |
| ---- | ----- |
| Frame | KWS Rack v.2, 15U, 10-inch, 3D-printed |
| Filament | Polymaker Fiberon PETG-rCF08 (PETG-CF), black, HDT 69 °C |
| Compute nodes | 3 × HP ProDesk 400 G5 Desktop Mini in place (U9–U11). 4 planned and not bought yet (U12–U15): HP EliteDesk 800 G5 Mini for krypton and xenon, see [Worker nodes and RAM shuffle](../future/worker-nodes.md) |
| Other hosts | 8 × Raspberry Pi (U4–U5): 2 in place, 6 planned |
| Total node RAM | 48 GB today (3 × 16 GB); 176 GB with the planned nodes |
| Raw storage | Today 2.75 TB before RAID: 0.75 TB NVMe (3 × 256 GB) + 2 TB SATA SSD (generic 1 TB in helium and argon: untrusted, not used; argon's has write errors). With the planned nodes and SSDs: 7.8 TB |
| Maximum power | 995.5 W |
| Cables | 54 (51 × Cat6, 1 × SFP+ DAC, 1 × LC-LC fiber, 1 × external fiber trunk) |

## Rack elevation

Front view. U1 is at the top.

```text
      +------------------------------------------------------+
 U1   | UniFi USW-Pro-XG-8-PoE (r1-core) 8x 10G, 2x SFP+     |
 U2   | Patch panel A, 12 keystones (RJ45 #1-11, LC #12)     |
 U3   | UniFi USW-Flex-2.5G-8-PoE (r1-services)              |
 U4   | + 8x Raspberry Pi (2U PETG mount)                    |
 U5   | +                                                    |
 U6   | UniFi USW-Flex-2.5G-8 (r1-mgmt)     -> nic1, VLAN 10 |
 U7   | Patch panel B, 16 keystones (switch | node side)     |
 U8   | UniFi USW-Flex-2.5G-8 (r1-storage)  -> nic2, VLAN 110|
 U9   | HP ProDesk 400 G5 Mini 16 GB    256 GB + 1 TB SATA   |
 U10  | HP ProDesk 400 G5 Mini 16 GB    256 GB               |
 U11  | HP ProDesk 400 G5 Mini 16 GB    256 GB + 1 TB SATA   |
 U12  | HP EliteDesk 800 Mini  32 GB    256 GB + 1 TB SATA   |
 U13  | HP EliteDesk 800 Mini  32 GB    256 GB + 1 TB SATA   |
 U14  | HP EliteDesk 800 Mini  32 GB    256 GB + 1 TB SATA   |
 U15  | HP EliteDesk 800 Mini  32 GB    256 GB + 1 TB SATA   |
      +------------------------------------------------------+
```

## Logical connectivity

The diagram shows each end-to-end link that UniFi and LLDP show
(2026-12-05). The patch panels are passive, so the diagram does not show
them. Gray boxes are devices outside Rack 1. `r1-mgmt` sits at U6 and
`r1-storage` at U8.

```mermaid
flowchart LR
    gw["Cloud Gateway Fiber<br/>outside Rack 1"]
    mac["Mac Mini M4 · Rack 2<br/>10GbE"]
    hh["office-sw<br/>household switches"]
    pihole["Pi-hole"]
    ha["Home Assistant"]

    xg["U1 · r1-core<br/>USW-Pro-XG-8-PoE"]
    f3["U3 · r1-services<br/>USW-Flex-2.5G-8-PoE"]
    fm["U6 · r1-mgmt<br/>USW-Flex-2.5G-8"]
    fn["U8 · r1-storage<br/>USW-Flex-2.5G-8"]

    n9["U9 · helium"]
    n10["U10 · neon"]
    n11["U11 · argon"]

    gw ---|"SFP+ 1 ↔ core SFP+ 2 · fiber · 10G"| xg
    mac ---|"port 1 · 10G"| xg
    xg ---|"SFP+ 1 · 10G"| f3
    xg ---|"port 8 · 10G"| fm
    xg ---|"port 7 · 10G"| fn

    f3 ---|"port 1 · 1G"| ha
    f3 ---|"port 2 · 1G"| pihole
    f3 ---|"port 8 · 2.5G"| hh

    gw ---|"port 1 · 1G · corosync"| n9
    gw ---|"port 2 · 1G · corosync"| n10
    gw ---|"port 3 · 1G · corosync"| n11

    fm ---|"port 1 · 2.5G"| n9
    fm ---|"port 2 · 2.5G"| n10
    fm ---|"port 3 · 2.5G"| n11

    fn ---|"port 1 · 2.5G · nic2"| n9
    fn ---|"port 2 · 2.5G · nic2"| n10
    fn ---|"port 3 · 1G · nic2"| n11

    classDef external fill:#eeeeee,stroke:#888888,color:#333333
    class gw,mac,hh,pihole,ha external
```

U12 to U15 (the planned nodes) have no network connections in UniFi.

## Components

| U | Component | Mount |
| - | --------- | ----- |
| Frame | KWS Rack v.2 (15U, modular, 3D-printed) | 15U 10-inch |
| U1 | UniFi USW-Pro-XG-8-PoE | 3D-printed mount |
| U2 | Patch panel A: 10-inch 1U 12-port keystone panel | Native 10-inch |
| U3 | UniFi USW-Flex-2.5G-8-PoE | 3D-printed mount |
| U4–U5 | 8 × Raspberry Pi | 3D-printed PETG 2U mount |
| U6 | UniFi USW-Flex-2.5G-8 (`r1-mgmt`) | 3D-printed mount |
| U7 | Patch panel B: 16-port panel | Direct 10-inch mount |
| U8 | UniFi USW-Flex-2.5G-8 (`r1-storage`) | 3D-printed mount |
| U9–U15 | 3 × HP ProDesk 400 G5 Desktop Mini, 4 × HP EliteDesk 800 Mini (planned) | 3D-printed 1U mount each |

### Raspberry Pi hosts

The 2U mount (U4–U5) holds eight Raspberry Pi boards. Two are in place
and six are planned (recorded 2026-12-05). Each board gets power from
the `r1-services` PoE switch through a PoE HAT. The cable plan connects
the board in slot N to `r1-services` port N.

| Slot | Role | Board | RAM | Address | `r1-services` port | Status |
| ---- | ---- | ----- | --- | ------- | ------------------ | ------ |
| 1 | Home Assistant | Raspberry Pi 4 | 4 GB | `192.168.30.228` (DHCP) | 1 | In place |
| 2 | Pi-hole (primary) | Raspberry Pi 5 | 4 GB | `192.168.1.127` | 2 | In place |
| 3 | Pi-hole (secondary) | Raspberry Pi 5 | 2 GB | TBD (VLAN 1) | 3 | Planned |
| 4 | Pi-hole (secondary) | Raspberry Pi 5 | 2 GB | TBD (VLAN 1) | 4 | Planned |
| 5 | Edge proxy (Traefik, keepalived) | Raspberry Pi 5 | 4 GB | TBD (VLAN 60) | 5 | Planned |
| 6 | Edge proxy (Traefik, keepalived) | Raspberry Pi 5 | 4 GB | TBD (VLAN 60) | 6 | Planned |
| 7 | Edge proxy (Traefik, keepalived) | Raspberry Pi 5 | 4 GB | TBD (VLAN 60) | 7 | Planned |
| 8 | Bambuddy (3D printer) | Raspberry Pi 5 | 8 GB | TBD | 8 | Planned |

**Pi-hole secondaries (slots 3–4).** These are backups for LAN DNS. Use
the same board and PoE HAT as the primary, so that the OS image, the
setup, and the mount are the same for all three. Use Nebula Sync to copy
the primary's settings (including the `*.lab.pcenicni.dev` wildcard) to
the secondaries. Give all three addresses to clients as DNS servers.

**Edge proxies (slots 5–7).** These three boards are the public entry
point: every service published to the internet goes through them, and
they run nothing else. They replace Nginx Proxy Manager on `mercury`.
See [Reverse proxy](../reference/networking.md#reverse-proxy).

- **Board:** Raspberry Pi 5, 4 GB, with the same PoE HAT as the Pi-hole
  hosts.
- **Storage:** a high-endurance microSD card in each board. No NVMe.
- **Software:** Traefik and keepalived on the OS, no Kubernetes
  (decided 2026-12-09). The boards share one virtual IP. Ansible sets
  them up from this repository. See
  [Reverse proxy](../reference/networking.md#reverse-proxy) for the
  layout.

**Bambuddy (slot 8).** A Raspberry Pi 5 with 8 GB, in the slot first
planned for a fourth edge node, runs Bambuddy (the 3D printer manager).
It needs 8 GB for Bambuddy's slicing feature. Bambuddy
moves here from `192.168.50.130`, with its sign-in through the cluster
authentik (application *Bambuddy*). See
[Legacy stack migration](../operations/legacy-migration.md#what-still-runs-on-the-legacy-stack).

!!! note "SD cards on the edge proxies"
    The proxies write little: logs and certificates. To make the cards
    last:

    - Use high-endurance cards only.
    - Keep the journal in memory (`Storage=volatile`) and send the
      Traefik access logs off the board (to Loki), not to the card.
    - Keep one spare card with the OS image ready. A board is
      replaceable: Ansible rebuilds it from the repository.

!!! warning "Two ports are in use before their boards arrive"
    - **Port 4** is set to VLAN 50 (Internal). Set it to VLAN 1 before
      you connect the slot 4 Pi-hole.
    - **Port 8** connects `office-sw` today. Move `office-sw` to a
      different port before you connect the slot 8 Bambuddy Pi.

> **Note:** The builder plan labels the U7 item only as "16". The cable
> list shows that each of its ports has a switch side and a node side.
> Thus, this document identifies it as a 16-port patch panel. Record the
> real part when you have it.

### Compute nodes

helium, neon and argon are HP ProDesk 400 G5 Desktop Mini, with an
Intel i5-9500T (6 cores) and two SO-DIMM slots (HP gives 32 GB as the
maximum). Each has one 16 GB stick and one empty slot (2026-12-09). The
planned nodes are HP EliteDesk 800 Mini: krypton and xenon are an
EliteDesk 800 G5 with an i5-9500T. See
[Worker nodes and RAM shuffle](../future/worker-nodes.md#ram-today). U9 to U11 are the Proxmox nodes helium, neon, and
argon. U12 to U15 are the planned nodes krypton, xenon, radon, and
oganesson. They are not bought yet: their rows below are the planned
build. helium, neon, and argon have three NICs connected. The
[port map](../reference/port-map.md#proxmox-node-nics) gives the VLAN and
the IP address of each NIC.

- **1GbE NIC (`nic0`):** the onboard NIC. It connects to the Cloud
  Gateway Fiber (ports 1 to 3), outside Rack 1. It carries only corosync
  (VLAN 100), the Proxmox cluster heartbeat.
- **2.5GbE NIC (`nic1`, `vmbr0`):** an M.2 to 2.5GbE adapter. It connects
  to `r1-mgmt` at 2.5G. It carries management, VM, Kubernetes, and
  storage traffic (VLAN 10), and the corosync fallback link.
- **USB 2.5GbE NIC (`nic2`):** a Realtek RTL8156 USB adapter. It
  connects to `r1-storage` and carries the storage network (VLAN 110,
  `10.10.110.0/24`). On all nodes, the adapter uses the M.2 Wi-Fi slot
  (A+E key). The M.2 NVMe slot holds the boot drive. The adapter's RJ45
  port goes out through the Flex IO opening on the rear of the case. The
  Flex IO cover is removed and a 3D-printed adapter plate holds the
  port.

Each node has one M.2 NVMe drive. The planned U12 to U15 get one
2.5-inch SATA SSD in the drive bay: a 1 TB TEAMGROUP T-Force Vulcan Z, model
T253TZ001T0C101 ([product page](https://www.amazon.ca/dp/B09WMP5B5N)).
helium and argon have a generic 1 TB SATA SSD (it reports the model
`SSD1TB`). Both are untrusted and not used, and the one in argon has
write errors: replace them. neon has no SATA SSD. See [Hardware: Disks](../current/hardware.md#disks).

The RAM and drives of helium, neon and argon come from `dmidecode` and
`lsblk` on each node (2026-12-06).

| U | Host name | RAM | Storage | 1GbE NIC port (corosync) | 2.5GbE NIC port (management) |
| - | --------- | --- | ---- | ---------------- | ------------------ |
| U9 | helium | 16 GB (1 × 16 GB Samsung DDR4-2666 SO-DIMM in `DIMM1`, `DIMM3` empty) | 256 GB Patriot P320 NVMe + 1 TB SATA SSD | Gateway, port 1 | `r1-mgmt`, port 1 |
| U10 | neon | 16 GB (1 × 16 GB Samsung DDR4-2666 SO-DIMM in `DIMM1`, `DIMM3` empty) | 256 GB Patriot P320 NVMe | Gateway, port 2 | `r1-mgmt`, port 2 |
| U11 | argon | 16 GB (1 × 16 GB Micron DDR4-2666 SO-DIMM in `DIMM3`, `DIMM1` empty) | 256 GB Patriot P320 NVMe + 1 TB SATA SSD | Gateway, port 3 | `r1-mgmt`, port 3 |
| U12 | krypton (planned, not bought) | HP EliteDesk 800 G5 Mini, i5-9500T. 16 GB (2 × 8 GB) as bought; 32 GB (2 × 16 GB) after the [RAM shuffle](../future/worker-nodes.md#4-shuffle-the-ram) | 256 GB NVMe; a second M.2 slot for a later Longhorn drive | Not connected | Not connected |
| U13 | xenon (planned, not bought) | HP EliteDesk 800 G5 Mini, i5-9500T. 16 GB (2 × 8 GB) as bought; 32 GB (2 × 16 GB) after the [RAM shuffle](../future/worker-nodes.md#4-shuffle-the-ram) | 256 GB NVMe; a second M.2 slot for a later Longhorn drive | Not connected | Not connected |
| U14 | radon (planned, not bought) | 32 GB (2 × 16 GB TeamGroup Elite DDR4-3200) | 256 GB Patriot P300 NVMe + 1 TB TEAMGROUP T-Force Vulcan Z SATA SSD | Not connected | Not connected |
| U15 | oganesson (planned, not bought) | 32 GB (2 × 16 GB TeamGroup Elite DDR4-3200) | 256 GB Patriot P300 NVMe + 1 TB TEAMGROUP T-Force Vulcan Z SATA SSD | Not connected | Not connected |

## Switch port maps

The verified port tables for every switch (from UniFi, 2026-12-05) are
on the [Port and VLAN map](../reference/port-map.md#per-switch-port-tables).
In short, for the switches in this rack:

| Switch | Port | Destination (UniFi / LLDP) | Link speed |
| ------ | ---- | -------------------------- | ---------- |
| U1 `r1-core` | 1 | Mac Mini M4 (Rack 2) | 10G |
| U1 `r1-core` | 2–6 | Down | — |
| U1 `r1-core` | 7 | `r1-storage`, 10G uplink | 10G |
| U1 `r1-core` | 8 | `r1-mgmt`, 10G uplink | 10G |
| U1 `r1-core` | SFP+ 1 | U3 Flex PoE, SFP+ uplink | 10G |
| U1 `r1-core` | SFP+ 2 | Cloud Gateway Fiber, SFP+ 1 | 10G |
| U3 `r1-services` | 1 | Home Assistant | 1G |
| U3 `r1-services` | 2 | Pi-hole | 1G |
| U3 `r1-services` | 8 | `office-sw` (household) | 2.5G |
| `r1-mgmt` | 1–3 | helium, neon, argon `nic1` | 2.5G |
| `r1-mgmt` | 4–6 | Free | — |
| `r1-storage` | 1–3 | helium, neon, argon `nic2` | 2.5G, 2.5G, 1G |

!!! warning "The tables below are the builder plan"
    The patch panels and the cable schedule below come from the builder
    plan. They do not match UniFi: in the plan, the 1GbE NICs go to a
    "Flex A" switch, the Flex uplinks are on core ports 4 and 5, NAS 1
    and NAS 2 are on core ports 2 and 3, and eight Raspberry Pis are on
    the Flex PoE switch. UniFi shows none of these. Trace the real cables
    and update these tables when you can.

## Patch panels

### Panel A (U2), 12 keystones

| Keystone | Front | Rear |
| -------- | ----- | ---- |
| 1 | Core switch, port 1 | Mac Mini M4 10GbE (Rack 2) |
| 2 | Core switch, port 2 | NAS 1 10GbE (external) |
| 3 | Core switch, port 3 | NAS 2 10GbE (external) |
| 4 | Core switch, port 4 | Panel B #16 |
| 5 | Core switch, port 5 | Panel B #8 |
| 6 | Core switch, port 6 | Empty |
| 7 | Core switch, port 7 | Empty |
| 8 | Core switch, port 8 | Empty |
| 9–11 | Empty | Empty |
| 12 (LC fiber) | Core switch, SFP+ 10 | Fiber trunk (external) |

### Panel B (U7), 16 keystones

| Keystone | Switch side | Node side |
| -------- | ----------- | --------- |
| 1 | Flex A, port 1 | EliteDesk U9 (1GbE, corosync) |
| 2 | Flex A, port 2 | EliteDesk U10 (1GbE, corosync) |
| 3 | Flex A, port 3 | EliteDesk U11 (1GbE, corosync) |
| 4 | Flex A, port 4 | EliteDesk U12 (1GbE, corosync) |
| 5 | Flex A, port 5 | EliteDesk U13 (1GbE, corosync) |
| 6 | Flex A, port 6 | EliteDesk U14 (1GbE, corosync) |
| 7 | Flex A, port 7 | EliteDesk U15 (1GbE, corosync) |
| 8 | Flex A, 10G uplink | Panel A #5 (rear) |
| 9 | Flex B, port 1 | EliteDesk U9 (2.5GbE, management) |
| 10 | Flex B, port 2 | EliteDesk U10 (2.5GbE, management) |
| 11 | Flex B, port 3 | EliteDesk U11 (2.5GbE, management) |
| 12 | Flex B, port 4 | EliteDesk U12 (2.5GbE, management) |
| 13 | Flex B, port 5 | EliteDesk U13 (2.5GbE, management) |
| 14 | Flex B, port 6 | EliteDesk U14 (2.5GbE, management) |
| 15 | Flex B, port 7 | EliteDesk U15 (2.5GbE, management) |
| 16 | Flex B, 10G uplink | Panel A #4 (rear) |

## Cable schedule

Cables 1 to 16, 40 to 42, and 45 to 47 are the same as in the builder
plan. Cables 17 to 39, 43, and 44 connect Panel B in a new order, so
they do not agree with the plan. Cables 48 to 54 are not in the plan.

| # | Medium | From | To | Color | Length | Link speed |
| - | ------ | ---- | -- | ----- | ------ | ---------- |
| 1 | Cat6 | Core port 1 | Panel A #1 front | White | 0.25 m | 10G |
| 2 | Cat6 | Core port 2 | Panel A #2 front | White | 0.25 m | 10G |
| 3 | Cat6 | Core port 3 | Panel A #3 front | White | 0.25 m | 10G |
| 4 | Cat6 | Core port 4 | Panel A #4 front | White | 0.25 m | 10G |
| 5 | Cat6 | Core port 5 | Panel A #5 front | White | 0.25 m | 10G |
| 6 | Cat6 | Core port 6 | Panel A #6 front | White | 0.15 m | — |
| 7 | Cat6 | Core port 7 | Panel A #7 front | White | 0.15 m | — |
| 8 | Cat6 | Core port 8 | Panel A #8 front | White | 0.25 m | — |
| 9–16 | Cat6 | Flex PoE ports 1–8 | Raspberry Pi 1–8 | Red | 0.25 m | 1G |
| 17 | Cat6 | Flex A port 1 | Panel B #1 | Slate | 0.25 m | 1G |
| 18 | Cat6 | Flex A port 2 | Panel B #2 | Slate | 0.25 m | 1G |
| 19 | Cat6 | Flex A port 3 | Panel B #3 | Slate | 0.25 m | 1G |
| 20 | Cat6 | Flex A port 4 | Panel B #4 | Slate | 0.25 m | 1G |
| 21 | Cat6 | Flex A port 5 | Panel B #5 | Slate | 0.25 m | 1G |
| 22 | Cat6 | Flex A port 6 | Panel B #6 | Slate | 0.25 m | 1G |
| 23 | Cat6 | Flex A port 7 | Panel B #7 | Slate | 0.25 m | 1G |
| 24 | Cat6 | Flex A 10G uplink | Panel B #8 | White | 0.25 m | 10G |
| 25 | Cat6 | Flex B port 1 | Panel B #9 | Purple | 0.25 m | 2.5G |
| 26 | Cat6 | Flex B port 2 | Panel B #10 | Purple | 0.25 m | 2.5G |
| 27 | Cat6 | Flex B port 3 | Panel B #11 | Purple | 0.25 m | 2.5G |
| 28 | Cat6 | Flex B port 4 | Panel B #12 | Purple | 0.25 m | 2.5G |
| 29 | Cat6 | Flex B port 5 | Panel B #13 | Purple | 0.25 m | 2.5G |
| 30 | Cat6 | Flex B port 6 | Panel B #14 | Purple | 0.25 m | 2.5G |
| 31 | Cat6 | Flex B port 7 | Panel B #15 | Purple | 0.25 m | 2.5G |
| 32 | Cat6 | Flex B 10G uplink | Panel B #16 | White | 0.25 m | 10G |
| 33 | Cat6 | Panel B #1 | EliteDesk U9 1GbE NIC | Slate | 0.5 m | 1G |
| 34 | Cat6 | Panel B #2 | EliteDesk U10 1GbE NIC | Slate | 0.5 m | 1G |
| 35 | Cat6 | Panel B #3 | EliteDesk U11 1GbE NIC | Slate | 1 m | 1G |
| 36 | Cat6 | Panel B #4 | EliteDesk U12 1GbE NIC | Slate | 1 m | 1G |
| 37 | Cat6 | Panel B #5 | EliteDesk U13 1GbE NIC | Slate | 1 m | 1G |
| 38 | Cat6 | Panel B #6 | EliteDesk U14 1GbE NIC | Slate | 1 m | 1G |
| 39 | Cat6 | Panel B #7 | EliteDesk U15 1GbE NIC | Slate | 1 m | 1G |
| 40 | Cat6 | Mac Mini M4 (Rack 2) | Panel A #1 rear | White | — | 10G |
| 41 | Cat6 | NAS 1 (external) | Panel A #2 rear | White | — | 10G |
| 42 | Cat6 | NAS 2 (external) | Panel A #3 rear | White | — | 10G |
| 43 | Cat6 | Panel A #4 rear | Panel B #16 | White | 1 m | 10G |
| 44 | Cat6 | Panel A #5 rear | Panel B #8 | White | 1 m | 10G |
| 45 | SFP+ DAC | Flex PoE SFP+ uplink | Core SFP+ 9 | White | 0.5 m | 10G |
| 46 | LC-LC fiber + SFP+ optic | Panel A #12 front (LC) | Core SFP+ 10 | White | 0.5 m | 10G |
| 47 | Fiber trunk | Panel A #12 rear (LC) | External, far end not documented | White | — | 10G |
| 48 | Cat6 | Panel B #9 | EliteDesk U9 2.5GbE NIC | Purple | 0.5 m | 2.5G |
| 49 | Cat6 | Panel B #10 | EliteDesk U10 2.5GbE NIC | Purple | 0.5 m | 2.5G |
| 50 | Cat6 | Panel B #11 | EliteDesk U11 2.5GbE NIC | Purple | 1 m | 2.5G |
| 51 | Cat6 | Panel B #12 | EliteDesk U12 2.5GbE NIC | Purple | 1 m | 2.5G |
| 52 | Cat6 | Panel B #13 | EliteDesk U13 2.5GbE NIC | Purple | 1 m | 2.5G |
| 53 | Cat6 | Panel B #14 | EliteDesk U14 2.5GbE NIC | Purple | 1 m | 2.5G |
| 54 | Cat6 | Panel B #15 | EliteDesk U15 2.5GbE NIC | Purple | 1 m | 2.5G |

A "—" in the link-speed column means that no device is at the far end of
the path, so no link comes up.

Cable lengths come from the builder layout. They are estimates.

## To do

- [ ] Record the M.2 2.5GbE adapter part (model and link). It must be
      A+E key, because it uses the Wi-Fi slot.
- [ ] Record the model link for the 3D-printed Flex IO port plate, in
      [3D-printed mounts](#3d-printed-mounts).

## Known gaps and conflicts

Close each item, then remove it from this list.

### Differences from UniFi

1. **The 1GbE (corosync) NICs go to the Cloud Gateway Fiber**, not to a
   Flex switch in this rack.
2. **The Flex uplinks are on core ports 7 and 8**, not 4 and 5. Core
   ports 2 to 6 are down.
3. **The Flex PoE switch has two hosts (Home Assistant, Pi-hole) and a
   household switch**, not eight Raspberry Pis. The other six boards
   are planned. See [Raspberry Pi hosts](#raspberry-pi-hosts).
4. **The third NIC (`nic2`, USB) of each node goes to the second Flex
   switch.** The plan has no third NIC.
5. **`r1-mgmt` is at U6 and `r1-storage` at U8** (confirmed 2026-12-05).
   The builder plan's Flex A (U6) and Flex B (U8) roles do not apply.

### Missing connections

1. **Three core switch ports end at Panel A with no device.** Keystones
   #6, #7, and #8 have no rear cable. Keystones #9 to #11 are empty on
   both sides.
2. **The fiber trunk goes to the Cloud Gateway Fiber, SFP+ 1** (UniFi
   and LLDP, 2026-12-05). Record which rack the gateway is in.
3. **There is no power distribution.** The plan has no PDU (power
   distribution unit) and no power cables. The maximum load is 995.5 W.

### Unclear items

1. **The U7 part is not identified.** See the note in
   [Components](#components).
2. **The existing nodes are ProDesk 400 G5, not EliteDesk 800**
   (`dmidecode`, 2026-12-09). The MiniRackBuilder plan names EliteDesk
   800 Mini for all seven.
3. **NAS 1 and NAS 2 are outside Rack 1.** Record their rack. The Mac
   Mini is in [Rack 2](rack-2-nas.md).
4. **Some devices from the old README port map are not in a rack yet.**
   The root README had a port map before the rack documents. That map
   is removed. These devices from it are not in Rack 1. Add them to the
   document for their rack:

   - UniFi Cloud Gateway Fiber: WAN, a U7 Lite access point, two NAS
     2.5GbE links, and two links to the core switch.
   - Three Pi-hole hosts and a Home Assistant host. These are now in
     Rack 1, slots 1–4 of the Raspberry Pi mount. See
     [Raspberry Pi hosts](#raspberry-pi-hosts).
   - A UniFi Flex Mini switch for the Talos-01 to Talos-04 onboard NICs.
   - Talos-01 to Talos-04: one onboard NIC, one 2.5GbE expansion NIC, and
     one 2.5GbE USB NIC each.

### Not standard

1. **U9 to U11 have one 16 GB module each** (single-channel), not the
   modules in the builder plan. `dmidecode` on each node shows this
   (2026-12-06). The tables on this page show the installed modules.

## 3D-printed mounts

| Part | Model |
| ---- | ----- |
| Rack frame | [KWS Rack v.2 (MakerWorld #2139130)](https://makerworld.com/en/models/2139130-kws-rack-v-2-heavy-duty-10-inch-homelab-rack) |
| USW-Pro-XG-8-PoE | [10-inch 1U mount (Printables search)](https://www.printables.com/search/models?q=USW+Pro+XG+8+PoE+10+inch+rack) |
| USW-Flex-2.5G-8 and USW-Flex-2.5G-8-PoE | [10-inch 1U mount (MakerWorld search)](https://makerworld.com/en/search/models?keyword=10+inch+rack+flex+2.5g+8) |
| HP EliteDesk 800 Mini (× 7) | [10-inch 1U mount (Printables search)](https://www.printables.com/search/models?q=10+inch+rack+hp+elitedesk+mini) |
| HP EliteDesk Flex IO 2.5GbE port plate (× 7) | Not recorded (see [To do](#to-do)) |
