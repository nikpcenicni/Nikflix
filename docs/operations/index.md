# Operations

<p class="lead">Keeping the lab healthy, and getting it back when something
breaks.</p>

The settings and rebuild steps of each user service (media stack, Help
Desk, notifications) are under [Services](../services/index.md).

<div class="grid cards" markdown>

-   :material-lifebuoy:{ .lg .middle } **[Disaster recovery](disaster-recovery.md)**

    ---

    What to keep outside the lab, and runbooks for losing a VM, a node,
    the cluster, the network, or everything.

-   :material-wrench-clock:{ .lg .middle } **[Maintenance](maintenance.md)**

    ---

    Patching Proxmox, dependency updates, health checks, and the
    recovery drill.

-   :material-history:{ .lg .middle } **Completed migrations**

    ---

    One-time changes that are finished, kept as a record and to do
    again if needed: the [legacy stack migration](legacy-migration.md)
    (every service moved from the legacy hosts, 2026-12-05 and 06), the
    [authentik user migration](authentik-user-migration.md) (2026-12-05)
    and the [Cilium migration](cilium-migration.md) (2026-12-04).

</div>

## Quick health check

```sh
ssh -i ~/.ssh/id_ed25519_proxmox root@192.168.10.10 pvecm status | grep -E 'Quorate|Nodes'
kubectl get nodes
kubectl -n argocd get applications | grep -v 'Synced.*Healthy'
kubectl get certificates -A | grep -v True
```

All nodes are present and quorate. The last two commands print only the
header line when everything is fine.
