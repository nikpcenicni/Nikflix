# Rack 2: NAS

Rack 2 is the NAS (network-attached storage) rack. It holds a Mac Mini
M4, a Minisforum MS-03, three 8-bay drive shelves, one ATX power supply,
and one SAS expander. The rack has 24 drive bays in total. Rack 2 is one of three physical racks. See
[README.md](README.md) for the other racks and for the links between
racks.

[To do](#to-do) and [Known gaps](#known-gaps) list the items that are
missing or unclear.

## Summary

| Item | Value |
| ---- | ----- |
| Frame | TBD (10-inch) |
| Height in use | 15U (2U Mac Mini + 2U MS-03 + 2U PSU + 3 × 3U shelves) |
| Drive bays | 24 (3 shelves × 8 bays), Dell drive sleds |
| Drives | TBD |
| SAS expander | Adaptec AEC-82885T, 36 ports, 12 Gb/s SAS / 6 Gb/s SATA |
| Power supply | ATX PSU in a 2U mount, with a front power button |
| Drive cooling | Fan controller for the drive shelf fans |
| Hosts | Mac Mini M4, Minisforum MS-03 |
| Storage host | Minisforum MS-03 with an LSI 9400-16e SAS HBA |

## Rack elevation

Front view. U1 is at the top. The U5–U6 mount holds items on the front
and on the rear. The positions of the
other items are not confirmed. Shelves are numbered from the top.

```text
      +------------------------------------------------+
 U1   | + Apple Mac Mini M4 (2U 3D-printed mount)      |
 U2   | +   10GbE -> Rack 1, core port 1               |
 U3   | + Minisforum MS-03 (2U mount)                  |
 U4   | +   LSI 9400-16e HBA -> SAS expander           |
 U5   | + Front: power button, shelf fan controller    |
 U6   | + Rear: ATX power supply, SAS expander         |
 U7   | + Shelf 1: 8-bay drive mount, Dell sleds       |
 U8   | |   drives 1-8                                 |
 U9   | +                                              |
 U10  | + Shelf 2: 8-bay drive mount, Dell sleds       |
 U11  | |   drives 9-16                                |
 U12  | +                                              |
 U13  | + Shelf 3: 8-bay drive mount, Dell sleds       |
 U14  | |   drives 17-24                               |
 U15  | +                                              |
      +------------------------------------------------+
```

## Logical connectivity

The diagram shows the data links (solid) and the power and control
links (dotted).
Dashed links are not connected or not documented yet. Gray boxes are devices
outside Rack 2.

```mermaid
flowchart LR
    core["Rack 1 · core switch<br/>USW-Pro-XG-8-PoE"]
    mac["U1–U2 · Mac Mini M4"]
    ms03["U3–U4 · Minisforum MS-03<br/>LSI 9400-16e HBA"]
    exp["U5–U6 rear · Adaptec AEC-82885T<br/>SAS expander"]
    psu["U5–U6 rear · ATX PSU"]
    btn["U5–U6 front · power button"]
    fan["U5–U6 front · fan controller"]

    s1["U7–U9 · Shelf 1<br/>drives 1–8"]
    s2["U10–U12 · Shelf 2<br/>drives 9–16"]
    s3["U13–U15 · Shelf 3<br/>drives 17–24"]

    mac ---|"10GbE · Rack 1 Panel A #1 · core port 1"| core
    ms03 -.-|"network · not documented"| core
    ms03 ---|"HBA ports 0–1 to expander external 1–2<br/>2 × SFF-8644 · 8 lanes · 12 Gb/s"| exp

    exp ---|"SFF-8643 #1–#2 · 8 lanes"| s1
    exp ---|"SFF-8643 #3–#4 · 8 lanes"| s2
    exp ---|"SFF-8643 #5–#6 · 8 lanes"| s3

    psu -..-|"auxiliary power"| exp
    psu -..-|"drive power"| s1
    psu -..-|"drive power"| s2
    psu -..-|"drive power"| s3
    btn -..-|"PS_ON"| psu
    psu -..-|"fan power"| fan
    fan -..-|"shelf fans"| s1
    fan -..-|"shelf fans"| s2
    fan -..-|"shelf fans"| s3

    classDef external fill:#eeeeee,stroke:#888888,color:#333333
    class core external
```

## Components

| U | Component | Mount |
| - | --------- | ----- |
| Frame | TBD | — |
| U1–U2 | Apple Mac Mini M4 | 3D-printed 2U mount |
| U3–U4 | Minisforum MS-03 with LSI 9400-16e HBA | 2U mount |
| U5–U6 | Front: power button and fan controller for the drive shelves. Rear: ATX power supply and SAS expander. | 2U mount |
| U7–U9 | Shelf 1: 10-inch 3U 8-bay drive mount with Dell sleds | 3D-printed |
| U10–U12 | Shelf 2: 10-inch 3U 8-bay drive mount with Dell sleds | 3D-printed |
| U13–U15 | Shelf 3: 10-inch 3U 8-bay drive mount with Dell sleds | 3D-printed |
| U5–U6 (rear) | Adaptec AEC-82885T SAS expander (part 2283400-R, Lenovo FRU 00LF095) | In the PSU mount |

### Hosts

| U | Host | Host name | Role | Network |
| - | ---- | --------- | ---- | ------- |
| U1–U2 | Apple Mac Mini M4 | TBD | Jellyfin hardware transcoding (see [media-stack.md](../reference/architecture/media-stack.md)) | 10GbE to Rack 1, core port 1 |
| U3–U4 | Minisforum MS-03 | TBD | Storage host. Its LSI 9400-16e HBA connects to the SAS expander. | TBD |

> **Note:** Rack 1 lists the Mac Mini link as 10GbE. The Mac Mini M4
> has 10GbE only as a build option. Make sure that this unit has it.

### SAS HBA

The MS-03 holds an LSI 9400-16e (Broadcom HBA 9400-16e). It is an HBA,
not a RAID controller. The operating system on the MS-03 sees each drive
directly.

| Item | Value |
| ---- | ----- |
| Host interface | PCIe 3.1 x8 (about 63 Gb/s usable) |
| Ports | 16 lanes on 4 × SFF-8644 external connectors, 4 lanes each |
| Speed | 12 Gb/s SAS, 6 Gb/s SATA |
| In use | Ports 0 and 1 → expander external connectors 1 and 2 (8 lanes) |
| Free | Ports 2 and 3 (8 lanes), for a second expander or shelf |

The SAS side gives 8 × 12 Gb/s = 96 Gb/s. The PCIe 3.1 x8 slot limits
the total to about 63 Gb/s. This is more than 24 hard disk drives can
use. It can limit 24 SSDs.

### SAS expander

The Adaptec AEC-82885T is a SAS expander, not a RAID controller. It
connects many drives to one SAS HBA (host bus adapter) or RAID
controller. The RAID or the software storage layer runs on the host.

The MS-03 is the host. See [SAS HBA](#sas-hba).

| Item | Value |
| ---- | ----- |
| Ports | 36 lanes: 24 internal lanes for drives, 4 internal lanes for a host, 8 external lanes |
| Internal connectors | SFF-8643 (Mini-SAS HD), 4 lanes each |
| External connectors | 2 × SFF-8644 (Mini-SAS HD), 4 lanes each |
| Speed | 12 Gb/s SAS, 6 Gb/s SATA |
| Form factor | Low-profile PCIe card. The PCIe slot supplies power only. |
| Power | Auxiliary power connector or PCIe slot. Less than 25 W. |

> **Note:** Sources do not agree on the auxiliary power connector type
> or on the PCIe lane count (x4 or x8). Examine the card before you buy
> a power adapter.

The connector numbers in this document (SFF-8643 #1 to #6) are logical.
Record the real port labels from the card.

## Drive map

Each SFF-8643 connector carries 4 lanes. One lane connects to one drive.
Thus, each shelf uses two connectors.

| Expander connector | Lanes | Shelf | Drives |
| ------------------ | ----- | ----- | ------ |
| SFF-8643 #1 | 4 | Shelf 1 | 1–4 |
| SFF-8643 #2 | 4 | Shelf 1 | 5–8 |
| SFF-8643 #3 | 4 | Shelf 2 | 9–12 |
| SFF-8643 #4 | 4 | Shelf 2 | 13–16 |
| SFF-8643 #5 | 4 | Shelf 3 | 17–20 |
| SFF-8643 #6 | 4 | Shelf 3 | 21–24 |
| SFF-8643 host port | 4 | — | Not used |
| SFF-8644 external 1 | 4 | — | MS-03 HBA port 0 |
| SFF-8644 external 2 | 4 | — | MS-03 HBA port 1 |

| Drive | Shelf | Bay | Model | Capacity | Serial |
| ----- | ----- | --- | ----- | -------- | ------ |
| 1–8 | Shelf 1 | 1–8 | TBD | TBD | TBD |
| 9–16 | Shelf 2 | 1–8 | TBD | TBD | TBD |
| 17–24 | Shelf 3 | 1–8 | TBD | TBD | TBD |

## Cable schedule

| # | Medium | From | To | Purpose |
| - | ------ | ---- | -- | ------- |
| 1 | SFF-8643 to 4 × drive breakout | Expander SFF-8643 #1 | Shelf 1, drives 1–4 | Data |
| 2 | SFF-8643 to 4 × drive breakout | Expander SFF-8643 #2 | Shelf 1, drives 5–8 | Data |
| 3 | SFF-8643 to 4 × drive breakout | Expander SFF-8643 #3 | Shelf 2, drives 9–12 | Data |
| 4 | SFF-8643 to 4 × drive breakout | Expander SFF-8643 #4 | Shelf 2, drives 13–16 | Data |
| 5 | SFF-8643 to 4 × drive breakout | Expander SFF-8643 #5 | Shelf 3, drives 17–20 | Data |
| 6 | SFF-8643 to 4 × drive breakout | Expander SFF-8643 #6 | Shelf 3, drives 21–24 | Data |
| 7 | TBD | PSU | Expander auxiliary power | Power |
| 8 | SATA power leads | PSU | Shelf 1, drives 1–8 | Power |
| 9 | SATA power leads | PSU | Shelf 2, drives 9–16 | Power |
| 10 | SATA power leads | PSU | Shelf 3, drives 17–24 | Power |
| 11 | SFF-8644 to SFF-8644 | MS-03 HBA port 0 | Expander SFF-8644 external 1 | Data |
| 12 | SFF-8644 to SFF-8644 | MS-03 HBA port 1 | Expander SFF-8644 external 2 | Data |
| 13 | TBD | Front power button | PSU 24-pin PS_ON | Control |
| 14 | TBD | PSU | Fan controller | Power |
| 15 | Fan leads | Fan controller | Shelf 1 fans | Power and speed control |
| 16 | Fan leads | Fan controller | Shelf 2 fans | Power and speed control |
| 17 | Fan leads | Fan controller | Shelf 3 fans | Power and speed control |

Use the breakout type that agrees with the drives. Use SFF-8643 to
4 × SFF-8482 for SAS drives. Use SFF-8643 to 4 × SATA for SATA drives.
The SFF-8482 breakout also accepts SATA drives.

## To do

- [ ] Record the rack frame and its height.
- [ ] Confirm the positions of the Mac Mini (U1–U2) and the MS-03 (U3–U4).
- [ ] Record the model links for the 3D-printed drive shelves and the
      PSU mount, in [3D-printed mounts](#3d-printed-mounts).
- [ ] Record the PSU model and its wattage.
- [ ] Record the fan controller model, and the fan model and count for
      each shelf.
- [ ] Record the cable types for cables 13 and 14.
- [ ] Record the host names and roles of the Mac Mini and the MS-03.
- [ ] Record the model link for the Mac Mini mount and the MS-03 mount.
- [ ] Record the drive model, capacity, and serial number for each bay.
- [ ] Record the real port labels on the expander.
- [ ] Confirm the HBA-to-expander cabling (cables 11 and 12). This
      document assumes HBA ports 0 and 1 to expander external 1 and 2.
- [ ] Record the lengths of cables 11 and 12.

## Known gaps

### Missing connections

1. **The MS-03 network links are not documented.** Record each NIC and
   the switch port that it connects to. Rack 1 core ports 6 to 8 go to
   Panel A #6 to #8, and those keystones have no rear cable.
2. **NAS 1 and NAS 2 are not identified.** Rack 1 core ports 2 and 3 go
   to "NAS 1" and "NAS 2". Record which device each one is (for
   example, the MS-03).
3. **There is no power distribution.** Record the PDU or the outlets
   for the PSU, the Mac Mini, and the MS-03.

### Unclear items

1. **The auxiliary power connector of the expander is not confirmed.**
   See the note in [SAS expander](#sas-expander).
2. **The drive power budget is not known.** 24 drives can pull a high
   current at spin-up. Make sure that the PSU can supply the 12 V and
   5 V spin-up current for all drives. Use staggered spin-up if the
   drives and the expander support it.

## 3D-printed mounts

| Part | Model |
| ---- | ----- |
| 10-inch 3U 8-bay drive shelf for Dell sleds (× 3) | Not recorded (see [To do](#to-do)) |
| 10-inch 2U ATX PSU mount | Not recorded (see [To do](#to-do)) |
| 10-inch 2U Mac Mini M4 mount | Not recorded (see [To do](#to-do)) |
| 10-inch 2U Minisforum MS-03 mount | Not recorded (see [To do](#to-do)) |
