# Add a Proxmox node

<p class="lead">Add a new node (for example <code>krypton</code>) to the
<code>noble</code> cluster. The node names come from the noble gases, in
periodic-table order.</p>

## 1. Reserve addresses

Follow the `.10 / .20 / .30` pattern. These addresses are outside the
VLAN 10 DHCP pool (`.130`-`.159`), and VLANs 100 and 110 have no DHCP,
so there is nothing to reserve in UniFi for the node itself:

| Node | Management | Corosync | Storage |
|---|---|---|---|
| krypton | `192.168.10.40` | `10.10.100.40` | `10.10.110.40` |
| xenon | `192.168.10.50` | `10.10.100.50` | `10.10.110.50` |
| radon | `192.168.10.60` | `10.10.100.60` | `10.10.110.60` |
| oganesson | `192.168.10.70` | `10.10.100.70` | `10.10.110.70` |

## 2. Cable it

| NIC | Goes to | Native VLAN | Tagged | Carries |
|---|---|---|---|---|
| `nic0` 1GbE onboard | A port with native VLAN 100 | 100 (corosync) | Block All | Corosync only |
| `nic1` 2.5GbE M.2 | Next free `r1-mgmt` port (4 to 6) | 10 (Management) | - | Management, VMs, VM storage, corosync fallback |
| `nic2` USB 2.5GbE | Next free `r1-storage` port (4 to 8) | 110 (storage) | Block All | Storage between the hosts |

The existing nodes' `nic0` ports are the Cloud Gateway Fiber's ports 1 to
3, and the gateway has no free 1G port. Decide where the new node's
corosync port goes before you cable it (see the
[port map open items](../reference/port-map.md#open-items)).

Before you change any switch port, find it with LLDP from the node (see
[Set the corosync switch ports](../reference/networking.md#set-the-corosync-switch-ports)).

Record each cable on the rack page for the node's rack (see
[Racks](../hardware/README.md)). Record the native VLAN of each port in the
[port table](../reference/port-map.md#per-switch-port-tables).

## 3. Install Proxmox

Install Proxmox VE with hostname `krypton` and the management IP on
`nic1`. Then check the NIC names:

```sh
ls /usr/local/lib/systemd/network/   # expect 50-pmx-nic0.link and 50-pmx-nic1.link
ip -br link                          # nic0 = 1GbE onboard, nic1 = 2.5GbE M.2
```

If a name is missing or on the wrong NIC, note the MAC address of each NIC
for the next step.

## 4. Add it to the inventory

```yaml title="ansible/inventory/hosts.yml"
        krypton:
          ansible_host: 192.168.10.40
```

```yaml title="ansible/inventory/host_vars/krypton.yml"
---
pve_storage_ip: 10.10.110.40
pve_corosync_ip: 10.10.100.40
# only if a NIC name was missing or wrong (applies at the next reboot):
# pve_nic_mac_overrides:
#   nic0: "xx:xx:xx:xx:xx:xx"
#   nic1: "xx:xx:xx:xx:xx:xx"
```

## 5. Bootstrap and join

```sh
cd ansible
ansible-playbook playbooks/bootstrap.yml -l krypton --skip-tags cluster
ansible-playbook playbooks/cluster.yml        # whole group; skips existing members
```

## Check

```sh
ssh root@192.168.10.10 pvecm status
```

`Quorate: Yes`, with one more node and one more vote than before.

!!! warning "Even node counts"
    At 4 or 6 nodes, a half-and-half split loses quorum on both sides.
    Add the planned nodes close together, so the cluster reaches the
    odd-count target of 7 quickly. At 7 nodes, no QDevice is needed.

The Proxmox exporter reads the whole cluster through one API endpoint, so
the new node shows up in Grafana with no change.
