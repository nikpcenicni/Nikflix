# Physical Hardware

This directory records the physical hardware for the lab. The lab uses
three 10-inch racks. Each rack has its own document. This page shows how
the racks connect to each other.

## Racks

| Rack | Role | Status | Document |
| ---- | ---- | ------ | -------- |
| 1 | Compute | Documented | [rack-1-compute.md](rack-1-compute.md) |
| 2 | NAS | Documented | [rack-2-nas.md](rack-2-nas.md) |
| 3 | TBD | Not documented | — |

## Links between racks

Rack 1 has four planned links out of the rack, all through Patch panel A
(U2). UniFi (2026-12-05) shows the Mac Mini link and the fiber trunk
up. Core ports 2 and 3 (NAS 1, NAS 2) are down. The corosync NICs of the
nodes also leave the rack, to the gateway's ports 1 to 3.

| Rack 1 end | Medium | Far end | Far-end rack |
| ---------- | ------ | ------- | ------------ |
| Panel A #1 rear (core port 1) | Cat6, 10G | Mac Mini M4 10GbE | Rack 2, U1–U2 |
| Panel A #2 rear (core port 2) | Cat6, 10G | NAS 1 10GbE | TBD |
| Panel A #3 rear (core port 3) | Cat6, 10G | NAS 2 10GbE | TBD |
| Panel A #12 rear, LC (core SFP+ 10) | Fiber trunk, 10G | UniFi Cloud Gateway Fiber, SFP+ 1 (UniFi, 2026-12-05) | TBD |

```mermaid
flowchart LR
    subgraph R1["Rack 1 · Compute"]
        xg["USW-Pro-XG-8-PoE<br/>core switch"]
    end
    subgraph R2["Rack 2 · NAS"]
        mac["Mac Mini M4"]
        ms03["Minisforum MS-03<br/>LSI 9400-16e HBA"]
        exp["SAS expander<br/>24 drive bays"]
    end
    subgraph R3["Rack 3 · not documented"]
        r3["?"]
    end
    nas1["NAS 1<br/>(not identified)"]
    nas2["NAS 2<br/>(not identified)"]
    gw["Cloud Gateway Fiber<br/>SFP+ 1"]

    xg ---|"fiber trunk · 10G"| gw
    xg ---|"core port 1 · 10G"| mac
    xg ---|"core port 2 · 10G"| nas1
    xg ---|"core port 3 · 10G"| nas2
    ms03 -.-|"not documented"| xg
    ms03 ---|"2 × SFF-8644 · 8 lanes SAS"| exp
```

When you identify NAS 1, NAS 2, and the far end of the fiber trunk,
move each one into the subgraph for its rack.

## Add a rack

1. Copy [rack-template.md](rack-template.md) to `rack-<number>-<role>.md`.
2. Fill in each section. Use the U number as the device ID (for example,
   "U9" or "EliteDesk U9").
3. Add the rack to the [Racks](#racks) table.
4. Add each link to another rack to the
   [Links between racks](#links-between-racks) table and diagram.
5. Update the far-end column in the rack document of the other rack.

## Conventions

- **Device ID:** the U number of the device in its rack. For a link to
  a different rack, write the rack number first: "Rack 2, U4".
- **Port numbers:** the numbers printed on the device.
- **Patch panel keystones:** "Panel A #5". Say which side: front and rear,
  or switch side and node side.
- **Link speed:** the speed that the two ends agree on. It is the lower
  speed of the two ports.
- **Cable numbers:** the numbers in the builder plan for that rack.
