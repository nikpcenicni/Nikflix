# Hardware

<p class="lead">The physical equipment and what each piece does.</p>

The lab has three 10-inch racks. Each rack has its own page with its
elevation, switch port maps, patch panels, and cable schedule: see
[Racks](../hardware/README.md).

## Compute

| Host | Role | Location | CPU / RAM | NICs | Status |
|---|---|---|---|---|---|
| helium | Proxmox node 1 (cluster founder) | [Rack 1, U9](../hardware/rack-1-compute.md) | 6 cores / 15.5 GiB | 1GbE onboard (corosync), 2.5GbE M.2 (management) | <span class="pill ok">Running</span> |
| neon | Proxmox node 3 | [Rack 1, U10](../hardware/rack-1-compute.md) | 6 cores / 15.5 GiB | same | <span class="pill ok">Running</span> |
| argon | Proxmox node 2 | [Rack 1, U11](../hardware/rack-1-compute.md) | 6 cores / 15.5 GiB | same | <span class="pill ok">Running</span> |
| krypton, xenon, radon, oganesson | Future worker nodes | [Rack 1, U12–U15](../hardware/rack-1-compute.md) | - | same layout | <span class="pill plan">Planned</span> |
| Mac Mini | Jellyfin media server (hardware transcoding) | [Rack 2, U1–U2](../hardware/rack-2-nas.md) | - | 1 | <span class="pill ok">Running</span> |

Node IDs follow join order, not the naming order. helium is node 1, argon
node 2, and neon node 3.

### Disks

| Node | Boot / `local-lvm` | Extra SSD for Longhorn |
|---|---|---|
| helium | OK | Works |
| neon | OK | Not detected |
| argon | OK | Write errors (`Program_Fail_Cnt_Total` high) |

Because of these disks, every VM disk lives on `local-lvm`. Longhorn waits
until all nodes have healthy SSDs. See [Future stack](../future/index.md).

## Network equipment

| Device | Role |
|---|---|
| UniFi Cloud Gateway Fiber | Router and WAN |
| UniFi Switch Pro XG 8 PoE | Core switch ([Rack 1, U1](../hardware/rack-1-compute.md)) |
| UniFi Flex 2.5GbE (Flex A) | Corosync network, VLAN 100, node `nic0` ([Rack 1, U6](../hardware/rack-1-compute.md)) |
| UniFi Flex 2.5GbE (Flex B) | Management network, VLAN 10, node `nic1` ([Rack 1, U8](../hardware/rack-1-compute.md)) |

Each node has two NICs, and each NIC network has its own switch. A fault
or a busy link on the management network cannot affect corosync. The
storage network (VLAN 80) is retired: storage traffic uses VLAN 10. See
the [port map](../reference/port-map.md#proxmox-node-nics). The full
cabling is on the [rack pages](../hardware/README.md).

## Storage and services outside the cluster

| Device | Address | Role |
|---|---|---|
| NAS (OpenMediaVault, interim) | `192.168.50.105` | NFS exports for media, torrents, and Usenet downloads |
| Pi-hole | `192.168.1.127` | LAN DNS, with the `*.lab.pcenicni.dev` wildcard |

## VM sizing per node

Each Proxmox node runs two Talos VMs:

| VM | vCPU | RAM | Boot disk | Data disk |
|---|---|---|---|---|
| `talos-dev-cp-<node>` | 3 | 6 GiB | 20 GB | 20 GB |
| `talos-dev-worker-<node>` | 3 | 6 GiB | 20 GB | 20 GB |

This sizing uses 12 GiB of each host's 15.5 GiB.
