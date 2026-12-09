# Worker nodes and RAM shuffle

<p class="lead">The plan to move the Kubernetes workers to two new nodes,
krypton and xenon, and then to move the RAM between the nodes, so that
each worker has 32 GB. It gives the steps in order. Status: planned
(2026-12-09).</p>

## Why

On 2026-12-09 the three workers had 92–97% (argon, helium) and 75% (neon)
of their memory reserved by pod requests. The control-plane VMs used
80–93% of their memory. Each Proxmox node has only 16 GB, and the
control-plane VM and the worker VM share it.

The plan:

- Two new nodes, krypton and xenon. Each runs one worker VM.
- The three existing nodes run only the control-plane VMs.
- The three old worker VMs are removed. Two large workers replace them.
- After the move, the RAM sticks move between the nodes (the
  [shuffle](#4-shuffle-the-ram)), so that each worker node has 32 GB. One
  new 16 GB stick completes it.

With 32 GB in each worker node, one worker can hold all the pods
(22 GiB of requests on 2026-12-09). Thus a worker can fail, or get an
upgrade, and all apps stay up.

## RAM today

From `dmidecode -t 17` on each node (2026-12-09). Each node has two
SO-DIMM slots. Each node has one stick and one empty slot.

| Node | Model | CPU | `DIMM1` | `DIMM3` | Stick |
|---|---|---|---|---|---|
| helium | HP ProDesk 400 G5 Desktop Mini | i5-9500T, 6 cores | 16 GB | Empty | Samsung `M471A2K43CB1-CTD`, DDR4-2666, dual rank |
| neon | HP ProDesk 400 G5 Desktop Mini | i5-9500T, 6 cores | 16 GB | Empty | Samsung `M471A2K43DB1-CTD`, DDR4-2666, dual rank |
| argon | HP ProDesk 400 G5 Desktop Mini | i5-9500T, 6 cores | Empty | 16 GB | Micron `16ATF2G64HZ-2G6E1`, DDR4-2666, dual rank |

HP gives 32 GB as the maximum RAM for the ProDesk 400 G5 Desktop Mini.

## Hardware to buy

| Item | Count | For | Note |
|---|---|---|---|
| HP EliteDesk 800 G5 Mini, i5-9500T, 16 GB (2 × 8 GB), 256 GB NVMe (renewed) | 2 | krypton, xenon | The same CPU as the existing nodes. Up to 64 GB RAM. Two M.2 NVMe slots and one 2.5-inch SATA bay (check the second M.2 slot when the node arrives) |
| 16 GB DDR4-2666 SO-DIMM, non-ECC, unbuffered, dual rank (for example Timetec `76TT26NUSXXX-16G`) | 1 | xenon, in step 6 of the shuffle | The same type as the existing sticks |
| 512 GB NVMe for Longhorn | 0 now | Later | Not necessary at the start. See [Storage](#storage) |

The VMs use the CPU type `x86-64-v2-AES`. Thus a VM can move between the
ProDesk and the EliteDesk nodes.

## Target layout

| Node | RAM after the shuffle | VM | VM memory | vCPU | Disks |
|---|---|---|---|---|---|
| helium | 8 GB (1 stick) | `talos-dev-cp-helium` (201) | 5 GiB | 3 | 20 GB boot |
| neon | 8 GB (1 stick) | `talos-dev-cp-neon` (203) | 5 GiB | 3 | 20 GB boot |
| argon | 8 GB (1 stick) | `talos-dev-cp-argon` (205) | 5 GiB | 3 | 20 GB boot |
| krypton | 32 GB (2 × 16 GB) | `talos-dev-worker-krypton` (207) | 28 GiB | 6 | 60 GB boot, 100 GB Longhorn |
| xenon | 32 GB (2 × 16 GB) | `talos-dev-worker-xenon` (208) | 28 GiB | 6 | 60 GB boot, 100 GB Longhorn |

Proxmox itself uses about 1.3–1.8 GiB on each node. On an 8 GB node, a
5 GiB control-plane VM leaves about 1 GiB free. If a control-plane node
has less than 500 MB available, set its VM back to 4 GiB.

Proxmox has five nodes. Five is an odd number, so the cluster needs no
QDevice.

### Storage

Most app data is on the NAS (NFS). The app volumes on the workers held
about 15 GB in total on 2026-12-09 (their requests are 193 GiB). Thus
Longhorn starts on a second virtual disk (100 GB) on each new node's
`local-lvm`:

- Keep two Longhorn replicas, one on each worker.
- Set the Longhorn over-provisioning to 300–500%, because the volumes
  request much more space than they use.
- Add a physical NVMe drive later, when the Longhorn disk is more than
  60% full. Longhorn can add the new disk and move the replicas to it
  while the apps run.

## 1. Prepare the new nodes

Do these steps on each new node before it goes into the rack.

1. Test the RAM. Run memtest86+ for one full pass with both 8 GB sticks
   installed. Also test the new 16 GB stick: put it in one of the new
   nodes alone, and run one more pass.
2. Test the NVMe drive: `smartctl -a /dev/nvme0n1`. The critical warning
   must be 0, and the media errors must be 0.
3. Look for the second M.2 slot, and record it on the
   [Rack 1](../hardware/rack-1-compute.md#compute-nodes) page.
4. Remove the Wi-Fi card. Install the M.2 (A+E key) to 2.5GbE adapter in
   its slot, and the port plate in the Flex IO opening, as on the
   existing nodes.
5. In the BIOS (F10):
    - Install the latest BIOS from HP.
    - Turn on VT-x and VT-d.
    - Set *After Power Loss* to *Power On*.
    - Set up Intel AMT (vPro), so that you can see the screen without a
      monitor.

## 2. Add krypton and xenon to Proxmox

Follow [Add a Proxmox node](../tutorials/add-a-node.md), first for
krypton (`192.168.10.40`), then for xenon (`192.168.10.50`).

- In the Proxmox installer, set a smaller root (*Options*, `maxroot` 30 GB),
  so that `local-lvm` gets more of the 256 GB drive.
- Decide where the `nic0` (corosync) ports go before you cable the nodes.
  The gateway has no free 1G ports (see the
  [port map open items](../reference/port-map.md#open-items)).

## 3. Move the workers

1. Add the two workers to `development/terraform/locals.tf`:
   `talos-dev-worker-krypton` (VM 207, node krypton) and
   `talos-dev-worker-xenon` (VM 208, node xenon), each with 6 vCPU,
   13 GiB memory (`13 * 1024`), a 60 GB boot disk and a 100 GB Longhorn
   disk. They have 16 GB of RAM until the shuffle. Apply Terraform.
2. Add `development/talos/patches/worker-krypton.yaml` and
   `worker-xenon.yaml` (copy `worker-argon.yaml`, change the host name).
   Apply the configs as in `development/talos/README.md`, and give each
   VM a DHCP reservation in UniFi.
3. Install Longhorn on the two new workers (Phase 1 of the
   [Future stack](index.md#roadmap)), with the settings in
   [Storage](#storage).
4. Cordon the three old workers:
   `kubectl cordon talos-dev-worker-helium talos-dev-worker-neon talos-dev-worker-argon`.
5. Move each app's `local-path` volumes to Longhorn, one app at a time:
   stop the app, copy the data to a new Longhorn volume with a copy job,
   point the app at the new volume, then start the app. Its pods then
   start on the new workers.
6. When no pod with a volume is on an old worker, drain the old workers
   one at a time:
   `kubectl drain <worker> --ignore-daemonsets --delete-emptydir-data`.
7. Remove the three old workers from Kubernetes (`kubectl delete node`),
   then remove them from Terraform (set `enabled = false`) and apply.

Now helium, neon and argon run only their control-plane VMs.

## 4. Shuffle the RAM

The shuffle uses the new 16 GB stick as a buffer, so that no node is
ever without RAM. Each worker node stops once or twice, and each old
node stops once.

### Before you start

- The two new workers hold all the apps. The old workers are removed.
- Every stick passed memtest86+ ([step 1](#1-prepare-the-new-nodes)).
- Do the shuffle in one evening. While a worker node is off, the other
  worker has only 13 GiB. Pods that do not fit stay *Pending*, and their
  apps stop until the node is back (about 15 minutes for each stop).
- Have a monitor and a keyboard, or Intel AMT. HP BIOS can stop at start
  with a message that the memory changed. Then you must push a key
  (F1 or Enter).

### Sticks

| Name | Size | Starts in |
|---|---|---|
| H16 | 16 GB | helium |
| N16 | 16 GB | neon |
| A16 | 16 GB | argon |
| K8a, K8b | 8 GB each | krypton |
| X8a, X8b | 8 GB each | xenon |
| T16 | 16 GB (new) | Not installed |

### To stop a node

**A worker node (krypton or xenon):**

1. `kubectl drain talos-dev-worker-<node> --ignore-daemonsets --delete-emptydir-data`
2. Stop the VM from Proxmox: `qm shutdown <vmid>`
3. Stop the node: `shutdown -h now` on the node.

**A control-plane node (helium, neon or argon):**

1. Make sure that etcd is healthy, with three members:
   `talosctl -n <cp-ip> etcd status`
2. Stop the VM: `qm shutdown <vmid>`
3. Stop the node: `shutdown -h now` on the node.

Stop only one node at a time. etcd and Proxmox each continue with one
node off.

### To start a node again

1. Push the power button. If the BIOS stops at a memory message, push
   F1 or Enter.
2. On the node, check the sticks:
   `dmidecode -t 17 | grep -E 'Size|Locator'`
3. The VM starts by itself (`onboot: 1`).
4. For a worker: `kubectl uncordon talos-dev-worker-<node>`
5. For a control plane: wait until `talosctl -n <cp-ip> etcd status`
   shows three healthy members.

### Steps

| Step | Node off | Remove | Install | Node after | Free sticks after |
|---|---|---|---|---|---|
| 1 | xenon | X8a, X8b | T16 | 16 GB (T16) | X8a, X8b |
| 2 | helium | H16 | X8a | 8 GB (X8a) | X8b, H16 |
| 3 | neon | N16 | X8b | 8 GB (X8b) | H16, N16 |
| 4 | krypton | K8a, K8b | H16, N16 | 32 GB | K8a, K8b |
| 5 | argon | A16 | K8a | 8 GB (K8a) | K8b, A16 |
| 6 | xenon | none | A16 | 32 GB (T16, A16) | K8b |

At the end:

- helium, neon and argon have one 8 GB stick each.
- krypton and xenon have two 16 GB sticks each.
- K8b is the spare. Label it and keep it.

In steps 2, 3 and 5, put the 8 GB stick in the empty slot first. Then
remove the 16 GB stick. If the node does not start, put the 16 GB stick
back.

## 5. After the shuffle

1. Set the memory in `development/terraform/locals.tf`:
    - `talos-dev-worker-krypton` and `-xenon`: `28 * 1024`
    - the three control planes: `5 * 1024`
2. Apply Terraform. Then restart the VMs one at a time, so that they use
   the new memory: first the workers (drain, restart, uncordon), then
   each control plane (wait for etcd between them).
3. Check that each control-plane node has more than 500 MB available
   (`free -m` on the node). If not, set that VM back to `4 * 1024`.
4. Update the RAM in [Rack 1](../hardware/rack-1-compute.md#compute-nodes)
   and in [RAM today](#ram-today), and update the
   [Roadmap](../roadmap.md).
