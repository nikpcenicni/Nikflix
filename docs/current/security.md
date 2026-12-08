# Security

<p class="lead">The controls at each layer, from host hardening to cluster
policy.</p>

<div class="grid cards" markdown>

-   :material-server-security:{ .lg .middle } **Hosts**

    ---

    Ansible `harden.yml`: SSH key-only login, `fail2ban`, `auditd`, sysctl
    hardening, and unattended security upgrades on every Proxmox node.

-   :material-key-chain:{ .lg .middle } **Secrets**

    ---

    SOPS + age. Only the `data`/`stringData` fields are encrypted, so
    diffs stay readable. The age key is never in git.

-   :material-account-lock:{ .lg .middle } **Identity**

    ---

    authentik SSO for every UI. Group-based roles for ArgoCD, Grafana,
    and Kubernetes RBAC through OIDC.

-   :material-police-badge-outline:{ .lg .middle } **Policy**

    ---

    Kyverno admission policies and default-deny NetworkPolicies per
    namespace.

</div>

## Kyverno policies

| Policy | Mode | Effect |
|---|---|---|
| `disallow-privileged` | <span class="pill ok">Enforce</span> | Blocks privileged containers |
| `require-approved-registries` | <span class="pill wip">Audit</span> | Reports images from registries not on the allow list |
| `require-resource-limits` | <span class="pill wip">Audit</span> | Reports containers without a memory limit |

Policies are in `argocd/dev/manifests/kyverno-policies/`.

## Network policies

Each app namespace starts with `default-deny-all`. It then allows only:

- DNS to `kube-system`,
- ingress from Traefik (and from Prometheus, where the app has metrics),
- the egress the app actually needs (for example, the media namespace
  may reach the internet and the NAS for NFS).

Policies are in `argocd/dev/manifests/network-policies/`.

Cilium enforces them. To find what a policy blocks, run
`kubectl -n kube-system exec ds/cilium -- cilium-dbg monitor --type drop`
on the node that runs the pod.

!!! note "Two Cilium rules to remember"
    - Admission webhooks are called by kube-apiserver from the host
      network, so allow webhook ingress by port, not by namespace.
    - Pods that call `*.lab.pcenicni.dev` (OIDC) reach the Traefik pod
      on port 8443, so they need egress to the `traefik` namespace.

## Who can log in where

| Surface | How |
|---|---|
| Proxmox SSH | Key only (`~/.ssh/id_ed25519_proxmox`), fail2ban |
| Proxmox GUI/API | Proxmox users; Terraform and the exporter use scoped tokens |
| Talos API | mTLS with `talosconfig` |
| Kubernetes API | Admin `kubeconfig`, or authentik OIDC |
| Lab web apps (`*.lab.pcenicni.dev`) | authentik (OIDC or forward-auth), most limited to **Lab Admins** |
| Public services (`*.nikflix.ca`) | authentik: OIDC for Help Desk, Gotify, Books (BookOrbit), AdventureLog, Mealie, Actual, Open WebUI, the Switch shop (Aerofoil; app passwords for Tinfoil and CyberFoil), Gym (OpenGym, OIDC only) and the listmonk admin UI. Forward-auth (Nikflix outpost) for the Dashboard. Jellyfin through the LDAP outpost (group **Jellyfin Users**). Seerr and Rewindarr through Jellyfin. The status page is public and read-only |

## CI checks on every PR

| Check | Tool |
|---|---|
| Verified secrets in git history | TruffleHog |
| Kubernetes misconfiguration | Trivy (report only) |
| Docs site builds with no broken links | MkDocs `--strict` |
