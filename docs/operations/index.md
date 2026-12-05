# Operations

<p class="lead">Keeping the lab healthy, and getting it back when something
breaks.</p>

<div class="grid cards" markdown>

-   :material-lifebuoy:{ .lg .middle } **[Disaster recovery](disaster-recovery.md)**

    ---

    What to keep outside the lab, and runbooks for losing a VM, a node,
    the cluster, the network, or everything.

-   :material-wrench-clock:{ .lg .middle } **[Maintenance](maintenance.md)**

    ---

    Patching Proxmox, dependency updates, health checks, and the
    recovery drill.

-   :material-movie-cog:{ .lg .middle } **[Media stack settings](media-stack.md)**

    ---

    The media apps' settings that are not in git: instances, languages,
    Seerr routing, request history, and how to rebuild them.

-   :material-account-arrow-right:{ .lg .middle } **[authentik user migration](authentik-user-migration.md)**

    ---

    How the legacy authentik's users and groups were copied, with
    passwords, and how to do it again.

-   :material-ticket-account:{ .lg .middle } **[Help desk requests](helpdesk-requests.md)**

    ---

    Request forms to invite a new user or change a family group, the
    account pickers synced from authentik, and how to carry requests out.

-   :material-swap-horizontal:{ .lg .middle } **[Cilium migration](cilium-migration.md)**

    ---

    Runbook to replace Flannel and kube-proxy with Cilium.

</div>

## Quick health check

```sh
ssh root@192.168.10.10 pvecm status | grep -E 'Quorate|Nodes'
kubectl get nodes
kubectl -n argocd get applications | grep -v 'Synced.*Healthy'
kubectl get certificates -A | grep -v True
```

All nodes are present and quorate. The last two commands print only the
header line when everything is fine.
