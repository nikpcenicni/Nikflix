# Proxmox Cluster Architecture

The cluster name is `noble`. Node names come from noble gases, in periodic
table order. Today, 3 nodes are active. 4 more nodes are planned, one
for each remaining EliteDesk in Rack 1. The planned nodes continue the
same naming convention, through oganesson (Og), the last noble gas.

| Node | Element | Status | Management (VLAN 10) | Corosync (VLAN 100) | Location |
|------|---------|--------|-----------------------|----------------------|----------|
| helium | He | active (founder) | 192.168.10.10 | 10.10.100.10 | Rack 1, U9 |
| neon | Ne | active | 192.168.10.20 | 10.10.100.20 | Rack 1, U10 |
| argon | Ar | active | 192.168.10.30 | 10.10.100.30 | Rack 1, U11 |
| krypton | Kr | planned | 192.168.10.40 | 10.10.100.40 | Rack 1, U12 |
| xenon | Xe | planned | 192.168.10.50 | 10.10.100.50 | Rack 1, U13 |
| radon | Rn | planned | 192.168.10.60 | 10.10.100.60 | Rack 1, U14 |
| oganesson | Og | planned | 192.168.10.70 | 10.10.100.70 | Rack 1, U15 |

The planned IP addresses in the table above continue the existing
`.10` / `.20` / `.30` pattern. The repo does not reserve these IP
addresses yet. Before you provision a new node, reserve its two IP
addresses in UniFi (see
[Notable design decisions](#notable-design-decisions--lessons-learned)).
Then add matching entries to `inventory/hosts.yml` and
`inventory/host_vars/`. helium, neon and argon are HP ProDesk 400 G5
Desktop Mini PCs, and the planned nodes are HP EliteDesk 800 Mini PCs, in
[Rack 1](../../hardware/rack-1-compute.md).

## Cluster membership

```mermaid
graph TB
    subgraph noble["Proxmox VE Cluster: noble"]
        He["helium<br/>node id 1 · founder"]
        Ar["argon<br/>node id 2"]
        Ne["neon<br/>node id 3"]
        Kr["krypton<br/>node id 4 (planned)"]
        Xe["xenon<br/>node id 5 (planned)"]
        Rn["radon<br/>node id 6 (planned)"]
        Og["oganesson<br/>node id 7 (planned)"]
    end

    classDef active fill:#2d6a4f,stroke:#1b4332,color:#fff
    classDef planned fill:none,stroke:#888,stroke-dasharray: 5 5,color:#888
    class He,Ar,Ne active
    class Kr,Xe,Rn,Og planned
```

The `pvecm` command assigns node IDs in join order, not by the naming
convention. Helium is node 1 because it is `groups['noble'][0]` in the
inventory. The inventory marks helium as the founder node. Today neon is
node 2 and argon is node 3 (`pvecm nodes`, 2026-12-06). This order
depended only on which node's `pvecm add` command finished first when the
cluster was formed.
The order does not follow alphabetical or periodic table order.

The `votequorum` service sets `expected_votes` and `quorum`
automatically. Currently the cluster has 3 votes and a quorum of 2. At 7
nodes, the cluster has 7 votes and a quorum of 4. It survives the loss of
3 nodes.

The target of 7 nodes is an odd count, so the cluster needs no quorum
device (QDevice). In any network partition, one side has a majority. An
earlier 6-node design needed a QDevice to break a 3-3 tie.

NOTE: The node count is even while you add nodes (4 and 6). At an even
count, a half-and-half partition loses quorum on both sides. Add the
planned nodes close together, so the cluster does not stay at an even
count for long.

## Per-node network layout

Each node has three physical Network Interface Cards (NICs). Each
connects to one network, on its own switch:

- **`nic0`** (1GbE onboard) carries only corosync, the cluster heartbeat.
  It has no bridge and no gateway.
- **`nic1`** (2.5GbE M.2 adapter) carries `vmbr0`, the VLAN-aware Linux
  bridge. The Proxmox host's management IP is on `vmbr0`, and every Talos
  VM attaches to it. It also carries the VMs' storage traffic (NFS) and
  the corosync fallback link.
- **`nic2`** (USB 2.5GbE adapter) carries the storage network (VLAN 110,
  `10.10.110.0/24`). It has no bridge and no gateway, like `nic0`. Only
  the hosts are on it for now; it becomes a bridge (`vmbr1`) when VMs or
  the NAS join.

```mermaid
graph LR
    subgraph node["Proxmox node (e.g. helium)"]
        nic0["nic0<br/>1GbE onboard"]
        nic1["nic1<br/>2.5GbE M.2 adapter"]
        nic2["nic2<br/>USB 2.5GbE adapter"]
        vmbr0["vmbr0<br/>Linux bridge, VLAN-aware"]
    end

    nic0 -->|"native VLAN 100<br/>no bridge, no gateway"| corosync[("Corosync network<br/>10.10.100.0/24")]
    nic2 -->|"native VLAN 110<br/>no bridge, no gateway"| storage[("Storage network<br/>10.10.110.0/24<br/>hosts only for now")]
    nic1 --> vmbr0
    vmbr0 -->|"native VLAN 10<br/>gateway .1"| mgmt[("Management network<br/>192.168.10.0/24<br/>host, VMs, VM storage, corosync link1")]
```

All three VLANs are native and untagged on their switch ports, not
802.1Q tagged. A `tcpdump` capture confirmed this (see
[Notable design decisions](#notable-design-decisions--lessons-learned)).
The config for `nic0` and `nic2` puts the IP address directly on the
interface. The config does not use `.VLAN` sub-interfaces.

**Why three networks.** Each port carries only one native VLAN, so each
network needs its own NIC:

- Corosync keeps its own link. It needs low and steady latency, not
  bandwidth, and a busy link can cost the cluster quorum.
- Storage gets its own link, so storage traffic (later Longhorn
  replication and NAS traffic) does not compete with VM and Kubernetes
  traffic, and stays off the gateway and its IPS.

An earlier storage network (VLAN 80 on `nic2`) was retired on
2026-12-04 and replaced by VLAN 110 on 2026-12-05. The `network` role
(`roles/network/tasks/storage.yml`) writes `/etc/network/interfaces.d/storage`,
keeps the installer's `iface nic2 inet manual` placeholder, and removes
placeholders for old `enx<MAC>` names. `nic2` is pinned to the adapter's
MAC; a pinned NIC that is idle under another name is renamed live.
For the switch side, see
[Networking: Set up the storage network](../networking.md#set-up-the-storage-network). For the corosync
switch port settings, see
[Networking: Set the corosync switch ports](../networking.md#set-the-corosync-switch-ports).

## Physical switching

As UniFi and LLDP show it (2026-12-05):

```mermaid
graph TB
    GW["UniFi Cloud Gateway Fiber<br/>router"]
    Core["r1-core<br/>core switch · Rack 1, U1"]
    FM["r1-mgmt<br/>VLAN 10 (management)"]
    FN["r1-storage<br/>VLAN 110 (storage)"]

    GW <-->|"fiber · 10G"| Core
    Core <-->|"port 8 · 10G"| FM
    Core <-->|"port 7 · 10G"| FN

    subgraph He["helium · U9"]
        He0["nic0 · 1GbE"]
        He1["nic1 · 2.5GbE"]
        He2["nic2 · USB"]
    end
    subgraph Ne["neon · U10"]
        Ne0["nic0 · 1GbE"]
        Ne1["nic1 · 2.5GbE"]
        Ne2["nic2 · USB"]
    end
    subgraph Ar["argon · U11"]
        Ar0["nic0 · 1GbE"]
        Ar1["nic1 · 2.5GbE"]
        Ar2["nic2 · USB"]
    end

    He0 ---|"port 1 · VLAN 100"| GW
    Ne0 ---|"port 2 · VLAN 100"| GW
    Ar0 ---|"port 3 · VLAN 100"| GW

    He1 ---|"port 1"| FM
    Ne1 ---|"port 2"| FM
    Ar1 ---|"port 3"| FM

    He2 ---|"port 1"| FN
    Ne2 ---|"port 2"| FN
    Ar2 ---|"port 3"| FN
```

The corosync NICs (`nic0`) connect straight to the gateway's ports 1 to
3, which carry only VLAN 100, untagged. The management NICs (`nic1`)
are all on `r1-mgmt`, so node-to-node management traffic does not cross
an inter-switch link. All of this equipment belongs to the same
UniFi-managed network. This shared network is why the live gateway and
multicast Domain Name System (mDNS) reflection occur (see
[Notable design decisions](#notable-design-decisions--lessons-learned)).
The ports are on the [port map](../port-map.md#per-switch-port-tables).

## Corosync link redundancy

The `cluster.yml` playbook configures corosync with two links per node.
With this design, a problem with the dedicated corosync NIC, VLAN, or
switch port does not cost the cluster quorum:

```mermaid
graph LR
    subgraph A["Any node A"]
        A0["nic0: 10.10.100.x"]
        A1["vmbr0: 192.168.10.x"]
    end
    subgraph B["Any node B"]
        B0["nic0: 10.10.100.y"]
        B1["vmbr0: 192.168.10.y"]
    end
    A0 -.->|"link0 (primary)"| B0
    A1 -.->|"link1 (fallback)"| B1
```

`link0` is the dedicated, otherwise idle corosync network. It has low
latency because no other traffic competes for it. `link1` uses the
management network as a fallback link. The management network also
carries Secure Shell (SSH), Application Programming Interface (API), and
Graphical User Interface (GUI) traffic. This is why `link1` is the
fallback link, not the primary link.

## Ansible automation pipeline

```mermaid
flowchart TD
    Start(["ansible-playbook<br/>playbooks/bootstrap.yml"])
    Start --> SSH["ssh_bootstrap.yml<br/>install SSH key (password once)"]
    SSH --> Update["update.yml<br/>common role: apt, repos, timezone, unattended-upgrades"]
    Update --> Harden["harden.yml<br/>hardening role: SSH, sysctl, fail2ban, auditd"]
    Harden --> Network["network.yml<br/>network role: corosync VLAN, NIC names"]
    Network --> Cluster["cluster.yml<br/>cluster role: pvecm create/add, dual-link corosync"]
    Cluster --> Done(["quorate noble cluster"])

    Uncluster["uncluster.yml<br/>(separate, guarded by uncluster_confirm)"] -.->|reverses| Cluster
```

Each stage carries a tag: `ssh_bootstrap`, `update`, `harden`, `network`,
or `cluster`. These tags let `bootstrap.yml` run end-to-end on fresh
nodes. The tags also let you re-enter the playbook at a single stage, for
example with `--tags network` or `--skip-tags ssh_bootstrap`. See
`ansible/README.md` for the full command reference and the caveats for
each stage.

## Cluster formation sequence

This sequence shows what happens inside `cluster.yml` when a new node
joins the cluster:

```mermaid
sequenceDiagram
    participant Ctrl as Ansible controller
    participant Founder as helium (founder)
    participant Joiner as new node

    Ctrl->>Founder: pvecm create noble --link0 --link1
    Founder-->>Ctrl: /etc/pve/corosync.conf created, quorate (1/1)

    Ctrl->>Joiner: generate root SSH keypair (if missing)
    Ctrl->>Founder: trust joiner's pubkey / vice versa
    Note over Ctrl,Founder: node-to-node root trust,<br/>separate from the controller's own key

    Ctrl->>Joiner: pvecm add helium --use_ssh 1 --link0 --link1
    Joiner->>Founder: SSH as root (key-based)
    Founder-->>Joiner: corosync auth key + config
    Joiner-->>Ctrl: /etc/pve/corosync.conf created

    Ctrl->>Joiner: verify pvecm status shows Quorate: Yes
```

The playbook chains `pvecm add` and `pvecm create` with a check for the
file `/etc/pve/corosync.conf` afterward. If the file does not exist, the
playbook retries the command. Both commands have exited with status `0`
while a step silently failed. The whole join play uses
`any_errors_fatal: true` and `serial: 1`. With this setting, one node's
failure halts the playbook before the next node acts against an
unconfirmed cluster state.

## Extending to 7 nodes

1. Rack and cable the new node. Connect the 2.5GbE port to a free Flex
   Mgmt port (ports 4 to 6, native VLAN 10). The 1GbE (corosync) port
   needs a port with native VLAN 100 and nothing tagged. The gateway's
   1G ports are all in use, so decide where corosync goes first (see the
   [port map open items](../port-map.md#open-items)). Record the cables
   on the [rack page](../../hardware/README.md).
2. Reserve its 2 IP addresses (management and corosync) in UniFi, outside
   the Dynamic Host Configuration Protocol (DHCP) range. Match the table
   at the top of this document.
3. Add the node to `inventory/hosts.yml` under the `noble` group. Create
   `inventory/host_vars/<name>.yml` with `pve_corosync_ip`. Copy an
   existing host's file as a template.
4. Run `ansible-playbook playbooks/bootstrap.yml -l <name>` to bring only
   the new node through the SSH bootstrap, update, harden, and network
   stages. Then run `ansible-playbook playbooks/cluster.yml` (without
   `-l`, since this stage needs the whole group) to join the node to the
   cluster. The `cluster.yml` playbook only acts on nodes that are not
   already in the cluster, so it leaves existing nodes alone.
5. Add the next planned node soon, so the cluster does not stay at an
   even node count (see [Cluster membership](#cluster-membership)).

## Notable design decisions / lessons learned

These decisions came up during the actual buildout. They shape why the
config looks the way it does. Read this section before you change the
network or cluster roles.

- **Native and untagged VLANs, not tagged trunks.** The corosync
  (VLAN 100) and management (VLAN 10) switch ports send and expect
  untagged frames, not 802.1Q-tagged frames. The retired storage port
  (VLAN 80) did the same. The first attempts used tagged
  `nic0.100` and `nic2.80` sub-interfaces. These attempts failed silently:
  the interface stayed up, it received an address, but no connectivity
  worked. A `tcpdump -e` capture on the raw interface diagnosed the fault.
  Confirm the framing with `tcpdump` before you assume a switch port's
  tagging mode.
- **Shared with existing UniFi infrastructure.** The corosync VLAN (and
  the retired storage VLAN) are not freshly isolated segments. They come from an
  existing UniFi home network. Each VLAN has a live gateway (`.1`) that
  performs Internet Group Management Protocol (IGMP) and mDNS reflection.
  Both subnets turn off DHCP for the reserved node IP addresses, to avoid
  address collisions. Disable DHCP the same way on any new subnet used by
  future nodes.
- **NIC names are pinned to MAC addresses.** The Proxmox installer
  creates `/usr/local/lib/systemd/network/50-pmx-nic{0,1}.link` files to
  pin NIC names to MAC addresses. If a NIC is replaced (for example, the
  2.5GbE M.2 adapter that is now `nic1`), the old rule points at a MAC
  that no longer exists. Set `pve_nic_mac_overrides` in the node's
  host_vars file. The `network` role writes matching `.link` files and
  rebuilds the initramfs. The new names apply at the next reboot. The
  role does not rename a live interface, because `nic1` carries `vmbr0`.
  (An earlier helium-only `pve_nic2_mac_override` did the same for the
  retired USB `nic2`.)
- **`pvecm add` and `pvecm create` can exit with status 0 after a silent
  failure.** During the initial cluster formation, one of these commands
  returned success, but it never created `/etc/pve/corosync.conf`. Both
  commands are now chained with `&& test -f /etc/pve/corosync.conf`. The
  playbook retries based on this file check, not on the command's own
  exit code.
- **`any_errors_fatal` matters with `serial: 1`.** Without
  `any_errors_fatal`, a failure on one node in a serial batch does not
  stop Ansible from moving on to the next node. This gap caused the
  initial cluster join to end up with two nodes attempting to join
  against an unconfirmed cluster state. Both `cluster.yml` and
  `uncluster.yml` set `any_errors_fatal`.
