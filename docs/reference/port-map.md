---
title: Port and VLAN map
description: Every network device, switch port, native VLAN and link, as UniFi shows them.
---

# Port and VLAN map

<p class="lead">Every UniFi device and switch port, its native VLAN, and
what is connected to it.</p>

!!! info "Source"
    Everything on this page comes from a read-only scan of the UniFi
    controller on **2026-12-05**, plus LLDP on the Proxmox nodes. UniFi
    cannot see patch panels or rack positions: those are on the rack
    pages ([Rack 1](../hardware/rack-1-compute.md),
    [Rack 2](../hardware/rack-2-nas.md)). The networks, DHCP, DNS,
    firewall and port forwards are on [Networking](networking.md).

## How to use this page

- **Native VLAN** is the untagged VLAN on the port. **Tagged** is
  *All* (UniFi's default: every other VLAN is tagged), *Block All*, or a
  list. Every Proxmox node port must be native, not tagged (see
  [why](../faq.md)).
- Household devices are described by type, not by name.
- When a cable or a port setting changes, scan UniFi again (or read
  *Devices → switch → Ports*), update the table, and add a line to the
  [change log](#change-log).

## VLAN summary

| VLAN | UniFi name | Subnet | Native on |
|---|---|---|---|
| 1 | Default | `192.168.1.0/24` | Switch uplinks, AP ports, gateway port 4, Pi-hole port |
| 10 | Management | `192.168.10.0/24` | Node `nic1` (`r1-mgmt` ports 1-6) |
| 20 | Primary | `192.168.20.0/24` | Household wired devices |
| 30 | IOT | `192.168.30.0/24` | Home Assistant, one media device |
| 50 | Internal | `192.168.50.0/24` | Mac mini (core port 1), `mercury` (gateway SFP+ 2) |
| 60 | DMZ | `192.168.60.0/24` | None (tagged on `mercury`'s link) |
| 100 | corosync | `10.10.100.0/24` | Node `nic0` (gateway ports 1-3) |
| 110 | storage (VLAN only) | `10.10.110.0/24` | Node `nic2` (`r1-storage` ports 1-3) |

Details (DHCP pools, DNS, mDNS) are in [Networking: VLANs](networking.md#vlans).

## Device inventory

### UniFi devices

| UniFi name | Model | MAC | Mgmt IP (VLAN 1) | Firmware | Uplink | Rack |
|---|---|---|---|---|---|---|
| UniFi Cloud Gateway Fiber (default name) | UCG-Fiber | `a8:9c:6c:84:2e:10` | gateway | UniFi OS 6.0.19 | WAN | Not in Rack 1 or 2 |
| `r1-core` | USW-Pro-XG-8-PoE | `8c:ed:e1:b0:4c:74` | `192.168.1.78` | 7.6.11 | Gateway SFP+ 1 (10G) | Rack 1, U1 |
| `r1-services` | USW-Flex-2.5G-8-PoE | `a8:9c:6c:0a:86:76` | `192.168.1.30` | 2.1.8 | Core SFP+ 1 (10G) | Rack 1, U3 |
| `r1-mgmt` | USW-Flex-2.5G-8 | `a8:9c:6c:80:84:20` | `192.168.1.149` | 2.1.8 | Core port 8 (10G) | Rack 1, U6 |
| `r1-storage` | USW-Flex-2.5G-8 | `a8:9c:6c:80:b8:da` | `192.168.1.183` | 2.1.8 | Core port 7 (10G) | Rack 1, U8 |
| `office-sw` | USW-Flex-2.5G-5 | `8c:ed:e1:12:5c:00` | `192.168.1.141` | 2.1.8 | `r1-services` port 8 (2.5G) | Not in Rack 1 or 2 |
| `livingroom-sw` | USW-Lite-8-PoE | `1c:6a:1b:9b:fa:c7` | `192.168.1.244` | 7.6.11 | `office-sw` port 2 (1G) | Not in Rack 1 or 2 |
| `ap-bedroom` | U7 Lite | `8c:30:66:3e:46:08` | `192.168.1.226` | 8.8.14 | Gateway port 4 (2.5G, PoE) | - |
| `ap-livingroom` | U6+ | `f4:e2:c6:6c:5c:f4` | `192.168.1.154` | 6.7.54 | `livingroom-sw` port 2 (PoE) | - |

Devices are named `<place>-<role>`, lowercase with hyphens (set
2026-12-05). `r1-` is Rack 1. UniFi sends the name in LLDP, so a node sees
for example `Port 1 r1-mgmt` on its `nic1`. `r1-storage` is the switch for
the nodes' third NIC (`nic2`), the storage network. The gateway keeps
its default name.

### Other hosts

| Host | What | Address | Connected to | Rack |
|---|---|---|---|---|
| helium, neon, argon | HP ProDesk 400 G5 Desktop Mini, Proxmox nodes | `192.168.10.10`, `.20`, `.30` | See [Proxmox node NICs](#proxmox-node-nics) | Rack 1, U9-U11 |
| krypton, xenon, radon, oganesson | HP EliteDesk 800 Mini (krypton and xenon: 800 G5), planned nodes | `192.168.10.40`-`.70` (planned) | Not connected | Rack 1, U12-U15 |
| `mercury` | Proxmox host for the servers outside the cluster (10G Silicom NIC) | `192.168.50.100` | Gateway SFP+ 2 | Not in Rack 1 or 2 |
| Mac mini M4 | Jellyfin | `192.168.50.155` (reserved) | Core port 1 (10G) | Rack 2, U1-U2 |
| Pi-hole | Raspberry Pi 5 (4 GB, PoE), LAN DNS | `192.168.1.127` (reserved) | Flex 2.5G 8 PoE port 2 | Rack 1, U4–U5, slot 2 |
| Pi-hole secondary × 2 (planned) | Raspberry Pi 5 (2 GB, PoE), backup LAN DNS | TBD (VLAN 1) | Flex 2.5G 8 PoE ports 3, 4 | Rack 1, U4–U5, slots 3–4 |
| Edge proxies × 3 (planned) | Raspberry Pi 5 (4 GB, PoE, microSD): Traefik and keepalived, the public reverse proxy only | TBD (VLAN 60) | Flex 2.5G 8 PoE ports 5–7 | Rack 1, U4–U5, slots 5–7 |
| Bambuddy Pi (planned) | Raspberry Pi 5 (8 GB, PoE; slicing needs 8 GB), Bambuddy (3D printer manager) | TBD | Flex 2.5G 8 PoE port 8 | Rack 1, U4–U5, slot 8 |
| Home Assistant | Raspberry Pi 4 (4 GB, PoE), home automation | `192.168.30.228` (DHCP) | Flex 2.5G 8 PoE port 1 | Rack 1, U4–U5, slot 1 |
| Minisforum MS-03 | Target NAS host | - | Not connected | Rack 2, U3-U4 |

VMs on `mercury` that the lab depends on: the OpenMediaVault NAS
(`192.168.50.105`), the legacy authentik host `auth1`
(`192.168.50.190`), and Nginx Proxy Manager (`192.168.60.20`, DMZ).

## Proxmox node NICs

Each node has three NICs, one network each, native (untagged),
because tagged sub-interfaces did not pass traffic (see
[why](../faq.md)).

| NIC | Hardware | Switch | Native VLAN | Network | Carries |
|---|---|---|---|---|---|
| `nic0` | 1GbE onboard (RTL8111) | Cloud Gateway Fiber, ports 1-3 | 100 | corosync | Corosync `link0` only |
| `nic1` / `vmbr0` | 2.5GbE M.2 adapter (RTL8125) | `r1-mgmt`, ports 1-3 | 10 | Management | Proxmox GUI/API/SSH, Talos VMs, Kubernetes, MetalLB, storage traffic, corosync `link1` fallback |
| `nic2` | USB 2.5GbE adapter (RTL8156) | `r1-storage`, ports 1-3 | 110 | storage | Storage between the Proxmox hosts |

### Per-node NICs

| Node | Slot | NIC | MAC | Switch and port | Native VLAN | Speed | IP | Verified |
|---|---|---|---|---|---|---|---|---|
| helium | U9 | `nic0` | `e8:d8:d1:4c:16:32` | Gateway port 1 | 100 | 1G | `10.10.100.10` | yes |
| helium | U9 | `nic1` / `vmbr0` | `00:e0:4c:68:14:73` | `r1-mgmt` port 1 | 10 | 2.5G | `192.168.10.10` | yes |
| helium | U9 | `nic2` | `00:e0:4c:68:01:59` | `r1-storage` port 1 | 110 | 2.5G | `10.10.110.10` | yes |
| neon | U10 | `nic0` | `e8:d8:d1:40:3f:0e` | Gateway port 2 | 100 | 1G | `10.10.100.20` | yes |
| neon | U10 | `nic1` / `vmbr0` | `00:e0:4c:68:19:f7` | `r1-mgmt` port 2 | 10 | 2.5G | `192.168.10.20` | yes |
| neon | U10 | `nic2` | `00:e0:4c:68:00:fb` | `r1-storage` port 2 | 110 | 2.5G | `10.10.110.20` | yes |
| argon | U11 | `nic0` | `04:0e:3c:9b:ab:a8` | Gateway port 3 | 100 | 1G | `10.10.100.30` | yes |
| argon | U11 | `nic1` / `vmbr0` | `00:e0:4c:68:14:87` | `r1-mgmt` port 3 | 10 | 2.5G | `192.168.10.30` | yes |
| argon | U11 | `nic2` | `00:e0:4c:68:01:20` | `r1-storage` port 3 | 110 | **1G** | `10.10.110.30` | yes |

Verified with LLDP from each NIC and with the UniFi port tables. To read
a node's NICs, run `ip -br link` and `ethtool -i <nic>` on the node, or
`cat /usr/local/lib/systemd/network/50-pmx-nic*.link`.

### Retired addresses

Ansible and Terraform no longer configure these. VLAN 80 is deleted in
UniFi.

| Use | Addresses |
|---|---|
| Node storage IPs (`pve_storage_ip`, VLAN 80) | `192.168.80.10`, `.20`, `.30` |
| Talos VM storage IPs (`development/terraform/locals.tf`) | `192.168.80.121`-`.126` |

## Per-switch port tables

Only ports that are up or have their own settings are listed. Other
ports are down, with UniFi's defaults.

### UniFi Cloud Gateway Fiber

| Port | Connected device | Native VLAN | Tagged | Speed |
|---|---|---|---|---|
| 1 | helium `nic0` | 100 (corosync) | Block All | 1G |
| 2 | neon `nic0` | 100 (corosync) | Block All | 1G |
| 3 | argon `nic0` | 100 (corosync) | Block All | 1G |
| 4 | `ap-bedroom` (U7 Lite, PoE) | 1 (Default) | All | 2.5G |
| 5 | No LAN device seen. Probably a WAN uplink (10G RJ45) | 1 (Default) | All | 10G |
| SFP+ 1 | `r1-core`, SFP+ 2 | 1 (Default) | All | 10G |
| SFP+ 2 | `mercury` (Proxmox host) and its VMs | 50 (Internal) | All (VLAN 60 is used for the DMZ VM) | 10G |

### `r1-core`: USW Pro XG 8 PoE (Rack 1, U1)

| Port | Connected device | Native VLAN | Tagged | Speed |
|---|---|---|---|---|
| 1 | Mac mini M4 (Rack 2) | 50 (Internal) | All | 10G |
| 7 | `r1-storage`, 10G uplink | 1 (Default) | All | 10G |
| 8 | `r1-mgmt`, 10G uplink | 1 (Default) | All | 10G |
| SFP+ 1 | `r1-services`, SFP+ uplink | 1 (Default) | All | 10G |
| SFP+ 2 | Cloud Gateway Fiber, SFP+ 1 | 1 (Default) | All | 10G |

Ports 2 to 6 are down. The rack page's builder plan puts NAS 1 and NAS 2
on ports 2 and 3, and the Flex switches on ports 4 and 5: UniFi shows
neither.

### `r1-mgmt`: USW Flex 2.5G 8 `a8:9c:6c:80:84:20` (Rack 1, U6)

| Port | Connected device | Native VLAN | Tagged | Speed |
|---|---|---|---|---|
| 1 | helium `nic1` (and its VMs) | 10 (Management) | All | 2.5G |
| 2 | neon `nic1` (and its VMs) | 10 (Management) | All | 2.5G |
| 3 | argon `nic1` (and its VMs) | 10 (Management) | All | 2.5G |
| 4-6 | Free (for krypton, xenon, radon) | 10 (Management) | All | - |
| 9 (10G uplink) | Core port 8 | 1 (Default) | All | 10G |

### `r1-storage`: USW Flex 2.5G 8 `a8:9c:6c:80:b8:da` (Rack 1, U8)

| Port | Connected device | Native VLAN | Tagged | Speed |
|---|---|---|---|---|
| 1 | helium `nic2` (storage) | 110 (storage) | Block All | 2.5G |
| 2 | neon `nic2` (storage) | 110 (storage) | Block All | 2.5G |
| 3 | argon `nic2` (storage) | 110 (storage) | Block All | 1G |
| 9 (10G uplink) | Core port 7 | 1 (Default) | All | 10G |

### `r1-services`: USW Flex 2.5G 8 PoE (Rack 1, U3)

| Port | Connected device | Native VLAN | Tagged | Speed |
|---|---|---|---|---|
| 1 | Home Assistant (`192.168.30.228`) | 30 (IOT) | All | 1G |
| 2 | Pi-hole (`192.168.1.127`) | 1 (Default) | All | 1G |
| 4 | Free (port set to Internal) | 50 (Internal) | All | - |
| 7 | Free | 1 (Default) | All | - |
| 8 | `office-sw`, port 5 | 1 (Default) | All | 2.5G |
| 10 (SFP+ uplink) | Core SFP+ 1 | 1 (Default) | All | 10G |

The plan puts the eight Raspberry Pis on ports 1 to 8 (slot N on port N).
Only slots 1 and 2 are in place. Before the other boards arrive:

- Set port 4 to VLAN 1 for the slot 4 Pi-hole. It is set to Internal now.
- Move `office-sw` off port 8. The slot 8 Bambuddy Pi needs that port.

See [Raspberry Pi hosts](../hardware/rack-1-compute.md#raspberry-pi-hosts).

### `office-sw`: USW Flex 2.5G 5 (household)

| Port | Connected device | Native VLAN | Tagged | Speed |
|---|---|---|---|---|
| 1 | Workstation | 20 (Primary) | All | 2.5G |
| 2 | `livingroom-sw`, port 1 | 1 (Default) | All | 1G |
| 3 | Free | 20 (Primary) | All | - |
| 5 | Uplink to `r1-services`, port 8 | 1 (Default) | All | 2.5G |

### `livingroom-sw`: USW-Lite-8-PoE (household)

| Port | Connected device | Native VLAN | Tagged | Speed |
|---|---|---|---|---|
| 1 | Uplink to `office-sw`, port 2 | 1 (Default) | All | 1G |
| 2 | `ap-livingroom` (U6+, PoE) | 1 (Default) | All | 1G |
| 4 | Speaker | 20 (Primary) | All | 100M |
| 5 | Game console | 20 (Primary) | All | 100M |
| 6 | Media device | 30 (IOT) | All | 1G |
| 7 | TV | 20 (Primary) | All | 100M |
| 3, 8 | Free | 20 (Primary) | All | - |

## Open items

- [x] Name the UniFi devices (done 2026-12-05: `r1-core`, `r1-mgmt`,
      `r1-storage`, `r1-services`, `office-sw`, `livingroom-sw`,
      `ap-bedroom`, `ap-livingroom`).
- [x] Rack positions of the two Flex switches: `r1-mgmt` at Rack 1 U6,
      `r1-storage` at U8 (2026-12-05).
- [ ] Confirm which WAN uses gateway port 5.
- [ ] Fix the gaps in [Networking: Known issues](networking.md#known-issues-unifi-scan-2026-12-05),
      (the LDAPS forward was deleted on 2026-12-06).
- [ ] Decide where the `nic0` (corosync) ports of krypton, xenon, radon,
      and oganesson go: the gateway has no free 1G ports.
- [x] Give `nic2` a job: the storage network, VLAN 110,
      `10.10.110.0/24` (nodes configured by Ansible, 2026-12-05).
- [x] Create the storage network in UniFi and move the `r1-storage` ports
      to it (2026-12-05). See [Set up the storage network](networking.md#set-up-the-storage-network).
- [ ] Fix argon's `nic2` link: 1G, the others are 2.5G. Check the cable.
- [x] helium RAM: one 16 GB module, like neon and argon (`dmidecode`,
      2026-12-06). The rack page is corrected.
- [ ] Record `mercury` (rack, hardware) and its VMs.
- [x] Record the Pi-hole and Home Assistant hardware (2026-12-05). See
      [Raspberry Pi hosts](../hardware/rack-1-compute.md#raspberry-pi-hosts).
- [x] Record the slot and role of each Raspberry Pi in Rack 1 (2026-12-05).
- [ ] Add the two planned Pi-hole secondaries (slots 3–4): reserve their
      addresses on VLAN 1, set port 4 to VLAN 1, and set up Nebula Sync.
- [x] Choose the DMZ boards: Raspberry Pi 5, 4 GB, microSD (2026-12-05).
- [x] Edge proxies without Kubernetes: Traefik and keepalived on three
      boards; the fourth becomes the Bambuddy Pi (2026-12-09).
- [ ] Build the edge proxies (slots 5–7): reserve VLAN 60 addresses for
      the three boards and the virtual IP, write the Ansible playbook,
      then move the WAN forward from Nginx Proxy Manager to the virtual
      IP.
- [ ] Set up the Bambuddy Pi (slot 8): move `office-sw` off port 8,
      reserve its address, move Bambuddy from `192.168.50.130`, and
      point its sign-in at the cluster authentik.
- [ ] Check the `r1-services` PoE budget in UniFi. The planned load is
      seven Raspberry Pi 5 boards and one Raspberry Pi 4.
- [ ] Follow the [VLAN migration](networking.md#migration-from-todays-unifi-setup):
      IoT on 30 and Guest on 41 (done 2026-12-06), household devices off
      VLAN 1, then the firewall zones in the 2026-12-31 maintenance window.
- [ ] **Delete the Pangolin `*.pcenicni.dev` wildcard CNAME** in
      Cloudflare. A dangling wildcard allows a subdomain takeover.
- [x] **Publish `auth`, `help` and `request.nikflix.ca`** (2026-12-05, see
      [Public cluster apps on nikflix.ca](networking.md#public-cluster-apps-on-nikflixca)):
      Cloudflare `A` records (DNS only), three Nginx Proxy Manager proxy
      hosts to `http://192.168.10.240:80`, and three Pi-hole local records
      to `192.168.60.20`. Helpdesk's login and site URL and Seerr's
      application URL are switched.
- [ ] Turn on **Force SSL** for the three `nikflix.ca` proxy hosts in
      Nginx Proxy Manager, and add Pi-hole local records for `help` and
      `request.nikflix.ca` (only `auth` has one).
- [ ] **Publish Jellyfin at `nikflix.ca`** (see
      [Inbound from the internet](networking.md#inbound-from-the-internet)):
      add a proxy host on Nginx Proxy Manager, the firewall rule once the
      DMZ is its own zone, and the `nikflix.ca` DNS records.

## Change log

| Date | Change |
|---|---|
| 2026-11-21 | Page created from the repo and the June 2026 README map |
| 2026-12-04 | Reconciled with the rack pages. helium, neon, and argon are Rack 1 U9–U11 |
| 2026-12-05 | Two NICs per node in code; VLAN 80 retired (deleted in UniFi) |
| 2026-12-05 | Added the planned client VLANs and the planned DMZ reverse proxy |
| 2026-12-05 | `nic2` kept (USB adapters, pinned by MAC). LLDP found the real ports. Talos VM reservations added, VLAN 10 DHCP pool `.130`-`.159`, AMP forward removed |
| 2026-12-05 | **Rewritten from a UniFi scan.** Every device, port, native VLAN and link now comes from UniFi and LLDP. Removed the builder-plan port tables (Flex A/B for corosync, core ports 4-5, eight Pis on the Flex PoE switch) and the June 2026 legacy map, which UniFi does not show. Added `mercury`, the household switches, both access points, and the WAN and LDAP forwards |
| 2026-12-05 | UniFi devices named by job: `r1-core`, `r1-mgmt`, `r1-storage` (the `nic2` switch), `r1-services`, `office-sw`, `livingroom-sw`, `ap-bedroom`, `ap-livingroom`. Checked in UniFi and with LLDP from the nodes |
| 2026-12-05 | `nic2` carries a new storage network: VLAN 110, `10.10.110.0/24`, cluster-only. Nodes configured (`10.10.110.10`, `.20`, `.30`); the UniFi network and the `r1-storage` port changes are still to do |
| 2026-12-05 | Rack positions confirmed: `r1-mgmt` at Rack 1 U6 (the top Flex), `r1-storage` at U8 |
| 2026-12-05 | Storage network live in UniFi: `storage`, VLAN 110, VLAN only. `r1-storage` ports 1-3 native 110, tagged Block All. Checked from the nodes: storage pings pass, no tagged or other-subnet frames on `nic2` |
