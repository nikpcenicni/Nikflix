# Future stack

<p class="lead">Where the lab is going, and the order the work happens in.
For today's state and the short-term open items, see
<a href="../roadmap/">Roadmap</a>.
The full production design is in
<a href="production/">Production cluster</a>.</p>

## Today vs. target

| Area | Today | Target |
|---|---|---|
| Proxmox nodes | 3 (helium, neon, argon) | 7 (+ krypton, xenon, radon, oganesson). Odd count, so no QDevice |
| Kubernetes | `dev-noble`: 6 small VMs, 2 per node | Production: 3 control plane on old nodes, 4 workers on new nodes |
| Persistent storage | `local-path` (node-local, not replicated) | Longhorn on a dedicated SSD per node, replicated over the storage network (VLAN 110, 2.5GbE `nic2`) |
| Backups | App exports by hand | Longhorn snapshots to S3 (Garage or SeaweedFS) on the NAS |
| NAS | Interim OMV on VLAN 50 | Target NAS (MS-03, Rack 2) on VLAN 10 (NFS for Talos, SMB for the Mac Mini) |
| DNS automation | Pi-hole wildcard by hand | external-dns, scoped to externally exposed apps |
| External access | Jellyfin at `nikflix.ca`; `auth`, `help`, `request`, `rewind`, `books`, `dash`, `news`, `notify` and `inotify.nikflix.ca` through Nginx Proxy Manager in the DMZ, set by hand; `status.nikflix.ca` on a VPS; WireGuard for the lab | Traefik on three Raspberry Pi edge proxies with one virtual IP (keepalived), with external-dns for the public names only |
| Kyverno | 1 policy enforced, 2 audit | All policies enforced |

## Roadmap

<div class="nf-timeline" markdown>

<div class="step ok" markdown>
### Proxmox cluster `noble` <span class="pill ok">Done</span> { data-toc-label="Proxmox cluster noble" }
Three nodes, hardened, dual-link corosync, all through Ansible.
</div>

<div class="step ok" markdown>
### Development Kubernetes cluster <span class="pill ok">Done</span> { data-toc-label="Development Kubernetes cluster" }
Six Talos VMs, ArgoCD app-of-apps, SSO, TLS, monitoring, media stack.
</div>

<div class="step ok" markdown>
### Cilium migration <span class="pill ok">Done</span> { data-toc-label="Cilium migration" }
Cilium 1.20 replaced Flannel and kube-proxy on 2026-12-04. See the
[runbook](../operations/cilium-migration.md).
</div>

<div class="step ok" markdown>
### Enforce NetworkPolicies <span class="pill ok">Done</span> { data-toc-label="Enforce NetworkPolicies" }
Fixed for Cilium, tested one namespace at a time, and enforced with
automated sync since 2026-12-04.
</div>

<div class="step wip" markdown>
### Enforce Kyverno policies <span class="pill wip">In progress</span> { data-toc-label="Enforce Kyverno policies" }
Clear the audit findings, then switch `require-approved-registries` and
`require-resource-limits` to `Enforce`. Then make the Trivy CI scan fail
the build.
</div>

<div class="step" markdown>
### Phase 1 - Longhorn on today's nodes <span class="pill plan">Planned</span> { data-toc-label="Phase 1 - Longhorn on today's nodes" }
Put a new, trusted SATA SSD in helium, neon and argon (the generic drives
in helium and argon are untrusted). Run
Longhorn on the three control-plane VMs to prove the storage path.
</div>

<div class="step" markdown>
### Phase 2 - Add krypton, xenon, radon, oganesson <span class="pill plan">Planned</span> { data-toc-label="Phase 2 - Add krypton, xenon, radon, oganesson" }
Not bought yet. Buy four HP EliteDesk 800 Minis with the planned build in
[Rack 1](../hardware/rack-1-compute.md#compute-nodes) (U12 to U15), rack
and cable them, then join them with
the [add-a-node tutorial](../tutorials/add-a-node.md). At 7 nodes the
vote count is odd, so the cluster needs no QDevice.
</div>

<div class="step" markdown>
### Phase 3 - Worker VMs and full Longhorn <span class="pill plan">Planned</span> { data-toc-label="Phase 3 - Worker VMs and full Longhorn" }
Install the Longhorn SSDs first. Join four worker VMs, taint the control
plane, and spread Longhorn across all seven SSDs.
</div>

<div class="step" markdown>
### Phase 4 - Backups to the NAS <span class="pill plan">Planned</span> { data-toc-label="Phase 4 - Backups to the NAS" }
Run Garage or SeaweedFS on the NAS and point Longhorn's backup target at
it.
</div>

<div class="step" markdown>
### Phase 5 - Production cutover <span class="pill plan">Planned</span> { data-toc-label="Phase 5 - Production cutover" }
Bootstrap ArgoCD on the production cluster with `root-app-prod.yaml`,
move Applications into `argocd/prod/` or `argocd/shared/`, and migrate
app data.
</div>

<div class="step wip" markdown>
### External access <span class="pill wip">In progress</span> { data-toc-label="External access" }
Done 2026-12-05: Jellyfin at `nikflix.ca`, and `auth`, `help`, `request`,
`rewind`, `books`, `dash`, `news`, `notify` and `inotify.nikflix.ca`,
through Nginx Proxy Manager in the DMZ, and the status page on a VPS.
Next: move
the reverse proxy to three planned Raspberry Pi edge proxies in Rack 1
(see [Inbound from the internet](../reference/networking.md#inbound-from-the-internet)),
and bring back external-dns scoped to the public apps only.
</div>

</div>

See [Questions](../faq.md#open-design-decisions) for the decisions that
must be made before some of these steps.
