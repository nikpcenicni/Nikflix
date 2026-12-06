# Questions

<p class="lead">Common questions about the lab, and the design decisions
that are still open.</p>

## FAQ

??? question "Why Talos instead of Ubuntu or Debian for Kubernetes?"
    Talos is immutable and API-managed. It has no SSH and no package
    manager, and one YAML file defines each machine. This matches the
    rest of the lab, where every layer is declarative.

??? question "Why does Jellyfin run on a Mac Mini and not in the cluster?"
    Hardware transcoding is easy on bare metal. In the cluster it would
    need GPU passthrough into a VM. The Mac Mini mounts the same NAS
    library over SMB.

??? question "Why native (untagged) VLANs instead of tagged trunks?"
    Each NIC carries only one network, so tagging adds nothing. The first
    tries with tagged sub-interfaces (`nic0.100`) came up but passed no
    traffic. See [Proxmox lessons learned](reference/architecture/proxmox.md#notable-design-decisions--lessons-learned).

??? question "Why are the corosync and management NICs on different switches?"
    A fault or a busy link on one network cannot affect the other.
    Corosync, in particular, needs low and steady latency. Today the
    corosync NICs connect to the gateway's own ports, and the management
    NICs to a Flex switch.

??? question "Why is it called a development cluster if it runs real apps?"
    It stands in for the seven-node production design until the new
    hardware exists. See [Future stack](future/index.md).

??? question "Why `dash.lab.pcenicni.dev` and not `lab.pcenicni.dev` for Homepage?"
    A public `*.pcenicni.dev` wildcard for Pangolin used to cover the bare
    `lab.pcenicni.dev` name, so a client that asked public DNS reached the
    wrong place. Pangolin is removed. Delete its wildcard record in
    Cloudflare (see [Inbound from the internet](reference/networking.md#replaces-pangolin)).
    Homepage stays on `dash.`: moving it gains nothing, and it would break
    bookmarks and the allowed-host setting.

??? question "Is my app data backed up?"
    Not by the cluster. App data is on `local-path` volumes on each VM.
    Use each app's own backup to the NAS until Longhorn backups exist. See
    [Disaster recovery](operations/disaster-recovery.md).

??? question "Can I build this with different hardware or addresses?"
    Yes. Fork the repository and replace the values listed in each
    **Change for your lab** box in the [build tutorial](tutorials/build/index.md).

??? question "How do I get into an app from outside the house?"
    Users reach the public services on `nikflix.ca` (Jellyfin, Requests,
    Rewind, Books, the dashboard, Help Desk, notifications, the
    newsletter pages, and the account page). See
    [Services](services/index.md). For the admin apps on
    `*.lab.pcenicni.dev`, use a VPN: UniFi Teleport, or WireGuard
    (`wg.lab.pcenicni.dev` makes peer configs). See
    [Remote access (VPN)](reference/networking.md#remote-access-vpn).

??? question "A Renovate update broke an app. What now?"
    Revert the merge commit on `main`. ArgoCD rolls the app back within
    a few minutes. See [Maintenance](operations/maintenance.md#renovate-and-auto-merge).

## Open design decisions

| Decision | Options | Needed before | Status |
|---|---|---|---|
| Longhorn SSD attachment | PCIe passthrough (simple, no live migration) or a Proxmox-managed pool | First production VM | <span class="pill open">Open</span> |
| Longhorn on tainted control-plane nodes | Toleration only for Longhorn's DaemonSets | Workers join | <span class="pill open">Open</span> |
| S3 backup target on the NAS | Garage or SeaweedFS | Longhorn backups | <span class="pill open">Open</span> |
| Production Talos/Kubernetes versions | Pin at build time | Production cluster | <span class="pill open">Open</span> |
| Talos provisioning tooling | Ansible role, or Terraform + `talosctl` | Production cluster | <span class="pill open">Open</span> |
| VM CPU type | `x86-64-v2-AES` (portable) or `host` (faster) | Confirm all CPUs match | <span class="pill open">Open</span> |
| Cluster traffic VLAN | Keep VLAN 10, or a dedicated VLAN | If traffic grows | <span class="pill open">Open</span> |
| Quorum tie-breaker | None needed: the 7-node target has an odd vote count | - | <span class="pill ok">Decided</span> |
| Certificate issuer | Let's Encrypt via Cloudflare DNS-01 | - | <span class="pill ok">Decided</span> |
| VPN for torrents | PIA through a gluetun sidecar | - | <span class="pill ok">Decided</span> |
| NAS protocols | NFS for Talos, SMB for the Mac Mini | - | <span class="pill ok">Decided</span> |
| Public web ingress | One reverse proxy in the DMZ (VLAN 60); services stay internal, one firewall rule each | - | <span class="pill ok">Decided</span> |

Have a question that is not here?
[Open an issue](https://github.com/nikpcenicni/Nikflix/issues/new).
