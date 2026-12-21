# Networking and port map

This page is the reference for every network, address, and physical
connection the lab uses. The
[Proxmox cluster architecture](architecture/proxmox.md) page explains
why the cluster network has this design.

!!! info "Source of truth"
    The current-state sections on this page come from a read-only scan of
    the UniFi controller on **2026-12-05** (UniFi Network 11.1.61, Cloud
    Gateway Fiber UniFi OS 6.0.19), and from LLDP and `tcpdump` on the
    Proxmox nodes. [Planned layout](#vlan-layout) is the target design.
    UniFi does not have it yet. When UniFi changes, scan it again and
    update this page. The per-port detail is on the
    [Port and VLAN map](port-map.md).

## VLANs

These are the networks configured in UniFi today (VLAN 110 since
2026-12-05; IoT moved to VLAN 30 and mDNS narrowed on 2026-12-06).

| VLAN | UniFi name | Subnet | DHCP pool | DNS handed out | mDNS | Carries |
|---|---|---|---|---|---|---|
| 1 | Default | `192.168.1.0/24` | `.6`-`.254` | Pi-hole, then `1.1.1.1` | Off | UniFi devices, Pi-hole `192.168.1.127` |
| 10 | Management | `192.168.10.0/24` | `.130`-`.159` | Pi-hole, then `1.1.1.1` | Off | Proxmox hosts (`nic1`), Talos VMs, Kubernetes, MetalLB, storage traffic, corosync `link1` |
| 20 | Primary | `192.168.20.0/24` | `.6`-`.254` | Pi-hole, then `1.1.1.1` | On | Household computers, phones, TVs |
| 30 | IOT | `192.168.30.0/24` | `.100`-`.254` | Pi-hole, then `1.1.1.1` | On | Smart-home devices, Home Assistant (`192.168.30.228`, DHCP) |
| 50 | Internal | `192.168.50.0/24` | `.6`-`.95` | Pi-hole, then `1.1.1.1`; domain `lab.pcenicni.dev` | Off | Servers outside the cluster: the `mercury` Proxmox host and its VMs (OMV NAS, legacy authentik, legacy media stack), Mac mini |
| 41 | Guest | `192.168.41.0/24` | `.100`-`.254` | Gateway | Off | Guest Wi-Fi. *Isolate Network* on, Hotspot zone, client device isolation on the SSID |
| 60 | DMZ | `192.168.60.0/24` | `.6`-`.254` | Pi-hole, then `1.1.1.1` | Off | Nginx Proxy Manager `192.168.60.20` (public reverse proxy) |
| 100 | corosync | `10.10.100.0/24` (set on the hosts) | VLAN only: no gateway, no DHCP | - | Off | Proxmox cluster heartbeat (`link0`, `nic0`). Not routed since 2026-12-06 |
| 110 | storage | `10.10.110.0/24` (set on the hosts) | VLAN only: no gateway, no DHCP | - | - | Storage traffic between the Proxmox hosts (`nic2`). See [Set up the storage network](#set-up-the-storage-network) |

- VLAN 40 is in use by the **Ebox** WAN, so no LAN network can use it.
  Guest is on VLAN 41 (since 2026-12-06). VLAN 80 (storage) is deleted.
- mDNS: the gateway's mDNS proxy covers only Primary (20) and IOT (30)
  (*Settings → Networks → Gateway mDNS Proxy*, Custom).
- *Auto-Scale Network* is off for Management (VLAN 10), IOT and Internal,
  so their DHCP ranges can be edited. It is on for the other networks.
- Every network has internet access on and a gateway address at `.1`,
  except corosync and storage. Both are VLAN-only networks (UniFi Router
  setting *Third-party Gateway*): not routed, so no other VLAN can reach
  them.
- DNS: every network with DHCP hands out Pi-hole first and `1.1.1.1` as
  the backup (since 2026-12-06), until the two Pi-hole secondaries exist.
  Clients do not use the second server only as a fallback: some lookups
  go to `1.1.1.1` while Pi-hole is up. Those lookups skip ad-blocking,
  cannot resolve `*.lab.pcenicni.dev`, and get the WAN IP for the
  `nikflix.ca` names.

!!! danger "Domain name: only Internal has `lab.pcenicni.dev`"
    The network's *Domain Name* becomes the clients' DNS search domain.
    Pi-hole answers every `*.lab.pcenicni.dev` name with Traefik
    (`192.168.10.240`). Never set `lab.pcenicni.dev` on Management
    (VLAN 10): Kubernetes copies the nodes' search domains into every pod,
    and pods try the search domains first, so `api.github.com` would
    resolve to Traefik and pods would lose their internet access. Leave the
    domain empty on every network except Internal (50). If you want
    device names, use `home.arpa` with conditional forwarding in Pi-hole.
- Two WAN connections: **Ebox** (PPPoE on VLAN 40, primary) and
  **Internet 2** (DHCP).

!!! warning "Native VLANs, not tagged trunks"
    Every Proxmox node port sends and expects **untagged** frames. Set
    each port's native VLAN in UniFi. Do not configure `nic0.100` or
    `nic1.10` sub-interfaces on the node; tagged sub-interfaces come up
    but pass no traffic. Confirm with `tcpdump -e -i nic0` before you
    change this.

### Wi-Fi

`ap-bedroom` (U7 Lite, gateway port 4) and `ap-livingroom` (U6+, on `livingroom-sw`) broadcast
the SSIDs.

| SSID | Network | Security | Bands |
|---|---|---|---|
| Household SSID | Primary (20) | WPA2 | 2.4 and 5 GHz |
| IoT SSID | IOT (30) | WPA2 | 2.4 GHz |
| Printer SSID (hidden) | Internal (50) | WPA2 | 2.4 GHz |

### Networks per node

Each node has three NICs, and each port carries one native VLAN. So the
cluster uses three networks:

- **Corosync (VLAN 100) on the 1GbE NIC.** Corosync needs low and steady
  latency, not bandwidth. A dedicated link with no other traffic gives it
  that. If the link fails, corosync falls back to `link1` on VLAN 10.
- **Management, VMs and Kubernetes (VLAN 10) on the 2.5GbE M.2 NIC.**
  This link needs bandwidth. The Talos VMs' storage traffic (NFS to the
  NAS) also uses it for now.
- **Storage between the hosts (VLAN 110) on the USB 2.5GbE NIC
  (`nic2`).** Cluster-only like corosync: no gateway, no DHCP. Only the
  Proxmox hosts are on it for now (`10.10.110.10`, `.20`, `.30`). When the
  VMs or the NAS join, `nic2` becomes a bridge (`vmbr1`).

### Storage traffic and the NAS

| Storage | Network | Path from the nodes |
|---|---|---|
| Interim NAS (OpenMediaVault VM on `mercury`, `192.168.50.105`) | VLAN 50 (Internal) | Routed through the Cloud Gateway Fiber |
| Target NAS (Minisforum MS-03, [Rack 2](../hardware/rack-2-nas.md)) | VLAN 10 (planned) | Same subnet as the nodes. No routing |
| Between the Proxmox hosts | VLAN 110 (storage) | Node to node on `r1-storage`, `nic2`. No routing |
| Longhorn replication (not deployed) | VLAN 110 when the VMs join it; VLAN 10 until then | Node to node |

Put the target NAS on VLAN 10. Then NFS traffic stays on the switches
and does not pass the gateway's routing or its Intrusion Prevention
System (IPS). The IPS once blocked NFS from one node to the interim NAS,
and on 2026-12-05 it blocked SSH from VLAN 20 to a VLAN 50 host after a
burst of connections.

### Firewall today

UniFi uses the zone-based firewall. **All the internal networks except
Guest are in one zone, "Internal"**, so traffic between those VLANs is
allowed. Guest (41) is in the "Hotspot" zone (since 2026-12-06). The two
WANs are in the "External" zone. The DMZ and VPN zones have no networks.
The other zones are planned for the maintenance window: see
[Firewall zones (maintenance window)](#firewall-zones-maintenance-window).

Custom policies:

| Policy | Action | From | To | State |
|---|---|---|---|---|
| Wireguard | Allow | External | `192.168.10.244` UDP 51820 | On |
| Allow HTTPS Traffic | Allow | DMZ zone, port 443 | Internal | On, but no effect: the DMZ zone has no networks |
| (block one service port) | Block | A server on Internal (`192.168.50.130`), port 990 | A household device on Primary, port 990 | On |
| (block a TV's internet access) | Block | One TV, by MAC | External | On |
| (block a TV's ad traffic) × 2 | Block | One TV, by MAC | External, web | Off |

## Remote access (VPN)

Two VPNs reach the lab. Both need lab names (`*.lab.pcenicni.dev`) to
resolve. Only the Pi-hole (`192.168.1.127`) knows them: public DNS does
not, and the UniFi gateway answers NXDOMAIN (it has one lab record,
`openmediavault`).

| VPN | Clients | DNS the clients use | What makes lab names work |
|---|---|---|---|
| UniFi Teleport (WiFiman app) | `192.168.3.0/24`, "Vpn" zone (allowed to Internal) | The gateway | A gateway DNS record of type *Forward Domain*: `lab.pcenicni.dev` → `192.168.1.127` |
| WireGuard (wg-easy, `wg.lab.pcenicni.dev`) | `10.8.0.0/24`, NAT to the node's address | The Pi-hole (`WG_DEFAULT_DNS`) | Nothing else. Download the config again after a DNS change. The port forward exists, and a peer connected on 2026-12-05 |

NetBird (`netbird.nikflix.ca`) is not a third VPN to the lab LAN. It
has no routing peer, so its peers reach only other peers (today, the
family NAS). See [NetBird](../services/netbird.md).

Port forwards on the gateway:

| Name | Protocol | WAN port | To | State |
|---|---|---|---|---|
| http | TCP | 80 | `192.168.60.20:80` (Nginx Proxy Manager) | On |
| https | TCP | 443 | `192.168.60.20:443` (Nginx Proxy Manager) | On |
| Wireguard | TCP/UDP | 51820 | `192.168.10.244:51820` (wg-easy) | On |
| NetBird STUN | UDP | 3478 | `192.168.10.242:3478` (NetBird relay STUN) | To add, not checked. See [NetBird](../services/netbird.md#unifi) |

## VLAN layout

This is the **planned** layout. Most of it is not in UniFi yet. See
[Migration from today's UniFi setup](#migration-from-todays-unifi-setup)
for the steps.

### Rules

| VLAN IDs | Zone | Rule |
|---|---|---|
| 1 | Infrastructure | Network equipment and shared infrastructure services only (UniFi devices, Pi-hole). No user devices |
| 10-19 | Lab | The Proxmox cluster, its VMs, Kubernetes, and storage the cluster uses |
| 20-49 | Clients | User devices, most trusted first: 20 trusted, 30 restricted (IoT), 41 untrusted (guest). Do not use 40: the Ebox WAN uses it |
| 50-69 | Servers | Servers outside the cluster (50), then services exposed to the internet (60) |
| 100+ | Cluster-only | Networks that only cluster nodes use. Not routed, no DHCP |

Each subnet is `192.168.<VLAN>.0/24`, except the cluster-only networks,
which use `10.10.<VLAN>.0/24`. On every subnet, `.1` is the gateway,
`.2`-`.99` is for static addresses and DHCP reservations, and `.100`-`.254`
is the DHCP pool. VLAN 10 keeps its own pool (`.130`-`.159`, see
[IP address plan](#ip-address-plan)), and VLAN 100 has no DHCP.

### Migration from today's UniFi setup

VLAN 10 and VLAN 100 do not change: renumbering them means new addresses
for the whole cluster. Do the steps in this order:

1. **Move IoT to VLAN 30**, `192.168.30.0/24`. Done 2026-12-06: the
   existing IOT network was changed to VLAN 30 and the new subnet. Wi-Fi
   devices move on their next DHCP lease (up to a day). Home Assistant
   is on `192.168.30.228` by DHCP: give it a fixed-IP reservation below
   `.100` (for example `.33`), and update the IP addresses that its
   integrations and the *IoT Only* network list use.
2. **Create VLAN 41 (Guest)**, `192.168.41.0/24`, with UniFi guest
   isolation and a guest SSID. Done 2026-12-06. Do not use VLAN 40: the
   Ebox WAN uses it.
3. **Move household devices off VLAN 1.** Set the switch port profiles of
   wired household devices to Primary (VLAN 20). Keep UniFi devices and
   Pi-hole on VLAN 1.
4. **Create the firewall zones and rules** in
   [Access between networks](#access-between-networks). Planned for the
   maintenance window of 2026-12-31 to 2027-01-02: follow
   [Firewall zones (maintenance window)](#firewall-zones-maintenance-window).

VLAN 80 (Storage) was step 3 of the old list. It is deleted (done by
2026-12-05).

### Client networks

| Network | VLAN | Subnet | DNS | SSID |
|---|---|---|---|---|
| Primary | 20 | `192.168.20.0/24` | Pi-hole `192.168.1.127` | Household SSID, WPA3 |
| IoT | 30 | `192.168.30.0/24` | Pi-hole `192.168.1.127` | IoT SSID, WPA2/WPA3, 2.4 GHz enabled |
| Guest | 41 | `192.168.41.0/24` | Gateway | Guest SSID, WPA2/WPA3 |

### Access between networks

Planned zone-based rules. Today all internal networks are in one zone
(see [Firewall today](#firewall-today)). Return traffic for an allowed
connection is always allowed. VLAN 100 will not be routed, so it is not
in the table.

| From \ To | Internet | Infra (1) | Mgmt (10) | Primary (20) | IoT (30) | Guest (41) | Internal (50) | DMZ (60) |
|---|---|---|---|---|---|---|---|---|
| **Infra (1)** | Allow | - | Block | Block | Block | Block | Block | Block |
| **Mgmt (10)** | Allow | Allow | - | Block | Allow | Block | Allow (NFS) | Allow |
| **Primary (20)** | Allow | DNS only | Lab services only | - | Allow | Block | Allow (SMB) | Allow |
| **IoT (30)** | Allow | DNS only | Block | Block | - | Block | Block | Block |
| **Guest (41)** | Allow | Block | Block | Block | Block | - | Block | Block |
| **Internal (50)** | Allow | DNS only | Block | Block | Block | Block | - | Block |
| **DMZ (60)** | Allow | DNS only | Published services only | Block | Block | Block | Block | - |

- **Lab services only** means Traefik `192.168.10.240` (80, 443) and
  Jellyfin on the Mac mini. To manage Proxmox, Talos, or UniFi from
  Primary, use the WireGuard VPN, or make the rule match only your admin
  devices.
- **Mgmt (10) to Internal (50)** carries NFS from the Talos VMs to the
  interim NAS. Keep the IPS detection exclusion for this path (see
  [Storage traffic and the NAS](#storage-traffic-and-the-nas)).
- **Mgmt (10) to IoT (30)** lets Home Assistant control IoT devices, if it
  runs in the cluster. IoT cannot start a connection to any private
  network.
- **DMZ (60)** holds the public reverse proxy. **Published services
  only** means one rule per public service, from the proxy's address to
  that service's address and port. Nothing else in the DMZ can start a
  connection to a private network. See
  [Inbound from the internet](#inbound-from-the-internet).
- **Guest (41)** uses UniFi guest isolation and client device isolation.
  It does not use Pi-hole, so it never sees the `*.lab.pcenicni.dev`
  wildcard.
- **mDNS:** turn on the mDNS reflector for VLANs 20 and 30 only, so
  Primary devices can find cast and AirPlay targets on IoT.
- **Jellyfin exceptions:** the Mac mini (Internal, 50) uses two services
  in the cluster (Mgmt, 10): the Dispatcharr tuner and the cluster
  authentik LDAP. The table blocks Internal to Mgmt, so these two need
  their own allow rules.

### Firewall zones (maintenance window)

Do this during the planned maintenance window, **2026-12-31 to
2027-01-02** (the *Server move and new sign-in* window in
`maintenance.yaml`). A wrong rule can stop Jellyfin, DNS, or the public
sites, and users already expect downtime in that window.

#### Before the window

- [ ] Do [migration](#migration-from-todays-unifi-setup) step 3: no
      household devices on VLAN 1. When VLAN 1 becomes the Infra zone,
      devices on it cannot reach the other networks.
- [ ] Give your admin devices (laptop, desktop) fixed IPs on Primary.
      The *Admin devices to Lab* rule uses them.
- [ ] Make sure that the WireGuard VPN works from a phone on mobile data.
      VPN clients use a node's address on VLAN 10, so the VPN gets into
      Lab if a rule locks you out.
- [ ] Find the address and port of the cluster authentik LDAP:
      `kubectl get svc -A | grep LoadBalancer`.

#### 1. Create the zones

*Settings → Security → Firewall → Create Zone.* Do not add networks yet.

| Zone | Network | Type |
|---|---|---|
| `Infra` | Default (1) | New |
| `Lab` | Management (10) | New |
| `Trusted` | Primary (20) | New |
| `IoT` | IOT (30) | New |
| Hotspot | Guest (41) | Built-in. Done 2026-12-06 |
| `Servers` | Internal (50) | New |
| DMZ | DMZ (60) | Built-in |

Corosync (100) and storage (110) are not routed, so they need no zone.
At the end, the built-in Internal zone has no networks.

#### 2. Create the allow policies

*Firewall → Create Policy.* Keep *auto-allow return traffic* on. Custom
policies come before the zone defaults, so you add only the allows.

| Name | From | To |
|---|---|---|
| DNS to Pi-hole | Lab, Trusted, IoT, Servers, DMZ | Infra `192.168.1.127`, TCP/UDP 53 |
| Lab to Infra | Lab | Infra, all |
| Lab to IoT | Lab | IoT, all |
| Lab to NAS (NFS) | Lab | Servers `192.168.50.105`, TCP/UDP 111, 2049 |
| Lab to DMZ | Lab | DMZ, all |
| Trusted to Traefik | Trusted | Lab `192.168.10.240`, TCP 80, 443 |
| Admin devices to Lab | Trusted, admin device IPs only | Lab, all |
| Trusted to IoT | Trusted | IoT, all |
| Trusted to NAS (SMB) | Trusted | Servers `192.168.50.105`, TCP 445 |
| Trusted to Jellyfin | Trusted | Servers `192.168.50.155`, TCP 8096 |
| Trusted to DMZ | Trusted | DMZ, all |
| Jellyfin to Dispatcharr | Servers `192.168.50.155` | Lab `192.168.10.241`, TCP 9191 |
| Jellyfin to authentik LDAP | Servers `192.168.50.155` | Lab, the cluster authentik LDAP address and port |
| NPM to Traefik | DMZ `192.168.60.20` | Lab `192.168.10.240`, TCP 80 |
| NPM to Jellyfin | DMZ `192.168.60.20` | Servers `192.168.50.155`, TCP 8096 |
| NPM to legacy hosts | DMZ `192.168.60.20` | Servers, one rule for each host and port in [Legacy names](#legacy-names) that is still active |

The existing custom policies in [Firewall today](#firewall-today) stay.
Delete *Allow HTTPS Traffic* (DMZ to Internal): *NPM to Traefik* and the
other NPM rules replace it.

#### 3. Check the zone matrix

Compare each cell of the zone matrix with the table in
[Access between networks](#access-between-networks). Between the
internal zones, each cell must be **Block**, except the policies above.
To External must be **Allow**. If UniFi sets a pair of custom zones to
Allow, change it to Block.

#### 4. Move the networks

Add one network to its zone at a time, in this order. After each move,
do the checks, and look in *Insights → Flows* for blocked traffic that
you did not expect. If something breaks, move that network back to the
Internal zone. This undoes the change immediately.

| Order | Network to zone | Checks |
|---|---|---|
| 1 | IOT (30) to `IoT` | Home Assistant and smart devices work. Casting from a phone works |
| 2 | DMZ (60) to DMZ | `nikflix.ca`, `auth.nikflix.ca`, and the legacy names open from mobile data |
| 3 | Internal (50) to `Servers` | Jellyfin plays, Live TV works, sign-in works. The NAS shares mount from a laptop |
| 4 | Default (1) to `Infra` | DNS works on all networks. The UniFi devices stay online |
| 5 | Management (10) to `Lab` | Pods resolve names and mount NFS (`kubectl get pods -A` shows no new failures). ArgoCD syncs |
| 6 | Primary (20) to `Trusted` | `*.lab.pcenicni.dev` opens. From an admin device, Proxmox and `kubectl` work |

#### After the window

- [ ] Rewrite [Firewall today](#firewall-today) from a new UniFi scan.
- [ ] Mark [migration](#migration-from-todays-unifi-setup) step 4 done.
- [ ] Remove the one-zone row from
      [Known issues](#known-issues-unifi-scan-2026-12-05).

## IP address plan

### Proxmox nodes

The node addresses are static (set on the node, not by DHCP).

| Node | Location | Management (VLAN 10, `nic1` / `vmbr0`) | Corosync (VLAN 100, `nic0`) | Storage (VLAN 110, `nic2`) | Status |
|---|---|---|---|---|---|
| helium | Rack 1, U9 | `192.168.10.10` | `10.10.100.10` | `10.10.110.10` | Active, cluster founder |
| neon | Rack 1, U10 | `192.168.10.20` | `10.10.100.20` | `10.10.110.20` | Active |
| argon | Rack 1, U11 | `192.168.10.30` | `10.10.100.30` | `10.10.110.30` | Active |
| krypton | Rack 1, U12 | `192.168.10.40` | `10.10.100.40` | `10.10.110.40` | Planned |
| xenon | Rack 1, U13 | `192.168.10.50` | `10.10.100.50` | `10.10.110.50` | Planned |
| radon | Rack 1, U14 | `192.168.10.60` | `10.10.100.60` | `10.10.110.60` | Planned |
| oganesson | Rack 1, U15 | `192.168.10.70` | `10.10.100.70` | `10.10.110.70` | Planned |

### Talos VMs (development cluster)

Each VM has one NIC, on `vmbr0` (VLAN 10). The VMs get their addresses
from UniFi DHCP. Each has a **fixed-IP reservation** in UniFi (set
2026-12-05), so the address cannot change. `192.168.10.160` is also the
Kubernetes API endpoint in the Talos config.

| VM | VM ID | Host | Role | MAC | Management IP (reserved) |
|---|---|---|---|---|---|
| talos-dev-cp-helium | 201 | helium | control plane | `bc:24:11:91:7f:6f` | `192.168.10.160` |
| talos-dev-worker-helium | 202 | helium | worker | `bc:24:11:d2:cf:f8` | `192.168.10.236` |
| talos-dev-cp-neon | 203 | neon | control plane | `bc:24:11:1b:a4:48` | `192.168.10.12` |
| talos-dev-worker-neon | 204 | neon | worker | `bc:24:11:a2:9e:31` | `192.168.10.207` |
| talos-dev-cp-argon | 205 | argon | control plane | `bc:24:11:59:75:9b` | `192.168.10.41` |
| talos-dev-worker-argon | 206 | argon | worker | `bc:24:11:7e:80:90` | `192.168.10.65` |

These are not the `.121`-`.126` addresses that Terraform's outputs show.
If you rebuild a VM with a new MAC address, update its reservation.

**DHCP pool on VLAN 10:** `192.168.10.130`-`.159`. *Auto-Scale Network*
is off on the Management network, or UniFi locks the range. Everything
else in the subnet is reserved: nodes `.10`-`.70`, planned VMs
`.101`-`.126`, the Talos VMs above, and MetalLB `.240`-`.245`.

The production design reserves `192.168.10.101`-`.107`. See
[Talos and Kubernetes](architecture/talos.md#cluster-topology).

### Cluster and service addresses

| Address | What it is | Set in |
|---|---|---|
| `192.168.10.160:6443` | Kubernetes API endpoint for `dev-noble` | `talosctl gen config`. Cilium uses KubePrism (`localhost:7445`) instead |
| `192.168.10.240`-`.245` | MetalLB pool for `LoadBalancer` services | `argocd/dev/manifests/metallb-pool/` |
| `192.168.10.240` | Traefik ingress (every `*.lab.pcenicni.dev` host) | First address MetalLB assigns |
| `192.168.10.244` | WireGuard VPN (`wg.lab.pcenicni.dev`) | `argocd/dev/values/wireguard-values.yaml` |
| `192.168.10.242` | NetBird STUN (`netbird-relay-stun`, UDP 3478, `externalTrafficPolicy: Local`) | `argocd/dev/values/netbird-values.yaml` |
| `192.168.10.241` | Dispatcharr tuner for Jellyfin Live TV (`dispatcharr-tuner`, port 9191, Mac mini only) | `argocd/dev/values/dispatcharr-values.yaml` |

MetalLB answers ARP for its addresses from the node that holds them, so
UniFi can show `.244` against a Talos worker's MAC address.

### Other devices the cluster depends on

| Device | Address | Where | Why it matters |
|---|---|---|---|
| Pi-hole (primary) | `192.168.1.127` (reserved) | Flex 2.5G 8 PoE, port 2 | LAN DNS. Holds the `*.lab.pcenicni.dev` → `192.168.10.240` wildcard. Raspberry Pi 5, 4 GB, PoE |
| `mercury` (Proxmox host) | `192.168.50.100` | Cloud Gateway Fiber, SFP+ 2 (10G) | Runs the servers outside the cluster: the OMV NAS, legacy authentik, the legacy media stack, Nginx Proxy Manager, and others |
| Interim NAS (OpenMediaVault VM) | `192.168.50.105` (reserved) | VM on `mercury` | NFS exports `/export/media`, `/export/torrents`, `/export/usenet` for the media stack |
| Legacy authentik (`auth1`) | `192.168.50.190` | VM on `mercury` | Docker host for the legacy authentik and its LDAP outposts. Legacy apps (Komodo) still sign in through it. Jellyfin does not since 2026-12-05 |
| Nginx Proxy Manager | `192.168.60.20` (reserved) | VM on `mercury` | Public reverse proxy: WAN 80 and 443 go here |
| Mac mini | `192.168.50.155` (reserved, VLAN 50) | Core switch port 1 (10G) | Runs Jellyfin outside the cluster |
| Home Assistant | `192.168.30.228` (VLAN 30, DHCP; reservation to add) | Flex 2.5G 8 PoE, port 1 | Home automation. Raspberry Pi 4, 4 GB, PoE |
| Pi-hole (secondary × 2, planned) | TBD (VLAN 1) | Flex 2.5G 8 PoE, ports 3 and 4 | Backup LAN DNS. Raspberry Pi 5, 2 GB, PoE. Settings copied from the primary with Nebula Sync |
| Edge proxies (3 × Raspberry Pi 5 4 GB, planned) | TBD (VLAN 60), plus one virtual IP | Flex 2.5G 8 PoE, ports 5–7 | Public reverse proxy only (Traefik, keepalived). Replaces Nginx Proxy Manager |
| Bambuddy Pi (Raspberry Pi 5 8 GB, planned) | TBD | Flex 2.5G 8 PoE, port 8 | Bambuddy (3D printer manager). Replaces `192.168.50.130` |
| Minisforum MS-03 ([Rack 2](../hardware/rack-2-nas.md)) | TBD (VLAN 10 planned) | Not connected yet | Target NAS: 24-bay SAS shelves through an LSI 9400-16e HBA |

### Other DHCP reservations

UniFi also holds about 20 reservations for household devices and for
old servers. About 15 of them are stale: their devices are offline, or
their MAC belongs to something else now. See
[Known issues](#known-issues-unifi-scan-2026-12-05). The full list is in
UniFi (*Client Devices*, filter *Fixed IP*).

## Known issues (UniFi scan, 2026-12-05)

**Fixed on 2026-12-05:**

- The Talos VMs had no DHCP reservations, and the VLAN 10 pool
  (`.6`-`.254`) overlapped every reserved address, MetalLB included. Now
  reserved, and the pool is `.130`-`.159`.
- The `AMP` port forward (WAN 35000-65535) is removed. The `ldap`
  forward (WAN 386) is off.
- The DMZ handed out a DNS server that no longer exists
  (`192.168.50.30`). It now hands out Pi-hole.
- The corosync ports (gateway ports 1-3) are native corosync with all
  tagged VLANs blocked.
- The storage network (VLAN 110, VLAN only) exists, and the `r1-storage`
  ports carry only it, untagged.
- The `ldaps` (WAN 636) and `ldap` (WAN 386) port forwards to the legacy
  authentik are deleted (2026-12-06).
- Corosync (VLAN 100) is VLAN-only, not routed (2026-12-06). The network
  was deleted and created again: changing an existing network to
  *Third-party Gateway* keeps its old subnet, and the gateway keeps
  routing it. To do this again, move gateway ports 1-3 to the storage
  network for a moment (the nodes still reach each other there), delete
  and recreate the network as VLAN-only, VLAN 100, then move the ports
  back.
- Every network hands out Pi-hole, with `1.1.1.1` as the backup
  (2026-12-06).
- `nikflix.ca` in Cloudflare: the `*.nikflix.ca` wildcard is replaced by
  one CNAME per public name (2026-12-06).
- mDNS is off for Default and DMZ (2026-12-06). Only Primary and IOT
  have it.
- IoT moved from VLAN 40 to VLAN 30 (2026-12-06).
- The UniFi devices have names by job (`r1-core`, `r1-mgmt`,
  `r1-storage`, `r1-services`, ...). Before, both cluster Flex switches
  were called `USW Flex 2.5G 8`, which led to a change on the wrong
  switch.

**To fix later:**

| Issue | Why it matters | Fix |
|---|---|---|
| All VLANs are in one firewall zone ("Internal") | Nothing in [Access between networks](#access-between-networks) is enforced: IoT and the DMZ can reach Management and the NAS | Create the zones and rules in the maintenance window (2026-12-31 to 2027-01-02). See [Firewall zones (maintenance window)](#firewall-zones-maintenance-window) |
| Wi-Fi is WPA2 only; the printer SSID is on the server VLAN 50 | Weaker Wi-Fi security; printer on the server network | WPA3 (transition mode), move the printer to IoT. The guest SSID exists since 2026-12-06 |
| About 15 stale DHCP reservations | Old Talos VMs and old node addresses on VLANs 1 and 50. For example, "Krypton" `192.168.1.70` is helium's `nic0` MAC | Delete them |
| Argon's `nic2` links at 1 Gb/s | The others link at 2.5 Gb/s | Check the cable |
| Gateway port 5 has a 10G link, but UniFi shows no LAN device or client on it | It is the gateway's 10G RJ45 port, the usual WAN port on this model, so it is probably the Ebox or Internet 2 uplink | Confirm which WAN uses it, then record it |

## Physical port map

What UniFi and LLDP show. Rack positions come from the
[rack pages](../hardware/README.md). UniFi cannot confirm them.

```mermaid
graph TB
    WAN(("WAN · Ebox + Internet 2"))
    GW["UniFi Cloud Gateway Fiber"]
    Core["r1-core<br/>USW Pro XG 8 PoE"]
    FM["r1-mgmt<br/>USW Flex 2.5G 8"]
    FN["r1-storage<br/>USW Flex 2.5G 8"]
    FP["r1-services<br/>USW Flex 2.5G 8 PoE"]
    F5["office-sw<br/>USW Flex 2.5G 5"]
    LT["livingroom-sw<br/>USW-Lite-8-PoE"]
    U7["ap-bedroom<br/>U7 Lite"]
    U6["ap-livingroom<br/>U6+"]
    MER["Mercury · Proxmox host<br/>VLAN 50 + VMs"]
    MAC["Mac mini · Jellyfin"]
    subgraph nodes["helium · neon · argon"]
        N0["nic0 · 1GbE · corosync"]
        N1["nic1 · 2.5GbE · vmbr0"]
        N2["nic2 · USB 2.5GbE · storage"]
    end
    WAN --- GW
    GW ---|"SFP+ 1 ↔ SFP+ 2 · 10G"| Core
    GW ---|"SFP+ 2 · 10G"| MER
    GW ---|"port 4 · 2.5G"| U7
    GW ---|"ports 1–3 · native VLAN 100"| N0
    Core ---|"port 8 · 10G"| FM
    Core ---|"port 7 · 10G"| FN
    Core ---|"SFP+ 1 · 10G"| FP
    Core ---|"port 1 · 10G"| MAC
    FM ---|"ports 1–3 · native VLAN 10"| N1
    FN ---|"ports 1–3 · native VLAN 110"| N2
    FP ---|"port 8 · 2.5G"| F5
    F5 ---|"port 2 · 1G"| LT
    LT ---|"port 2"| U6
```

### Per-node cabling

Verified with LLDP on each node and with the UniFi port tables
(2026-12-05). Port N on each switch goes to the Nth node.

| Node | NIC | Hardware | Connects to | Native VLAN | Speed | Address |
|---|---|---|---|---|---|---|
| helium | `nic0` | 1GbE onboard | Cloud Gateway Fiber, port 1 | 100 | 1G | `10.10.100.10` |
| helium | `nic1` (`vmbr0`) | 2.5GbE M.2 adapter | `r1-mgmt`, port 1 | 10 | 2.5G | `192.168.10.10` |
| helium | `nic2` | USB 2.5GbE adapter | `r1-storage`, port 1 | 110 | 2.5G | `10.10.110.10` |
| neon | `nic0` | 1GbE onboard | Cloud Gateway Fiber, port 2 | 100 | 1G | `10.10.100.20` |
| neon | `nic1` (`vmbr0`) | 2.5GbE M.2 adapter | `r1-mgmt`, port 2 | 10 | 2.5G | `192.168.10.20` |
| neon | `nic2` | USB 2.5GbE adapter | `r1-storage`, port 2 | 110 | 2.5G | `10.10.110.20` |
| argon | `nic0` | 1GbE onboard | Cloud Gateway Fiber, port 3 | 100 | 1G | `10.10.100.30` |
| argon | `nic1` (`vmbr0`) | 2.5GbE M.2 adapter | `r1-mgmt`, port 3 | 10 | 2.5G | `192.168.10.30` |
| argon | `nic2` | USB 2.5GbE adapter | `r1-storage`, port 3 | 110 | 1G | `10.10.110.30` |

The node side of each link calls the gateway ports `eth0` to `eth2` in
LLDP; UniFi shows them as ports 1 to 3.

`nic2` carries the storage network. The `network` role pins the name
`nic2` to each adapter's MAC (`pve_nic_mac_overrides` in
`ansible/inventory/host_vars/`) and puts the storage address on it
(`pve_storage_ip`). The `r1-storage` ports carry only VLAN 110, untagged
(checked 2026-12-05: no tagged or other-subnet frames on `nic2`).

### Per-switch port assignments

Every switch port, its native VLAN, and what is connected to it is in
the [Port and VLAN map](port-map.md#per-switch-port-tables).

When you add `krypton`, `xenon`, `radon`, or `oganesson`, connect them
the same way: `nic0` to a free port with native VLAN 100 (the gateway
has no free 1G ports, so this needs a decision first), `nic1` to the next
port on `r1-mgmt` (native VLAN 10). `r1-mgmt` ports 4 to 6 are free.

### Set the corosync switch ports

!!! danger "Find the port with LLDP first"
    The corosync NICs are on the **gateway**, not on a Flex switch. "Port
    1" on `r1-mgmt` is helium's **management** link. On 2026-12-05 a
    change to that port cut helium and its two Talos VMs (including the
    Kubernetes API address `.160`) off VLAN 10 until it was reverted.

    Before you change a port, read which switch and port each NIC is on.
    UniFi devices send LLDP every 30 seconds:

    ```sh
    for n in nic0 nic1 nic2; do
      echo "$n: $(timeout 35 tcpdump -nn -v -i $n -c 1 'ether proto 0x88cc' 2>/dev/null \
        | grep -oP '(System Name|Port Description|Port ID) TLV.*: \K.*' | paste -sd' ')"
    done
    ```

    Never change the port of `nic1`: it carries management, the VMs, and
    corosync `link1`.

The ports of each node's 1GbE `nic0` must carry **only** the corosync
VLAN, **untagged**. This is the state in UniFi on 2026-12-05 (gateway
ports 1-3):

| UniFi port setting | Value |
|---|---|
| Native VLAN / Network | corosync (VLAN 100) |
| Tagged VLAN Management | Block All |

The nodes put the corosync address directly on `nic0`, with no VLAN
sub-interface. So the switch must send corosync frames without a tag.
If VLAN 100 is *tagged* on the port and another VLAN is native, `nic0`
is on the wrong network and corosync `link0` stops. The cluster stays up
on `link1` (VLAN 10), but it has no redundant link.

To change one of these ports:

1. Check that the cluster is healthy before you start. On any node:

    ```sh
    pvecm status | grep Quorate            # Quorate: Yes
    corosync-cfgtool -s                    # every node "connected" on LINK ID 0 and LINK ID 1
    ```

2. In UniFi, change **one** `nic0` port at a time, and apply.

3. On the node of that port, check `link0` again. It can take a few
   seconds:

    ```sh
    corosync-cfgtool -s | sed -n '/LINK ID 0/,/LINK ID 1/p'   # all "connected"
    timeout 10 tcpdump -nn -e -i nic0 -c 10                   # no "vlan" in the lines
    ```

4. Do the next port only when `link0` is connected again on all nodes.

If `link0` shows `disconnected` after a change, the port sends corosync
tagged, or it is on the wrong network. Set the port back, and check the
port settings. The cluster keeps quorum on `link1` while you fix it.
If instead `link1` goes down, or the node's `192.168.10.x` address stops
answering, you changed the `nic1` (management) port: set it back to
Native VLAN Management (10) at once.

### Set up the storage network

Done on 2026-12-05. To set it up again (for example on new hardware):
the nodes get their storage addresses from Ansible (`network.yml`), and
the UniFi side is:

1. **Create the network.** *Settings → Networks → New Virtual Network*:
    - Name `storage`, VLAN ID **110**.
    - Router: **Third-party Gateway** (UniFi calls this a VLAN-only
      network). UniFi then gives it no gateway and no DHCP, so it is not
      routed, as the design wants.
2. **Move the `r1-storage` ports, one at a time** (ports 1 to 3):
    - Native VLAN / Network: **storage (110)**.
    - Tagged VLAN Management: **Block All**.
3. **Check** after all three ports are done. While only some ports are
   moved, the storage pings between moved and unmoved nodes fail. That is
   expected, and nothing uses the network yet. Corosync and management
   are not affected:

    ```sh
    for ip in 10.10.110.10 10.10.110.20 10.10.110.30; do
      ping -c2 -W2 -I nic2 $ip >/dev/null && echo "$ip ok" || echo "$ip FAIL"
    done
    timeout 10 tcpdump -nn -e -i nic2 -c 10    # no "vlan" in the lines
    ```

Do not touch the `r1-mgmt` ports: they carry management and the VMs.

## DNS

| Who asks | Resolver | How `*.lab.pcenicni.dev` resolves |
|---|---|---|
| Clients on every network with DHCP | Pi-hole `192.168.1.127`, then `1.1.1.1` | dnsmasq wildcard `address=/.lab.pcenicni.dev/192.168.10.240`. Exact local records win over the wildcard. A lookup that goes to `1.1.1.1` does not resolve lab names |
| Pods | CoreDNS | `argocd/dev/manifests/coredns/` points selected hosts straight at Traefik |
| kube-apiserver (host network) | Node resolver | `StaticHostConfig` in each `cp-*.yaml` patch maps `auth.lab.pcenicni.dev` → `192.168.10.240` |

The gateway also has one local DNS record:
`openmediavault.lab.pcenicni.dev` → `192.168.50.105`.

TLS certificates for `*.lab.pcenicni.dev` come from Let's Encrypt
through a Cloudflare DNS-01 challenge on the `pcenicni.dev` zone, so no
inbound port forward is needed for those certificates.

### The Pi-hole wildcard and external-dns

The `coredns` Application makes hostnames resolve correctly *from inside* the
cluster. LAN clients (a browser, `curl`, another machine) get the other
direction - a working record for `*.lab.pcenicni.dev` - from a wildcard
DNS entry on pi-hole (`192.168.1.127`), not from this repo:
`misc.dnsmasq_lines` on that pi-hole carries
`address=/.lab.pcenicni.dev/192.168.10.240` (Traefik's in-cluster
LoadBalancer IP), added directly through pi-hole's own v6 REST API. This
matches at any subdomain depth (dnsmasq's `address=/domain/ip` is a
suffix match, not the single-label match a standard DNS `*.domain`
wildcard would give), so hostnames at any depth under
`lab.pcenicni.dev` resolve with no extra automation.

Every other `lab.pcenicni.dev` name already in pi-hole's plain "Local DNS
Records" list (the rest of the home lab - NAS, other VMs, the separate
`noble` cluster, non-Kubernetes services) still resolves to its own
explicit IP, unaffected: dnsmasq always prefers an exact record over a
wildcard match, confirmed live before relying on it. The real tradeoff,
accepted deliberately: a typo'd or not-yet-registered
`*.lab.pcenicni.dev` host now silently resolves to this dev cluster's
Traefik instead of failing with a clean NXDOMAIN.

**`external-dns` (the Helm-chart Application that used to automate the
per-Ingress-host side of this) has been removed, temporarily.** It
watched every Ingress cluster-wide and wrote a matching individual
record to pi-hole's `hosts` list for each one - fully superseded now by
the wildcard above for anything reachable only on the LAN. The plan
going forward is a split between internal-only apps (covered by the
wildcard, same as today) and a small set of externally-exposed apps
(today the `nikflix.ca` names in
[Public cluster apps on nikflix.ca](#public-cluster-apps-on-nikflixca),
whose Pi-hole records are set by hand). `external-dns` (or an
equivalent) can come back scoped to that second set. Until then, nothing
in this repo manages individual pi-hole records. The removed Application's old
`policy: upsert-only`/`registry: noop` reasoning (this pi-hole has many
hand-managed entries with no per-record ownership tracking to safely
diff against) still applies whenever it comes back.

Its pi-hole API credentials (`argocd/dev/manifests/secrets/pihole.yaml`, a
SopsSecret for the `external-dns` namespace) were removed too: with no
`external-dns` namespace, that SopsSecret failed every `secrets` sync.
Restore it from git history (commit `4a10390`) when external-dns
comes back.

## Inbound from the internet

### Today

| WAN port | Goes to | What it is |
|---|---|---|
| TCP 80, 443 | `192.168.60.20` | Nginx Proxy Manager (a VM on `mercury`, DMZ VLAN 60). It publishes Jellyfin (`nikflix.ca`), the cluster apps on `nikflix.ca` (see [Published services](#published-services)), and the [legacy names](#legacy-names) on `pcenicni.ca` |
| UDP 51820 | `192.168.10.244` | WireGuard VPN. Port forward `Wireguard` (TCP/UDP 51820) plus the `Wireguard` firewall policy. Checked 2026-12-06 |
| UDP 3478 | `192.168.10.242` | NetBird STUN. Port forward to add (see [NetBird](../services/netbird.md#unifi)). Not checked |

The DMZ network is in the same firewall zone as everything else, so the
proxy can reach every internal network today. That is the gap
[Access between networks](#access-between-networks) closes.

### Published services

| Public name | Service | Internal target | Notes |
|---|---|---|---|
| `*.pcenicni.ca` (legacy stack) | Legacy web services | Nginx Proxy Manager `192.168.60.20` | Today's setup |
| `auth.nikflix.ca` | authentik (sign-in, password reset, account settings) | Traefik `192.168.10.240:80` → `authentik-server` | Through Nginx Proxy Manager. Users and the Helpdesk login use this name |
| `help.nikflix.ca` | Frappe Helpdesk | Traefik `192.168.10.240:80` → `helpdesk:8080` | Through Nginx Proxy Manager. Login with Nikflix (authentik) only: Frappe's password form is off |
| `request.nikflix.ca` | Seerr | Traefik `192.168.10.240:80` → `seerr:5055` | Through Nginx Proxy Manager. Seerr's own login (Jellyfin accounts), no forward-auth |
| `notify.nikflix.ca` | Gotify (push notifications); `/setup` is gotify-bridge's setup page | Traefik `192.168.10.240:80` → `gotify:80`, `/setup` → `gotify-bridge:80` | Through Nginx Proxy Manager, WebSockets on. Sign-in with authentik (OIDC) |
| `inotify.nikflix.ca` | iGotify Notification Assistant (iPhones) | Traefik `192.168.10.240:80` → `igotify:80` | Through Nginx Proxy Manager, WebSockets on |
| `rewind.nikflix.ca` | Rewindarr | Traefik `192.168.10.240:80` → `rewindarr:8383` | Through Nginx Proxy Manager (published 2026-12-05). Rewindarr's own sign-in, no forward-auth |
| `news.nikflix.ca` | listmonk (email announcements; unsubscribe links, admin UI at `/admin`) | Traefik `192.168.10.240:80` → `listmonk:9000` | Through Nginx Proxy Manager. Admin sign-in with authentik (Lab Admins). The Ingress is in `manifests/listmonk/ingress.yaml` |
| `dash.nikflix.ca` | Users' dashboard (Homepage) | Traefik `192.168.10.240:80` → `dashboard:3000` | Through Nginx Proxy Manager. authentik forward-auth (Nikflix outpost), every user |
| `status.nikflix.ca` | Gatus status page | RackNerd VPS `104.129.28.176` (Caddy :443) | Not through NPM: its own `A` record, DNS only, so it stays up when home is down |
| `books.nikflix.ca` | BookOrbit (Books; Kobo and OPDS endpoints on the same name) | Traefik `192.168.10.240:80` → `bookorbit:3000` | Through Nginx Proxy Manager, WebSockets on. Sign-in with authentik (OIDC). Replaces the legacy `books.pcenicni.ca`. The Ingress is in `manifests/bookorbit/ingress.yaml` |
| `adventure.nikflix.ca` | AdventureLog (one name: frontend, `/accounts`, `/admin`, `/media`) | Traefik `192.168.10.240:80` → `adventurelog:80` | Through Nginx Proxy Manager, WebSockets on. Sign-in with authentik only (OIDC). Replaces the legacy `adventure.pcenicni.ca` and `adventure-api.pcenicni.ca`. The Ingress is in `manifests/adventurelog/ingress.yaml` |
| `shop.nikflix.ca` | Aerofoil (Switch shop for Tinfoil and CyberFoil, web UI) | Traefik `192.168.10.240:80` → `aerofoil:8465` | Through Nginx Proxy Manager. Sign-in with authentik (OIDC); Tinfoil and CyberFoil use app passwords. Replaces the legacy `shop.pcenicni.ca` |
| `recipes.nikflix.ca` | Mealie | Traefik `192.168.10.240:80` → `mealie:9000` | Through Nginx Proxy Manager. authentik only (OIDC). Published 2026-12-07 |
| `budget.nikflix.ca` | Actual Budget | Traefik `192.168.10.240:80` → `actual:5006` | Through Nginx Proxy Manager. authentik only (OpenID). Published 2026-12-07 |
| `gym.nikflix.ca` | OpenGym (workout tracker) | Traefik `192.168.10.240:80` → `opengym:80` | Through Nginx Proxy Manager. authentik only (OIDC; passkeys only for its admins), members of *Gym Users* and Lab Admins. Published 2026-12-08. `gym.lab.pcenicni.dev` redirects here |
| `ai.nikflix.ca` | Open WebUI | Traefik `192.168.10.240:80` → `open-webui:8080` | Through Nginx Proxy Manager, WebSockets on. authentik only, group Open WebUI Users. Published 2026-12-07 |
| `ipa.nikflix.ca` | IPA Store (Ad Hoc iOS apps; `/api`, `/auth`, `/manifest`, `/ipas` and the `/register` callbacks go to the backend) | Traefik `192.168.10.240:80` → `ipa-store-frontend:80`, `ipa-store-backend:8000` | Through Nginx Proxy Manager. authentik only (OIDC), groups IPA Store Users and IPA Store Admins. iOS needs the publicly trusted certificate for over-the-air installs |
| `netbird.nikflix.ca` | NetBird server (dashboard, API, gRPC, relay) | Traefik `192.168.10.240:80` → `netbird-*` Services by path | Through Nginx Proxy Manager, WebSockets and HTTP/2 on, plus gRPC locations in the **Advanced** tab. Sign-in through NetBird's embedded IdP with authentik. STUN is UDP 3478 to `192.168.10.242`, not through NPM. The Ingresses are in the `netbird` chart. See [NetBird](../services/netbird.md) |
| `pcenicni.ca` | Redirect to `https://request.nikflix.ca/` (302) | Traefik `192.168.10.240:80`, Middleware `media/pcenicni-ca-to-request` | Through Nginx Proxy Manager (its existing `pcenicni.ca` proxy host). The Ingress is in `public-nikflix-ca.yaml` |
| `nikflix.ca` | Jellyfin | Mac mini (`192.168.50.155`), port `8096` | Through Nginx Proxy Manager. Jellyfin handles its own login (LDAP to the cluster authentik), so its apps keep working. The proxy does not add authentik forward-auth |

### Public cluster apps on nikflix.ca

`auth`, `help`, `request`, `rewind`, `news`, `books`, `adventure`, `dash`, `notify` and `inotify.nikflix.ca` reach the cluster through Nginx
Proxy Manager:

1. Cloudflare records (DNS only) point the names at the WAN IP: the
   `nikflix.ca` apex `A` record (`cf-ddns` keeps it current), and one
   `CNAME` to `nikflix.ca` for each name: `auth`, `help`, `request`,
   `rewind`, `books`, `adventure`, `dash`, `news`, `notify`, `inotify`. There is no
   `*.nikflix.ca` wildcard (deleted 2026-12-06), so a name without a
   record returns NXDOMAIN. `status` is an `A` record to the VPS. The
   `pcenicni.ca` zone keeps its wildcard for the legacy services.
2. WAN TCP 80 and 443 go to Nginx Proxy Manager (`192.168.60.20`). It
   holds a Let's Encrypt certificate for each name (HTTP-01), and forwards
   plain HTTP to Traefik `192.168.10.240:80` with WebSockets on.
3. Traefik trusts `X-Forwarded-*` from `192.168.60.20` only, and its
   Service keeps client source IPs (`externalTrafficPolicy: Local`). Thus
   authentik sees the real client IP.
4. The Ingresses are in `argocd/dev/manifests/ingress-apps/public-nikflix-ca.yaml`.
   They listen only on the `web` entrypoint and have no TLS section.
5. Pi-hole local records send every name above (and `nikflix.ca`
   itself) to `192.168.60.20`, so LAN clients go straight to the proxy
   and not through the gateway. The last six (`nikflix.ca`, `books`,
   `dash`, `news`, `notify`, `inotify`) were added on 2026-12-06, and
   `adventure` on 2026-12-07. Clients
   that use the gateway's DNS instead of Pi-hole still get the WAN IP
   and go through hairpin NAT. CoreDNS sends `auth.nikflix.ca` to
   `192.168.60.20` for pods (Helpdesk's OIDC token exchange).

`netbird.nikflix.ca` uses the same path, with three differences: its
Ingresses come from the `netbird` chart, its NPM proxy host also needs
HTTP/2 and the gRPC locations, and STUN needs a UDP port forward. See
[NetBird: steps outside the repository](../services/netbird.md#steps-outside-the-repository).

Helpdesk's authentik login (its Social Login Key, in Frappe's database)
uses `https://auth.nikflix.ca` as its base URL, and the site's `host_name`
is `https://help.nikflix.ca`. Seerr's application URL is
`https://request.nikflix.ca`.

### Legacy names

Inventory of the Nginx Proxy Manager proxy hosts for `pcenicni.ca`,
2026-12-06. A wildcard `*.pcenicni.ca` record points at the WAN IP. A name
without an enabled NPM host gets NPM's "Default Site" page.

| Old name (NPM host) | Target today | New service | Status |
|---|---|---|---|
| `pcenicni.ca` (12) | Traefik | `request.nikflix.ca` | Redirect (302), `public-nikflix-ca.yaml` |
| `books.pcenicni.ca` (9, Cloudflare-proxied) | Traefik | `books.nikflix.ca` | Redirect (302, path kept), `ingress-apps/legacy-redirects.yaml` |
| `rewind.pcenicni.ca` (20) | Traefik | `rewind.nikflix.ca` | Redirect (302, path kept), `legacy-redirects.yaml` |
| `auth.pcenicni.ca` (8) | Traefik | `auth.nikflix.ca` | Redirect (302, every path to the start page), `legacy-redirects.yaml` (NPM pointed at Traefik on 2026-12-07). The legacy authentik is no longer public |
| `jellyfin.pcenicni.ca` (1) | Jellyfin, Mac mini | `nikflix.ca` | Alias, no redirect on purpose (Jellyfin apps do not follow redirects). Remove after 30-60 days |
| `adventure.pcenicni.ca`, `adventure-api.pcenicni.ca` (10, 11) | Traefik | `adventure.nikflix.ca` | Redirect (302, path kept), `legacy-redirects.yaml` (set 2026-12-07) |
| `bambuddy.pcenicni.ca` (6) | `192.168.50.130:8870` (3D printer) | none | Stays until Bambuddy moves to its own Pi (Rack 1, slot 8). Its sign-in moves to the cluster authentik (application *Bambuddy*) |
| `shop.pcenicni.ca` (17) | Traefik | `shop.nikflix.ca` | Redirect (302, path kept), `legacy-redirects.yaml` (set 2026-12-07). Tinfoil does not get past it: users must change the shop address |
| `status.pcenicni.ca` (redirection host 1, Cloudflare-proxied) | NPM redirect | `status.nikflix.ca` (Gatus on the RackNerd VPS) | Redirect (302). The old target `192.168.20.16:8081` was down |

Gaps:

- **Status page:** done. Gatus on the RackNerd VPS at `status.nikflix.ca`
  ([Status page](../services/status.md)).
- **AdventureLog:** done. `adventure.nikflix.ca`
  ([AdventureLog](../services/adventurelog.md)).
- **Aerofoil:** done. `shop.nikflix.ca`
  ([Aerofoil](../services/aerofoil.md)).
- **Household apps:** moved 2026-12-07 to `recipes`, `budget`,
  `ai.nikflix.ca` and `tools.lab.pcenicni.dev`
  ([Household apps](../services/household-apps.md)). Their old names had
  no NPM host.
- **Legacy services with no cluster version** (2026-12-07): Komodo
  retired (stopped; it had open sign-up). Shelfmark retired. Bambuddy
  stays on `192.168.50.130` and moves to its own Pi later; its sign-in
  moves to the cluster authentik. `jellyfin-dev` is gone.
- **Book requests:** Shelfmark served book downloads for the old Books.
  BookOrbit's own book requests replace it (see
  [Books](../services/books.md#book-requests)).
- **Deleted NPM hosts** (2026-12-07): `tracearr`, `tube`, `panel`,
  `komodo`, `gitea`, `shelfmark`. Their names now fail the TLS handshake
  (NPM has no certificate for them).
- **Komodo stacks with nothing running** on `media-server`:
  `audiobookshelf`, `booklore`, `tubearchivist`, `meilisearch`.
- **Tunnel:** `media-server` runs a Pangolin site (`newt-media`). No
  `pcenicni.ca` name in NPM uses it; check the Pangolin side, then stop it.
- **Default Site:** unknown `*.pcenicni.ca` names show NPM's placeholder
  page. Set NPM's default site to "404" or to a redirect to
  `https://nikflix.ca`.

### Reverse proxy

Today the public reverse proxy is **Nginx Proxy Manager** on
`192.168.60.20`, a VM on `mercury` (VLAN 60 is tagged on `mercury`'s
link to the gateway).

The plan is to move the proxy off `mercury` to **three Raspberry Pi edge
proxies** in Rack 1 (slots 5–7, see
[Raspberry Pi hosts](../hardware/rack-1-compute.md#raspberry-pi-hosts)).
They run only the reverse proxy, on VLAN 60, with no other services and
no Kubernetes (decided 2026-12-09).
Nginx Proxy Manager stays until they are ready. Either way, the
rule is the same: one firewall rule per published service, from the
proxy's address to that service's address and port, once the DMZ is its
own zone.

The planned layout:

| Part | Plan |
|---|---|
| Nodes | Three Raspberry Pi 5 (slots 5–7). The same setup on each, from one Ansible playbook |
| Proxy | Traefik on each board, the same configuration on all three (file provider: one file per published service, kept in this repository). TLS for the public names is terminated here |
| Certificates | Let's Encrypt with the Cloudflare DNS-01 challenge, on each board (a token that can only edit `nikflix.ca` DNS records) |
| Virtual IP | keepalived (VRRP) holds one address on VLAN 60. If the board that holds it fails, another board takes it in a few seconds |
| WAN forward | WAN TCP 80 and 443 go to the virtual IP, not to a board's address |
| LAN DNS | The Pi-hole local records for public names (for example `nikflix.ca`) point at the virtual IP |
| Security | CrowdSec on each board: the Traefik bouncer and the firewall bouncer, so every published service is covered, Jellyfin included |
| Logs | Traefik access logs to Loki in the lab cluster (one firewall rule), not to the SD card |
| Changes | A pull request changes the configuration; Ansible applies it to one board at a time |

There is no second proxy in front of the boards. Each board can carry all
the traffic alone, so two can fail and the published services stay up.

### DNS for public services

| Who asks | Record | Points at |
|---|---|---|
| Internet | `nikflix.ca` apex `A` record; one `CNAME` to the apex per public name (no wildcard) | The WAN IP address (`cf-ddns` keeps the apex current). Keep every record **DNS only**, not proxied: Cloudflare's proxy does not allow video streaming. `status.nikflix.ca` has its own `A` record (the VPS) |
| LAN clients | Pi-hole local record for each public name, `nikflix.ca` included | The reverse proxy (`192.168.60.20`), so LAN traffic does not leave through the gateway and come back |

### Add another public service

1. Add a proxy host for the new name in Nginx Proxy Manager.
2. Add one firewall rule: the proxy's address to the service's address
   and port only (after the DMZ is its own zone).
3. Add the public DNS record: a `CNAME` to `nikflix.ca`, DNS only. There
   is no wildcard, so without it the name does not resolve. Then add the
   Pi-hole local record (*Settings →
   Local DNS Records*). Then check the answer with
   `dig @192.168.1.127 <name> +short`: it must be only `192.168.60.20`.
   If the name still comes back as a CNAME or with the WAN IP, restart
   Pi-hole's DNS (*Settings → System → Restart DNS resolver*). On
   2026-12-06, records added through the API were saved, but Pi-hole
   did not use them until a restart.
4. Add a row to [Published services](#published-services).

### Hardening

- Turn on Jellyfin's login-attempt limit, and use strong passwords for
  every Jellyfin user. Turn off the admin account for remote logins if
  you do not need it.
- Run fail2ban or CrowdSec on the proxy against the proxy's access log.
- Keep UniFi IPS on for WAN traffic to the DMZ.

### Replaces Pangolin

Pangolin used to publish services through a public `*.pcenicni.dev`
wildcard. Pangolin is removed from the cluster. A `pangolin-site`
container still runs on `auth1`.

!!! danger "Delete the old wildcard record"
    Delete the `*.pcenicni.dev` wildcard CNAME in Cloudflare. While it
    points at a server that no longer exists, every unknown
    `*.pcenicni.dev` name resolves to it. If someone else gets that
    server's address or hostname, they can serve content on your domain
    (a subdomain takeover).

Other options were considered. Use them only if the port forward stops
working, for example if the ISP moves the connection behind CGNAT:

| Option | Hides home IP | Works behind CGNAT | Good for Jellyfin | Why not first choice |
|---|---|---|---|---|
| **DMZ reverse proxy + port forward** (chosen) | No | No | Yes: full upload speed | - |
| Small cloud VPS running Caddy, with a WireGuard tunnel to the DMZ proxy | Yes | Yes | Only within the VPS's bandwidth and data cap | Extra server to pay for and patch; every stream relays through it |
| Cloudflare Tunnel | Yes | Yes | No: Cloudflare's terms do not allow video streaming through it | Good for small web apps only |
| Tailscale (or WireGuard, as today) | - | Yes | Yes, for your own devices | Private access only. Not for public users |

!!! note "Change for your lab"
    Replace the subnets, node IPs, MetalLB range, the Pi-hole wildcard,
    and the domain. Search the repository with
    `grep -rn '192.168.10\|lab.pcenicni.dev' ansible development argocd`.
