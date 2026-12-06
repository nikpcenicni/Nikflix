# 1. Network

This step creates the three node networks and sets the switch ports.
Ansible assumes this step is complete. It does not configure switches.

Each node has three NICs. Each NIC is on its own switch and carries one native VLAN. In this lab:

| NIC | Connects to | Native VLAN | Carries |
|---|---|---|---|
| `nic0` 1GbE onboard | Cloud Gateway Fiber, ports 1-3 | 100 (tagged: Block All) | Corosync only |
| `nic1` 2.5GbE M.2 → `vmbr0` | `r1-mgmt` (USW Flex 2.5G 8), ports 1-3 | 10 | Management, VMs, Kubernetes, VM storage traffic, corosync fallback |
| `nic2` USB 2.5GbE | `r1-storage` (USW Flex 2.5G 8), ports 1-3 | 110 (tagged: Block All) | Storage between the hosts |

## Procedure

1. In UniFi, create these networks. Use the subnets in
   [Networking](../../reference/networking.md#vlans):

    | Name | VLAN ID | Subnet | DHCP |
    |---|---|---|---|
    | Management | 10 | `192.168.10.0/24` | On, pool `.130`-`.159` only (turn off *Auto-Scale Network* to edit it). This keeps the nodes, VMs, API address and MetalLB pool outside the pool |
    | Corosync | 100 | `10.10.100.0/24` | Off. Router: *Third-party Gateway* (VLAN only, not routed). Create it this way from the start: an existing network that you change keeps its subnet |
    | storage | 110 | `10.10.110.0/24` | Off. Router: *Third-party Gateway* (VLAN only, not routed) |

2. Set the native VLAN of each node-facing port, as in the
   [port map](../../reference/networking.md#physical-port-map):

    - `nic0` ports → native VLAN **100**, tagged VLANs **Block All**.
    - `nic1` ports → native VLAN **10**.
    - `nic2` ports → native VLAN **110**, tagged VLANs **Block All**.

3. Cable each node: `nic0` (1GbE onboard) to a corosync port, `nic1`
   (2.5GbE M.2) to the management switch, and `nic2` (USB 2.5GbE) to the
   storage switch. Use the same port number for the Nth node on each
   switch.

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
    (`pve_corosync_vlan`, `pve_storage_vlan`) and
    `ansible/inventory/host_vars/*.yml`.
