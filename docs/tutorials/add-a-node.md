# Add a Proxmox node

<p class="lead">Add a new node (for example <code>krypton</code>) to the
<code>noble</code> cluster. The node names come from the noble gases, in
periodic-table order.</p>

## 1. Reserve addresses

Follow the `.10 / .20 / .30` pattern. In UniFi, reserve outside DHCP:

| Node | Management | Corosync |
|---|---|---|
| krypton | `192.168.10.40` | `10.10.100.40` |
| xenon | `192.168.10.50` | `10.10.100.50` |
| radon | `192.168.10.60` | `10.10.100.60` |
| oganesson | `192.168.10.70` | `10.10.100.70` |

## 2. Cable it

Each node has two NICs. Use the same port number on Flex A and Flex B.

| NIC | Goes to | Native VLAN | Carries |
|---|---|---|---|
| `nic0` 1GbE onboard | Flex A | 100 | Corosync only |
| `nic1` 2.5GbE M.2 | Flex B | 10 | Management, VMs, storage, corosync fallback |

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
