# Networking and port map

This page is the reference for every network, address, and physical
connection the lab uses. The
[Proxmox cluster architecture](architecture/proxmox.md) page explains
why the network has this design.

## VLANs

The VLANs are grouped by role, and ordered by trust inside each group.
The VLAN ID always matches the third octet of the subnet. See
[VLAN layout](#vlan-layout) for the rules and the migration from today's
UniFi setup.

| VLAN | UniFi name | Subnet | Zone | Carries | Status |
|---|---|---|---|---|---|
| 1 | Default | `192.168.1.0/24` | Infrastructure | UniFi devices, Pi-hole (`192.168.1.127`) | Exists. Move household devices off it |
| 10 | Management | `192.168.10.0/24` | Lab | Proxmox GUI/API/SSH (`nic1`, native), Talos VMs, Kubernetes, MetalLB, storage traffic, target NAS, corosync fallback (`link1`) | Exists |
| 20 | Primary | `192.168.20.0/24` | Trusted clients | Household computers and phones, wired and Wi-Fi | Exists |
| 30 | IoT | `192.168.30.0/24` | Restricted clients | Smart-home devices | Planned: move from VLAN 40 |
| 40 | Guest | `192.168.40.0/24` | Untrusted clients | Visitor Wi-Fi, internet only | Planned: create after IoT moves |
| 50 | Internal | `192.168.50.0/24` | Servers | Interim OpenMediaVault NAS (`192.168.50.105`) | Exists. Review when the MS-03 replaces the NAS |
| 60 | DMZ | `192.168.60.0/24` | Exposed | Services reachable from the internet | Exists |
| 80 | Storage | `192.168.80.0/24` | - | Nothing (retired) | Delete |
| 100 | corosync | `10.10.100.0/24` | Cluster-only | Proxmox cluster heartbeat (`link0`, `nic0`, native). Not routed | Exists |

!!! warning "Native VLANs, not tagged trunks"
    Every node-facing switch port sends and expects **untagged** frames.
    Set each port's native VLAN in UniFi. Do not configure `nic0.100` or
    `nic1.10` sub-interfaces on the node; tagged sub-interfaces come up but
    pass no traffic. Confirm with `tcpdump -e -i nic0` before you change
    this.

Turn off DHCP for the reserved node and VM addresses on every subnet
above, or reserve them outside the DHCP range.

### Why two networks per node

Each node has two NICs, and each port carries one native VLAN. So the
cluster uses two networks:

- **Corosync (VLAN 100) on the 1GbE NIC.** Corosync needs low and steady
  latency, not bandwidth. A dedicated link with no other traffic gives it
  that. If the link fails, corosync falls back to `link1` on VLAN 10.
- **Everything else (VLAN 10) on the 2.5GbE NIC.** VM, Kubernetes, and
  storage traffic need bandwidth, and share this link.

An earlier design had a third NIC per node for a storage network on
VLAN 80. See [Proxmox cluster architecture](architecture/proxmox.md#per-node-network-layout).

### Storage traffic and the NAS

| Storage | Network | Path from the nodes |
|---|---|---|
| Interim NAS (OpenMediaVault, `192.168.50.105`) | VLAN 50 (Internal) | Routed through the Cloud Gateway Fiber |
| Target NAS (Minisforum MS-03, [Rack 2](../hardware/rack-2-nas.md)) | VLAN 10 (planned) | Same subnet as the nodes, through the core switch. No routing |
| Longhorn replication (not deployed) | VLAN 10 | Node to node on Flex B |

Put the target NAS on VLAN 10. Then NFS traffic stays on the switches
and does not pass the gateway's routing or its Intrusion Prevention
System (IPS). The IPS once blocked NFS from one node to the interim NAS
on VLAN 50.

## VLAN layout

### Rules

| VLAN IDs | Zone | Rule |
|---|---|---|
| 1 | Infrastructure | Network equipment and shared infrastructure services only (UniFi devices, Pi-hole). No user devices |
| 10-19 | Lab | The Proxmox cluster, its VMs, Kubernetes, and storage the cluster uses |
| 20-49 | Clients | User devices, most trusted first: 20 trusted, 30 restricted (IoT), 40 untrusted (guest) |
| 50-69 | Servers | Servers outside the cluster (50), then services exposed to the internet (60) |
| 100+ | Cluster-only | Networks that only cluster nodes use. Not routed, no DHCP |

Each subnet is `192.168.<VLAN>.0/24`, except the cluster-only networks,
which use `10.10.<VLAN>.0/24`. On every subnet, `.1` is the gateway,
`.2`-`.99` is for static addresses and DHCP reservations, and `.100`-`.254`
is the DHCP pool. VLAN 10 keeps its own reservations (see
[IP address plan](#ip-address-plan)), and VLAN 100 has no DHCP.

### Migration from today's UniFi setup

Today, IoT is on VLAN 40 and there is no guest network. VLAN 10 and VLAN
100 do not change: renumbering them means new addresses for the whole
cluster. Do the steps in this order:

1. **Create VLAN 30 (IoT)**, `192.168.30.0/24`. Point the IoT SSID at it.
   Devices on DHCP move on their next lease. Update any DHCP reservations
   and any IP addresses that Home Assistant or other integrations use.
2. **Delete the old IoT network (VLAN 40)** when no device is left on it.
   Then **create VLAN 40 (Guest)**, `192.168.40.0/24`, with UniFi guest
   isolation and a guest SSID.
3. **Delete VLAN 80 (Storage)**. `ansible-playbook playbooks/network.yml`
   has removed the old `nic2` config from all nodes (done 2026-12-05).
4. **Move household devices off VLAN 1.** Set the switch port profiles of
   wired household devices to Primary (VLAN 20). Keep UniFi devices and
   Pi-hole on VLAN 1.
5. **Set the firewall rules** in [Access between networks](#access-between-networks).

### Client networks

| Network | VLAN | Subnet | DNS | SSID |
|---|---|---|---|---|
| Primary | 20 | `192.168.20.0/24` | Pi-hole `192.168.1.127` | Household SSID, WPA3 |
| IoT | 30 | `192.168.30.0/24` | Pi-hole `192.168.1.127` | IoT SSID, WPA2/WPA3, 2.4 GHz enabled |
| Guest | 40 | `192.168.40.0/24` | Gateway | Guest SSID, WPA2/WPA3 |

The U7 Lite access point broadcasts the three SSIDs. Its switch port
carries VLAN 1 native, with VLANs 20, 30, and 40 tagged.

### Access between networks

Set these rules in the UniFi firewall (zone-based firewall). Return
traffic for an allowed connection is always allowed. VLAN 100 is not
routed, so it is not in the table.

| From \ To | Internet | Infra (1) | Mgmt (10) | Primary (20) | IoT (30) | Guest (40) | Internal (50) | DMZ (60) |
|---|---|---|---|---|---|---|---|---|
| **Infra (1)** | Allow | - | Block | Block | Block | Block | Block | Block |
| **Mgmt (10)** | Allow | Allow | - | Block | Allow | Block | Allow (NFS) | Allow |
| **Primary (20)** | Allow | DNS only | Lab services only | - | Allow | Block | Allow (SMB) | Allow |
| **IoT (30)** | Allow | DNS only | Block | Block | - | Block | Block | Block |
| **Guest (40)** | Allow | Block | Block | Block | Block | - | Block | Block |
| **Internal (50)** | Allow | DNS only | Block | Block | Block | Block | - | Block |
| **DMZ (60)** | Allow | DNS only | Published services only | Block | Block | Block | Block | - |

- **Lab services only** means Traefik `192.168.10.240` (80, 443) and
  Jellyfin on the Mac Mini. To manage Proxmox, Talos, or UniFi from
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
  that service's address and port, for example `192.168.60.10` to the
  Mac Mini's Jellyfin port `8096`. Nothing else in the DMZ can start a
  connection to a private network. See
  [Inbound from the internet](#inbound-from-the-internet).
- **Guest (40)** uses UniFi guest isolation and client device isolation.
  It does not use Pi-hole, so it never sees the `*.lab.pcenicni.dev`
  wildcard.
- **mDNS:** turn on the mDNS reflector for VLANs 20 and 30 only, so
  Primary devices can find cast and AirPlay targets on IoT.

## IP address plan

### Proxmox nodes

| Node | Location | Management (VLAN 10, `nic1` / `vmbr0`) | Corosync (VLAN 100, `nic0`) | Status |
|---|---|---|---|---|
| helium | Rack 1, U9 | `192.168.10.10` | `10.10.100.10` | Active, cluster founder |
| neon | Rack 1, U10 | `192.168.10.20` | `10.10.100.20` | Active |
| argon | Rack 1, U11 | `192.168.10.30` | `10.10.100.30` | Active |
| krypton | Rack 1, U12 | `192.168.10.40` | `10.10.100.40` | Planned |
| xenon | Rack 1, U13 | `192.168.10.50` | `10.10.100.50` | Planned |
| radon | Rack 1, U14 | `192.168.10.60` | `10.10.100.60` | Planned |
| oganesson | Rack 1, U15 | `192.168.10.70` | `10.10.100.70` | Planned |

### Talos VMs (development cluster)

Each VM has one NIC, on `vmbr0` (VLAN 10).

The VMs get their addresses from UniFi DHCP. Each has a **fixed-IP
reservation** in UniFi (set 2026-12-05), so the address cannot change.
`192.168.10.160` is also the Kubernetes API endpoint in the Talos config.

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

**DHCP pool on VLAN 10:** `192.168.10.130`-`.159` (set 2026-12-05;
*Auto-Scale Network* is off on the Management network, or UniFi locks the
range). Everything else in the subnet is reserved: nodes `.10`-`.70`,
planned VMs `.101`-`.126`, the Talos VMs above, and MetalLB `.240`-`.245`.

The production design reserves `192.168.10.101`-`.107`. See
[Talos and Kubernetes](architecture/talos.md#cluster-topology).

### Cluster and service addresses

| Address | What it is | Set in |
|---|---|---|
| `192.168.10.160:6443` | Kubernetes API endpoint for `dev-noble` | `talosctl gen config`. Cilium uses KubePrism (`localhost:7445`) instead |
| `192.168.10.240`-`.245` | MetalLB pool for `LoadBalancer` services | `argocd/dev/manifests/metallb-pool/` |
| `192.168.10.240` | Traefik ingress (every `*.lab.pcenicni.dev` host) | First address MetalLB assigns |
| `192.168.10.244` | WireGuard VPN (`wg.lab.pcenicni.dev`) | `argocd/dev/values/wireguard-values.yaml` |

### Other devices the cluster depends on

| Device | Address | Why it matters |
|---|---|---|
| Pi-hole (primary) | `192.168.1.127` | LAN DNS. Holds the `*.lab.pcenicni.dev` → `192.168.10.240` wildcard |
| Interim NAS (OpenMediaVault) | `192.168.50.105` | NFS exports `/export/media`, `/export/torrents`, `/export/usenet` for the media stack |
| Mac Mini M4 ([Rack 2](../hardware/rack-2-nas.md)) | VLAN 10, fixed reservation TBD | Runs Jellyfin outside the cluster. 10GbE to core switch port 1. Published as `nikflix.ca` through the DMZ reverse proxy |
| DMZ reverse proxy (Raspberry Pi, Rack 1) | `192.168.60.10` (planned) | Public entry point for web services. See [Inbound from the internet](#inbound-from-the-internet) |
| Minisforum MS-03 ([Rack 2](../hardware/rack-2-nas.md)) | TBD (VLAN 10 planned) | Target NAS: 24-bay SAS shelves through an LSI 9400-16e HBA |

## Known issues (UniFi scan, 2026-12-05)

A read-only scan of the UniFi configuration (local *View Only* account
`claude-readonly`) found these gaps between this page and UniFi.

**Fixed on 2026-12-05:**

- The Talos VMs had no DHCP reservations, and the VLAN 10 pool
  (`.6`-`.254`) overlapped every reserved address, MetalLB included. Now
  reserved, and the pool is `.130`-`.159`.
- The `AMP` port forward (WAN 35000-65535) is removed.
- The DMZ handed out a DNS server that no longer exists
  (`192.168.50.30`). It now hands out Pi-hole.

**To fix later:**

| Issue | Why it matters | Fix |
|---|---|---|
| **LDAPS is forwarded from the internet:** WAN TCP 636 → `192.168.50.190` | Jellyfin needs LDAPS for its logins, so the forward stays for now. But any host on the internet can reach the LDAP server | Jellyfin (Mac mini `192.168.50.155`) and the LDAP server are on the same VLAN. Add a Pi-hole record `ldaps.pcenicni.ca` → `192.168.50.190`, make the Mac mini use only Pi-hole for DNS (the Internal network also hands out `1.1.1.1`), test a Jellyfin login, then turn off the forward. Until then, limit the forward's source IPs if you can |
| The `ldap` forward (WAN 386) | Nothing listens on 386 (plain LDAP is on 389). It does nothing | Delete it |
| All VLANs are in one firewall zone ("Internal") | Nothing in [Access between networks](#access-between-networks) is enforced: IoT and the DMZ can reach Management and the NAS | Create zones per the access table, then the rules |
| Corosync (VLAN 100) is routed (gateway `.1`, internet on) | The design says not routed | Turn off internet access for the network, or block it in the firewall |
| DNS: only the Internal network hands out Pi-hole | Default and Primary list Pi-hole with the override off; Management and IoT use the gateway | Turn on the DNS override for the networks that need Pi-hole |
| Wi-Fi is WPA2 only; no guest SSID; `mojo-print` is on the server VLAN 50 | Weaker Wi-Fi security; printer on the server network | WPA3 (transition mode), guest SSID, move the printer to IoT |
| mDNS is on for Default, Primary, IoT and DMZ | The design says 20 and 30 only | Turn it off for Default and DMZ |
| About 15 stale DHCP reservations | Old Talos VMs and old node addresses on VLANs 1 and 50 (for example "Krypton" `192.168.1.70` is helium's `nic0` MAC) | Delete them |
| Both Flex switches are named `USW-Flex-2.5G-8` | Easy to change the wrong switch (this happened on 2026-12-05) | Rename them, for example *Flex Mgmt* (`…:84:20`) and *Flex nic2* (`…:b8:da`) |
| The `nic2` ports send VLAN 10 untagged and every other VLAN tagged | `nic2` has no job yet | Allow only the VLAN `nic2` will need |

## Physical port map

Each Proxmox node has two NICs. Each NIC goes to its own network on its
own switch. Both switches are in [Rack 1](../hardware/rack-1-compute.md).

```mermaid
graph TB
    GW["UniFi Cloud Gateway Fiber<br/>router"]
    Core["UniFi Switch Pro XG 8 PoE<br/>core switch · Rack 1, U1"]
    FA["Flex A · Rack 1, U6<br/>native VLAN 100 (corosync)"]
    FB["Flex B · Rack 1, U8<br/>native VLAN 10 (management)"]
    GW <-->|"fiber trunk · 10G"| Core
    Core <-->|"10G uplink · port 5"| FA
    Core <-->|"10G uplink · port 4"| FB
    subgraph nodes["helium · neon · argon (Rack 1, U9–U11)"]
        N0["nic0 · 1GbE onboard"]
        N1["nic1 · 2.5GbE M.2 → vmbr0"]
    end
    N0 ---|"ports 1–3"| FA
    N1 ---|"ports 1–3"| FB
```

### Per-node cabling

Port N on Flex A and Flex B goes to the node in Rack 1 U(N + 8). The
cables pass through Patch panel B (U7).

| Node | NIC | Hardware | Connects to | Native VLAN | Address |
|---|---|---|---|---|---|
| helium | `nic0` | 1GbE onboard | Cloud Gateway Fiber `eth0` (LLDP, 2026-12-05) | 100 | `10.10.100.10` |
| helium | `nic1` (`vmbr0`) | 2.5GbE M.2 adapter | Flex B port 1 (Panel B #9) | 10 | `192.168.10.10` |
| neon | `nic0` | 1GbE onboard | Cloud Gateway Fiber `eth1` (LLDP, 2026-12-05) | 100 | `10.10.100.20` |
| neon | `nic1` (`vmbr0`) | 2.5GbE M.2 adapter | Flex B port 2 (Panel B #10) | 10 | `192.168.10.20` |
| argon | `nic0` | 1GbE onboard | Cloud Gateway Fiber `eth2` (LLDP, 2026-12-05) | 100 | `10.10.100.30` |
| argon | `nic1` (`vmbr0`) | 2.5GbE M.2 adapter | Flex B port 3 (Panel B #11) | 10 | `192.168.10.30` |

### Per-switch port assignments

The cabling of every switch port is on the rack pages:
[Rack 1 - Compute](../hardware/rack-1-compute.md) and
[Rack 2 - NAS](../hardware/rack-2-nas.md). The native VLAN of every port
is in the [Port and VLAN map](port-map.md). Update the rack page when a
cable moves.

When you add `krypton`, `xenon`, `radon`, or `oganesson`, cable them the
same way: `nic0` to a Flex A port (VLAN 100), `nic1` to the same port
number on Flex B (VLAN 10). They are already cabled in Rack 1: Flex A and
Flex B ports 4 to 7 go to U12 to U15.

### Set the corosync switch ports

!!! danger "Find the port with LLDP first"
    On 2026-12-05 the cabling did not match this page's design. LLDP on
    each node showed:

    | Node | `nic0` (1GbE, corosync) | `nic1` (2.5GbE, management) | `nic2` (USB 2.5GbE) |
    |---|---|---|---|
    | helium | Cloud Gateway Fiber, `eth0` | Flex `a8:9c:6c:80:84:20`, port 1 | Flex `a8:9c:6c:80:b8:da`, port 1 |
    | neon | Cloud Gateway Fiber, `eth1` | Flex `a8:9c:6c:80:84:20`, port 2 | Flex `a8:9c:6c:80:b8:da`, port 2 |
    | argon | Cloud Gateway Fiber, `eth2` | Flex `a8:9c:6c:80:84:20`, port 3 | Flex `a8:9c:6c:80:b8:da`, port 3 (links at 1 Gb/s only) |

    Both Flex switches have the default name `USW-Flex-2.5G-8`. Tell them
    apart by the chassis MAC address (the LLDP Chassis ID), or rename
    them in UniFi. The corosync ports are on the **gateway**, not on a
    Flex switch. "Port 1" on Flex `…:84:20` is helium's **management**
    link. A change
    to that port cut helium and its two Talos VMs (including the
    Kubernetes API address `.160`) off VLAN 10 until it was reverted.

    Before you change a port, read which switch and port each NIC is on.
    UniFi devices send LLDP every 30 seconds:

    ```sh
    for n in nic0 nic1; do
      echo "$n: $(timeout 35 tcpdump -nn -v -i $n -c 1 'ether proto 0x88cc' 2>/dev/null \
        | grep -oP '(System Name|Port Description|Port ID) TLV.*: \K.*' | paste -sd' ')"
    done
    ```

    Never change the port of `nic1`: it carries management, the VMs, and
    corosync `link1`.

The ports of the 1GbE `nic0` of each node must carry **only** the
corosync VLAN, **untagged**:

| UniFi port setting | Value |
|---|---|
| Native VLAN / Network | Corosync (VLAN 100) |
| Tagged VLAN Management | Block All (no VLAN 10, no other VLAN) |

The nodes put the corosync address directly on `nic0`, with no VLAN
sub-interface. So the switch must send corosync frames without a tag.
If VLAN 100 is *tagged* on the port and VLAN 10 is native, `nic0` is on
VLAN 10 and corosync `link0` stops. The cluster stays up on `link1`
(VLAN 10), but it has no redundant link.

State on 2026-12-05, from a `tcpdump -e` capture on `nic0` of every node:
`nic0` receives untagged VLAN 100 frames (corosync and the gateway
`10.10.100.1`) and no tagged frames. All four corosync links on each node
are connected.

To change the ports:

1. Check that the cluster is healthy before you start. On any node:

    ```sh
    pvecm status | grep Quorate            # Quorate: Yes
    corosync-cfgtool -s                    # every node "connected" on LINK ID 0 and LINK ID 1
    ```

2. In UniFi, change **one** `nic0` port at a time: today the Cloud
   Gateway Fiber ports `eth0`, `eth1` and `eth2` (UniFi shows them as
   ports 1 to 3 of the gateway) for helium, neon and argon. Set the values
   in the table above, and apply.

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
Native VLAN Management (10) at once. Do not change a `nic1` port during
this work: `link1` is the fallback.

Each node also keeps its USB 2.5GbE adapter (the old storage NIC) as
`nic2`, cabled to the second Flex switch. It has no address and no job
yet. The `network` role pins the name `nic2` to each adapter's MAC
(`pve_nic_mac_overrides` in `ansible/inventory/host_vars/`). On
2026-12-05 its switch ports sent VLAN 10 untagged and every other VLAN
tagged. Before `nic2` gets a job, set those ports to only the VLAN it
needs, and fix argon's link (1 Gb/s: check the cable).

## DNS

| Who asks | Resolver | How `*.lab.pcenicni.dev` resolves |
|---|---|---|
| LAN clients | Pi-hole `192.168.1.127` | dnsmasq wildcard `address=/.lab.pcenicni.dev/192.168.10.240`. Exact local records win over the wildcard |
| Pods | CoreDNS | `argocd/dev/manifests/coredns/` points selected hosts straight at Traefik |
| kube-apiserver (host network) | Node resolver | `StaticHostConfig` in each `cp-*.yaml` patch maps `auth.lab.pcenicni.dev` → `192.168.10.240` |

TLS certificates come from Let's Encrypt through a Cloudflare DNS-01
challenge on the `pcenicni.dev` zone, so no inbound port forward is
needed for certificates.

## Inbound from the internet

All public web services enter through one reverse proxy in the DMZ
(VLAN 60). The services themselves stay on their internal networks. The
proxy reaches each one through a single firewall rule for that service's
address and port. If the proxy is compromised, the attacker can reach
only those published ports, not the rest of the lab.

```mermaid
flowchart LR
    Internet(("Internet")) -->|"TCP 443"| GW["Cloud Gateway Fiber<br/>port forward"]
    subgraph DMZ["DMZ · VLAN 60"]
        RP["Reverse proxy<br/>192.168.60.10<br/>Caddy · TLS"]
    end
    subgraph MGMT["Management · VLAN 10"]
        JF["Mac Mini · Jellyfin<br/>:8096"]
    end
    GW --> RP
    RP -->|"firewall rule:<br/>192.168.60.10 → Mac Mini:8096 only"| JF
    RP -.-x|"blocked"| Other["Proxmox, Talos,<br/>Kubernetes, NAS"]
```

### Published services

| Public name | Service | Internal target | Notes |
|---|---|---|---|
| `nikflix.ca` | Jellyfin | Mac Mini (VLAN 10), port `8096` | Jellyfin handles its own login, so its apps keep working. The proxy does not add authentik forward-auth |

### Reverse proxy

| Item | Value |
|---|---|
| Host | One Raspberry Pi in [Rack 1](../hardware/rack-1-compute.md) (which one is TBD), on a Flex 2.5GbE PoE port with native VLAN 60 |
| Address | `192.168.60.10` (planned), static |
| Software | Caddy (planned). It gets Let's Encrypt certificates and redirects HTTP to HTTPS |
| Port forwards on the gateway | WAN TCP 443 → `192.168.60.10:443`. Also WAN TCP 80 → `192.168.60.10:80` if the certificates use the HTTP-01 challenge |

A Proxmox VM cannot be the proxy, because node ports carry only one
native VLAN (VLAN 10), and tagged VLANs do not work on them.

### DNS for public services

| Who asks | Record | Points at |
|---|---|---|
| Internet | `nikflix.ca` `A` record | The WAN IP address. Set it **DNS only**, not proxied: Cloudflare's proxy does not allow video streaming |
| LAN clients | Pi-hole local record for `nikflix.ca` | `192.168.60.10`, so LAN traffic does not leave through the gateway and come back |

### Add another public service

1. Add a route for the new name to the reverse proxy.
2. Add one firewall rule: `192.168.60.10` to the service's address and
   port only.
3. Add the public DNS record and the Pi-hole local record.
4. Add a row to [Published services](#published-services).

### Hardening

- Turn on Jellyfin's login-attempt limit, and use strong passwords for
  every Jellyfin user. Turn off the admin account for remote logins if
  you do not need it.
- Run fail2ban or CrowdSec on the proxy against the proxy's access log.
- Keep UniFi IPS on for WAN traffic to the DMZ.

### Replaces Pangolin

Pangolin used to publish services through a public `*.pcenicni.dev`
wildcard. Pangolin is removed, and the DMZ reverse proxy replaces it.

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

### Other inbound traffic

WireGuard (UDP `51820` on `192.168.10.244`) is the only other port
forward: WAN UDP 51820 → `192.168.10.244:51820`. It is a VPN, not a web
service, so it does not go through the reverse proxy.

!!! note "Change for your lab"
    Replace the subnets, node IPs, MetalLB range, the Pi-hole wildcard,
    and the domain. Search the repository with
    `grep -rn '192.168.10\|lab.pcenicni.dev' ansible development argocd`.
