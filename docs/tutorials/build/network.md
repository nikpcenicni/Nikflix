# 1. Network

This step creates the two node networks and sets the switch ports.
Ansible assumes this step is complete. It does not configure switches.

Each node has two NICs, and each NIC has its own switch:

| NIC | Switch | Native VLAN | Carries |
|---|---|---|---|
| `nic0` 1GbE onboard | Flex A | 100 | Corosync only |
| `nic1` 2.5GbE M.2 → `vmbr0` | Flex B | 10 | Management, VMs, Kubernetes, storage, corosync fallback |

## Procedure

1. In UniFi, create these networks. Use the subnets in
   [Networking](../../reference/networking.md#vlans):

    | Name | VLAN ID | Subnet | DHCP |
    |---|---|---|---|
    | Management | 10 | `192.168.10.0/24` | On, but keep `.10`-`.60`, `.101`-`.126`, `.160`, and `.240`-`.245` outside the range |
    | Corosync | 100 | `10.10.100.0/24` | Off |

2. Set the native VLAN of each node-facing port, as in the
   [port map](../../reference/networking.md#physical-port-map):

    - Flex A ports for `nic0` → native VLAN **100**.
    - Flex B ports for `nic1` → native VLAN **10**.

3. Cable each node: `nic0` (1GbE onboard) to Flex A, `nic1` (2.5GbE M.2)
   to the same port number on Flex B.

4. Record each cable on the rack page (see
   [Racks](../../hardware/README.md)), and the native VLAN of each port in
   the [per-switch table](../../reference/port-map.md#per-switch-port-tables).

5. In your DNS server, add a wildcard that points the lab domain at
   Traefik's future address. For Pi-hole v6, add this line to
   `misc.dnsmasq_lines`:

    ```text
    address=/.lab.pcenicni.dev/192.168.10.240
    ```

## Check

Install Proxmox on each node with its management IP on `vmbr0`/`nic1`
(step 2 starts from there). Then, from your workstation:

```sh
ping -c1 192.168.10.10 && ping -c1 192.168.10.20 && ping -c1 192.168.10.30
```

!!! note "Change for your lab"
    VLAN IDs and subnets are in `ansible/inventory/group_vars/all.yml`
    (`pve_corosync_vlan`) and
    `ansible/inventory/host_vars/*.yml`.
