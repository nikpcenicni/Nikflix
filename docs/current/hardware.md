# Hardware

<p class="lead">The physical equipment and what each piece does.</p>

The lab has three 10-inch racks. Each rack has its own page with its
elevation, switch port maps, patch panels, and cable schedule: see
[Racks](../hardware/README.md).

## Compute

| Host | Role | Location | CPU / RAM | NICs | Status |
|---|---|---|---|---|---|
| helium | Proxmox node 1 (cluster founder) | [Rack 1, U9](../hardware/rack-1-compute.md) | 6 cores / 16 GB (15.5 GiB usable) | 1GbE onboard (corosync), 2.5GbE M.2 (management), USB 2.5GbE (storage) | <span class="pill ok">Running</span> |
| neon | Proxmox node 2 | [Rack 1, U10](../hardware/rack-1-compute.md) | 6 cores / 16 GB (15.5 GiB usable) | same | <span class="pill ok">Running</span> |
| argon | Proxmox node 3 | [Rack 1, U11](../hardware/rack-1-compute.md) | 6 cores / 16 GB (15.5 GiB usable) | same | <span class="pill ok">Running</span> |
| krypton, xenon, radon, oganesson | Future worker nodes (not bought yet) | [Rack 1, U12–U15](../hardware/rack-1-compute.md) | - | same layout | <span class="pill plan">Planned</span> |
| Mac Mini | Jellyfin media server (hardware transcoding) | [Rack 2, U1–U2](../hardware/rack-2-nas.md) | - | 1 | <span class="pill ok">Running</span> |

Node IDs come from corosync (`pvecm nodes`): helium is node 1, neon
node 2, and argon node 3 (checked 2026-12-06).

### Disks

| Node | Boot / `local-lvm` | Extra SSD for Longhorn |
|---|---|---|
| helium | OK | Generic 1 TB (`SSD1TB`), **untrusted**: do not use |
| neon | OK | None |
| argon | OK | Generic 1 TB (`SSD1TB`), **untrusted**, with write errors (`Program_Fail_Cnt_Total` high): do not use |

The generic SSDs in helium and argon are untrusted (unknown maker) and hold
no data (checked 2026-12-09: an empty `longhorn` volume group on each, no VM
disks). Every VM disk lives on `local-lvm`. Longhorn waits until all three
nodes have a new, trusted SSD (the TEAMGROUP model planned for the new
nodes, see [Rack 1](../hardware/rack-1-compute.md#compute-nodes)). See [Future stack](../future/index.md).

## Network equipment

As UniFi shows it (scan of 2026-12-05):

| Device | Role |
|---|---|
| UniFi Cloud Gateway Fiber | Router, two WANs. Ports 1-3 carry each node's `nic0` (corosync, VLAN 100). SFP+ 2 goes to the `mercury` Proxmox host |
| `r1-core` (USW Pro XG 8 PoE) | Core switch ([Rack 1, U1](../hardware/rack-1-compute.md)) |
| `r1-mgmt` (USW Flex 2.5G 8) | Management network, VLAN 10: each node's `nic1` |
| `r1-storage` (USW Flex 2.5G 8) | Storage network, VLAN 110: each node's `nic2` (USB 2.5GbE) |
| `r1-services` (USW Flex 2.5G 8 PoE) | Pi-hole, Home Assistant, household switches ([Rack 1, U3](../hardware/rack-1-compute.md)) |
| Household: `office-sw`, `livingroom-sw`, `ap-bedroom`, `ap-livingroom` | Clients and Wi-Fi |

Each node's corosync NIC is on the gateway, and its management NIC on
its own Flex switch, so a fault or a busy link on the management network
cannot affect corosync. The old storage network (VLAN 80) is deleted.
VLAN 110 (`nic2`) carries storage traffic between the Proxmox hosts. The
Talos VMs' NFS traffic to the NAS uses VLAN 10. See the
[port map](../reference/port-map.md#proxmox-node-nics) for every port.

## Storage and services outside the cluster

| Device | Address | Role |
|---|---|---|
| `mercury` (Proxmox host, VLAN 50) | `192.168.50.100` | Runs the servers outside the cluster |
| NAS (OpenMediaVault VM on `mercury`, interim) | `192.168.50.105` | NFS exports for media, torrents, and Usenet downloads |
| Legacy authentik (`auth1`, VM on `mercury`) | `192.168.50.190` | Legacy SSO for the legacy apps (Komodo). Jellyfin uses the cluster authentik since 2026-12-05 |
| Nginx Proxy Manager (VM on `mercury`, DMZ) | `192.168.60.20` | Public reverse proxy (WAN 80/443) |
| Mac mini (Jellyfin) | `192.168.50.155` | Media server |
| Pi-hole (Raspberry Pi 5, 4 GB, PoE) | `192.168.1.127` | LAN DNS, with the `*.lab.pcenicni.dev` wildcard. Two Raspberry Pi 5 (2 GB) secondaries and three Raspberry Pi edge proxies and a Bambuddy Pi are planned. See [Raspberry Pi hosts](../hardware/rack-1-compute.md#raspberry-pi-hosts) |

## VM sizing per node

Each Proxmox node runs two Talos VMs:

| VM | vCPU | RAM | Boot disk | Data disk |
|---|---|---|---|---|
| `talos-dev-cp-<node>` | 3 | 4 GiB | 20 GB | 20 GB |
| `talos-dev-worker-<node>` | 3 | 9 GiB | 40 GB | 20 GB |

This sizing uses 13 GiB of each host's 15.46 GiB. Each VM's QEMU process
uses its full size, and Proxmox itself uses about 1.3-1.8 GiB, so about
1-1.7 GiB stays available per host. Each host also has 8 GiB of swap and
KSM, so memory pressure causes swapping, not a killed VM. The control planes were
reduced from 6 GiB on 2026-12-05 after a load test: they peak at about
2.9 GiB.
