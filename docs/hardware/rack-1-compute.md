# Rack 1: Compute

Rack 1 is the compute rack. It holds the core switch, two patch panels,
three access switches, eight Raspberry Pi boards, and seven HP EliteDesk
mini PCs. This document records the rack as it is now. Rack 1 is one of
three physical racks. See [README.md](README.md) for the other racks and
for the links between racks.

The source for this document is the
[MiniRackBuilder plan](https://minirackbuilder.com/b/yg68hc4v5f).
[Known gaps and conflicts](#known-gaps-and-conflicts) lists the
connections that are missing or unclear.

## Summary

| Item | Value |
| ---- | ----- |
| Frame | KWS Rack v.2, 15U, 10-inch, 3D-printed |
| Filament | Polymaker Fiberon PETG-rCF08 (PETG-CF), black, HDT 69 °C |
| Compute nodes | 7 × HP EliteDesk 800 Mini (U9–U15) |
| Other hosts | 8 × Raspberry Pi (U4–U5) |
| Total node RAM | 168 GB |
| Raw storage | 5.8 TB before RAID: 1.8 TB NVMe (7 × 256 GB) + 4 TB SATA SSD (4 × 1 TB) |
| Maximum power | 995.5 W |
| Cables | 54 (51 × Cat6, 1 × SFP+ DAC, 1 × LC-LC fiber, 1 × external fiber trunk) |

## Rack elevation

Front view. U1 is at the top.

```text
      +------------------------------------------------------+
 U1   | UniFi USW-Pro-XG-8-PoE    8x 10G RJ45 PoE++, 2x SFP+ |
 U2   | Patch panel A, 12 keystones (RJ45 #1-11, LC #12)     |
 U3   | UniFi USW-Flex-2.5G-8-PoE  -> Raspberry Pis          |
 U4   | + 8x Raspberry Pi (2U PETG mount)                    |
 U5   | +                                                    |
 U6   | UniFi USW-Flex-2.5G-8 (A)  -> U9-U15 primary NIC     |
 U7   | Patch panel B, 16 keystones (switch | node side)     |
 U8   | UniFi USW-Flex-2.5G-8 (B)  -> U9-U15 secondary NIC   |
 U9   | HP EliteDesk 800 Mini   8 GB    256 GB               |
 U10  | HP EliteDesk 800 Mini  16 GB    256 GB               |
 U11  | HP EliteDesk 800 Mini  16 GB    256 GB               |
 U12  | HP EliteDesk 800 Mini  32 GB    256 GB + 1 TB SATA   |
 U13  | HP EliteDesk 800 Mini  32 GB    256 GB + 1 TB SATA   |
 U14  | HP EliteDesk 800 Mini  32 GB    256 GB + 1 TB SATA   |
 U15  | HP EliteDesk 800 Mini  32 GB    256 GB + 1 TB SATA   |
      +------------------------------------------------------+
```

## Logical connectivity

The diagram shows each end-to-end link. The patch panels are passive, so
the diagram does not show them. Each label gives the switch port and the
speed of the link. Flex A carries the primary NIC of each compute node.
Flex B carries the secondary NIC. Port N on each Flex switch goes to
the node in U(N + 8). Gray boxes are devices outside Rack 1.

```mermaid
flowchart LR
    trunk[("Fiber trunk<br/>far end not documented")]
    mac["Mac Mini M4 · Rack 2<br/>10GbE"]
    nas1["NAS 1<br/>10GbE"]
    nas2["NAS 2<br/>10GbE"]

    xg["U1 · USW-Pro-XG-8-PoE<br/>core switch"]
    f3["U3 · USW-Flex-2.5G-8-PoE"]
    f6["U6 · USW-Flex-2.5G-8 (A)"]
    f8["U8 · USW-Flex-2.5G-8 (B)"]
    pis["U4–U5 · 8 × Raspberry Pi"]

    n9["U9 · helium"]
    n10["U10 · neon"]
    n11["U11 · argon"]
    n12["U12 · EliteDesk"]
    n13["U13 · EliteDesk"]
    n14["U14 · EliteDesk"]
    n15["U15 · EliteDesk"]

    trunk ---|"SFP+ 10 · fiber · 10G"| xg
    mac ---|"port 1 · 10G"| xg
    nas1 ---|"port 2 · 10G"| xg
    nas2 ---|"port 3 · 10G"| xg

    xg ---|"SFP+ 9 to SFP+ uplink · DAC · 10G"| f3
    xg ---|"port 5 to 10G uplink · 10G"| f6
    xg ---|"port 4 to 10G uplink · 10G"| f8

    f3 ---|"ports 1–8 · 1G"| pis

    f6 ---|"port 1 · 1G"| n9
    f6 ---|"port 2 · 1G"| n10
    f6 ---|"port 3 · 1G"| n11
    f6 ---|"port 4 · 1G"| n12
    f6 ---|"port 5 · 1G"| n13
    f6 ---|"port 6 · 1G"| n14
    f6 ---|"port 7 · 1G"| n15

    f8 ---|"port 1 · 2.5G"| n9
    f8 ---|"port 2 · 2.5G"| n10
    f8 ---|"port 3 · 2.5G"| n11
    f8 ---|"port 4 · 2.5G"| n12
    f8 ---|"port 5 · 2.5G"| n13
    f8 ---|"port 6 · 2.5G"| n14
    f8 ---|"port 7 · 2.5G"| n15

    classDef external fill:#eeeeee,stroke:#888888,color:#333333
    class trunk,mac,nas1,nas2 external
```

## Components

| U | Component | Mount |
| - | --------- | ----- |
| Frame | KWS Rack v.2 (15U, modular, 3D-printed) | 15U 10-inch |
| U1 | UniFi USW-Pro-XG-8-PoE | 3D-printed mount |
| U2 | Patch panel A: 10-inch 1U 12-port keystone panel | Native 10-inch |
| U3 | UniFi USW-Flex-2.5G-8-PoE | 3D-printed mount |
| U4–U5 | 8 × Raspberry Pi | 3D-printed PETG 2U mount |
| U6 | UniFi USW-Flex-2.5G-8 (Flex A) | 3D-printed mount |
| U7 | Patch panel B: 16-port panel | Direct 10-inch mount |
| U8 | UniFi USW-Flex-2.5G-8 (Flex B) | 3D-printed mount |
| U9–U15 | 7 × HP EliteDesk 800 Mini (G2–G6) | 3D-printed 1U mount each |

> **Note:** The builder plan labels the U7 item only as "16". The cable
> list shows that each of its ports has a switch side and a node side.
> Thus, this document identifies it as a 16-port patch panel. Record the
> real part when you have it.

### Compute nodes

All nodes are HP EliteDesk 800 Mini. The plan does not give the
generation (G2 to G6). U9 to U11 are the Proxmox nodes helium, neon, and
argon. U12 to U15 have no host names yet. Each node has
two NICs (network interface cards) connected:

- **Primary NIC:** the 1GbE onboard NIC. It connects to Flex A (U6).
- **Secondary NIC:** an M.2 to 2.5GbE adapter. It connects to Flex B
  (U8) at 2.5G. On all nodes, the adapter uses the M.2 Wi-Fi slot
  (A+E key). The M.2 NVMe slot holds the boot drive. The adapter's RJ45
  port goes out through the Flex IO opening on the rear of the case. The
  Flex IO cover is removed and a 3D-printed adapter plate holds the
  port.

Each node has one M.2 NVMe drive. U12 to U15 also have one 2.5-inch SATA
SSD in the drive bay: a 1 TB TEAMGROUP T-Force Vulcan Z, model
T253TZ001T0C101 ([product page](https://www.amazon.ca/dp/B09WMP5B5N)).

| U | Host name | RAM | Storage | Primary NIC port | Secondary NIC port |
| - | --------- | --- | ---- | ---------------- | ------------------ |
| U9 | helium | 8 GB (1 × 8 GB Kingston DDR4-3200) | 256 GB Patriot P300 NVMe | Flex A, port 1 | Flex B, port 1 |
| U10 | neon | 16 GB (2 × 8 GB Kingston DDR4-3200) | 256 GB Patriot P300 NVMe | Flex A, port 2 | Flex B, port 2 |
| U11 | argon | 16 GB (2 × 8 GB Kingston DDR4-3200) | 256 GB Patriot P300 NVMe | Flex A, port 3 | Flex B, port 3 |
| U12 | TBD | 32 GB (2 × 16 GB TeamGroup Elite DDR4-3200) | 256 GB Patriot P300 NVMe + 1 TB TEAMGROUP T-Force Vulcan Z SATA SSD | Flex A, port 4 | Flex B, port 4 |
| U13 | TBD | 32 GB (2 × 16 GB TeamGroup Elite DDR4-3200) | 256 GB Patriot P300 NVMe + 1 TB TEAMGROUP T-Force Vulcan Z SATA SSD | Flex A, port 5 | Flex B, port 5 |
| U14 | TBD | 32 GB (2 × 16 GB TeamGroup Elite DDR4-3200) | 256 GB Patriot P300 NVMe + 1 TB TEAMGROUP T-Force Vulcan Z SATA SSD | Flex A, port 6 | Flex B, port 6 |
| U15 | TBD | 32 GB (2 × 16 GB TeamGroup Elite DDR4-3200) | 256 GB Patriot P300 NVMe + 1 TB TEAMGROUP T-Force Vulcan Z SATA SSD | Flex A, port 7 | Flex B, port 7 |

## Switch port maps

These tables give the end-to-end destination of each switch port. The
"Path" column gives the patch-panel keystones between the two ends.

### U1: USW-Pro-XG-8-PoE (core)

| Port | Type | Destination | Path | Link speed |
| ---- | ---- | ----------- | ---- | ---------- |
| 1 | 10GbE RJ45 PoE++ | Mac Mini M4 (Rack 2) | Panel A #1 | 10G |
| 2 | 10GbE RJ45 PoE++ | NAS 1 (external) | Panel A #2 | 10G |
| 3 | 10GbE RJ45 PoE++ | NAS 2 (external) | Panel A #3 | 10G |
| 4 | 10GbE RJ45 PoE++ | Flex B, 10G uplink | Panel A #4 → Panel B #16 | 10G |
| 5 | 10GbE RJ45 PoE++ | Flex A, 10G uplink | Panel A #5 → Panel B #8 | 10G |
| 6 | 10GbE RJ45 PoE++ | No device | Panel A #6 front only | — |
| 7 | 10GbE RJ45 PoE++ | No device | Panel A #7 front only | — |
| 8 | 10GbE RJ45 PoE++ | No device | Panel A #8 front only | — |
| 9 | 10G SFP+ | Flex PoE (U3), SFP+ uplink | Direct, SFP+ DAC | 10G |
| 10 | 10G SFP+ | Fiber trunk (external) | Panel A #12 (LC) | 10G |

### U3: USW-Flex-2.5G-8-PoE

| Port | Destination | Link speed |
| ---- | ----------- | ---------- |
| 1–8 | Raspberry Pi 1–8 (same number) | 1G |
| 10G SFP+ uplink | Core switch, SFP+ 9 | 10G |

### U6: USW-Flex-2.5G-8 (Flex A)

| Port | Destination | Path | Link speed |
| ---- | ----------- | ---- | ---------- |
| 1 | EliteDesk U9 (primary NIC) | Panel B #1 | 1G |
| 2 | EliteDesk U10 (primary NIC) | Panel B #2 | 1G |
| 3 | EliteDesk U11 (primary NIC) | Panel B #3 | 1G |
| 4 | EliteDesk U12 (primary NIC) | Panel B #4 | 1G |
| 5 | EliteDesk U13 (primary NIC) | Panel B #5 | 1G |
| 6 | EliteDesk U14 (primary NIC) | Panel B #6 | 1G |
| 7 | EliteDesk U15 (primary NIC) | Panel B #7 | 1G |
| 8 | No cable | — | — |
| 10G combo uplink | Core switch, port 5 | Panel B #8 → Panel A #5 | 10G |

### U8: USW-Flex-2.5G-8 (Flex B)

| Port | Destination | Path | Link speed |
| ---- | ----------- | ---- | ---------- |
| 1 | EliteDesk U9 (secondary NIC) | Panel B #9 | 2.5G |
| 2 | EliteDesk U10 (secondary NIC) | Panel B #10 | 2.5G |
| 3 | EliteDesk U11 (secondary NIC) | Panel B #11 | 2.5G |
| 4 | EliteDesk U12 (secondary NIC) | Panel B #12 | 2.5G |
| 5 | EliteDesk U13 (secondary NIC) | Panel B #13 | 2.5G |
| 6 | EliteDesk U14 (secondary NIC) | Panel B #14 | 2.5G |
| 7 | EliteDesk U15 (secondary NIC) | Panel B #15 | 2.5G |
| 8 | No cable | — | — |
| 10G combo uplink | Core switch, port 4 | Panel B #16 → Panel A #4 | 10G |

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
| 1 | Flex A, port 1 | EliteDesk U9 (primary NIC) |
| 2 | Flex A, port 2 | EliteDesk U10 (primary NIC) |
| 3 | Flex A, port 3 | EliteDesk U11 (primary NIC) |
| 4 | Flex A, port 4 | EliteDesk U12 (primary NIC) |
| 5 | Flex A, port 5 | EliteDesk U13 (primary NIC) |
| 6 | Flex A, port 6 | EliteDesk U14 (primary NIC) |
| 7 | Flex A, port 7 | EliteDesk U15 (primary NIC) |
| 8 | Flex A, 10G uplink | Panel A #5 (rear) |
| 9 | Flex B, port 1 | EliteDesk U9 (secondary NIC) |
| 10 | Flex B, port 2 | EliteDesk U10 (secondary NIC) |
| 11 | Flex B, port 3 | EliteDesk U11 (secondary NIC) |
| 12 | Flex B, port 4 | EliteDesk U12 (secondary NIC) |
| 13 | Flex B, port 5 | EliteDesk U13 (secondary NIC) |
| 14 | Flex B, port 6 | EliteDesk U14 (secondary NIC) |
| 15 | Flex B, port 7 | EliteDesk U15 (secondary NIC) |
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
| 33 | Cat6 | Panel B #1 | EliteDesk U9 primary NIC | Slate | 0.5 m | 1G |
| 34 | Cat6 | Panel B #2 | EliteDesk U10 primary NIC | Slate | 0.5 m | 1G |
| 35 | Cat6 | Panel B #3 | EliteDesk U11 primary NIC | Slate | 1 m | 1G |
| 36 | Cat6 | Panel B #4 | EliteDesk U12 primary NIC | Slate | 1 m | 1G |
| 37 | Cat6 | Panel B #5 | EliteDesk U13 primary NIC | Slate | 1 m | 1G |
| 38 | Cat6 | Panel B #6 | EliteDesk U14 primary NIC | Slate | 1 m | 1G |
| 39 | Cat6 | Panel B #7 | EliteDesk U15 primary NIC | Slate | 1 m | 1G |
| 40 | Cat6 | Mac Mini M4 (Rack 2) | Panel A #1 rear | White | — | 10G |
| 41 | Cat6 | NAS 1 (external) | Panel A #2 rear | White | — | 10G |
| 42 | Cat6 | NAS 2 (external) | Panel A #3 rear | White | — | 10G |
| 43 | Cat6 | Panel A #4 rear | Panel B #16 | White | 1 m | 10G |
| 44 | Cat6 | Panel A #5 rear | Panel B #8 | White | 1 m | 10G |
| 45 | SFP+ DAC | Flex PoE SFP+ uplink | Core SFP+ 9 | White | 0.5 m | 10G |
| 46 | LC-LC fiber + SFP+ optic | Panel A #12 front (LC) | Core SFP+ 10 | White | 0.5 m | 10G |
| 47 | Fiber trunk | Panel A #12 rear (LC) | External, far end not documented | White | — | 10G |
| 48 | Cat6 | Panel B #9 | EliteDesk U9 secondary NIC | Purple | 0.5 m | 2.5G |
| 49 | Cat6 | Panel B #10 | EliteDesk U10 secondary NIC | Purple | 0.5 m | 2.5G |
| 50 | Cat6 | Panel B #11 | EliteDesk U11 secondary NIC | Purple | 1 m | 2.5G |
| 51 | Cat6 | Panel B #12 | EliteDesk U12 secondary NIC | Purple | 1 m | 2.5G |
| 52 | Cat6 | Panel B #13 | EliteDesk U13 secondary NIC | Purple | 1 m | 2.5G |
| 53 | Cat6 | Panel B #14 | EliteDesk U14 secondary NIC | Purple | 1 m | 2.5G |
| 54 | Cat6 | Panel B #15 | EliteDesk U15 secondary NIC | Purple | 1 m | 2.5G |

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

### Missing connections

1. **The compute nodes have two network links each, not three.**
   [proxmox.md](../reference/architecture/proxmox.md#per-node-network-layout) gives
   each node three NICs: 1GbE for corosync (VLAN 100), 2.5GbE for
   management (VLAN 10), and 2.5GbE for storage (VLAN 80). Each EliteDesk
   in Rack 1 has a 1GbE primary NIC on Flex A and a 2.5GbE secondary NIC
   (M.2 adapter) on Flex B.
   Add a third NIC, or record a new per-node network design. Panel B has
   no free keystones. Flex A port 8 and Flex B port 8 are free, but they
   have no keystone.
2. **The role and VLAN of each Flex switch are not recorded.** Record
   which network Flex A and Flex B carry (for example, management and
   storage), and record the VLAN for each switch port.
3. **Three core switch ports end at Panel A with no device.** Keystones
   #6, #7, and #8 have no rear cable. Keystones #9 to #11 are empty on
   both sides.
4. **The far end of the fiber trunk is not documented.** The trunk
   leaves Panel A #12. Record the rack, the device, and the port at the
   far end. The far end needs an SFP+ optic. An LC fiber cannot connect
   to an RJ45 port.
5. **There is no power distribution.** The plan has no PDU (power
   distribution unit) and no power cables. The maximum load is 995.5 W.

### Unclear items

1. **The U7 part is not identified.** See the note in
   [Components](#components).
2. **The EliteDesk generations are not known.** Record the generation
   of each node, and the host names of U12 to U15.
3. **The Raspberry Pi model and role are not known.** Record the model
   and the role of each board. The boards get power from the switch
   only if they have a PoE HAT. Otherwise, they need a USB-C power
   supply.
4. **NAS 1 and NAS 2 are outside Rack 1.** Record their rack. The Mac
   Mini is in [Rack 2](rack-2-nas.md).
5. **Some devices from the old README port map are not in a rack yet.**
   The root README had a port map before the rack documents. That map
   is removed. These devices from it are not in Rack 1. Add them to the
   document for their rack:

   - UniFi Cloud Gateway Fiber: WAN, a U7 Lite access point, two NAS
     2.5GbE links, and two links to the core switch.
   - Three Pi-hole hosts and a Home Assistant host. The old map put them
     on ports 1–4 of the Flex 2.5GbE PoE switch. In Rack 1, ports 1–8
     of that switch go to the eight Raspberry Pi boards.
   - A UniFi Flex Mini switch for the Talos-01 to Talos-04 onboard NICs.
   - Talos-01 to Talos-04: one onboard NIC, one 2.5GbE expansion NIC, and
     one 2.5GbE USB NIC each.

### Not standard

1. **The U9 memory does not agree with the live node.** The builder
   plan gives U9 one 8 GB module (single-channel). helium (U9) reports
   15.5 GiB, the same as neon and argon. Correct the RAM for U9.

## 3D-printed mounts

| Part | Model |
| ---- | ----- |
| Rack frame | [KWS Rack v.2 (MakerWorld #2139130)](https://makerworld.com/en/models/2139130-kws-rack-v-2-heavy-duty-10-inch-homelab-rack) |
| USW-Pro-XG-8-PoE | [10-inch 1U mount (Printables search)](https://www.printables.com/search/models?q=USW+Pro+XG+8+PoE+10+inch+rack) |
| USW-Flex-2.5G-8 and USW-Flex-2.5G-8-PoE | [10-inch 1U mount (MakerWorld search)](https://makerworld.com/en/search/models?keyword=10+inch+rack+flex+2.5g+8) |
| HP EliteDesk 800 Mini (× 7) | [10-inch 1U mount (Printables search)](https://www.printables.com/search/models?q=10+inch+rack+hp+elitedesk+mini) |
| HP EliteDesk Flex IO 2.5GbE port plate (× 7) | Not recorded (see [To do](#to-do)) |
