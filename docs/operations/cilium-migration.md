# Cilium migration

<p class="lead">Replace Flannel and kube-proxy with Cilium on the dev
cluster. One planned outage of about 15 minutes.</p>

!!! success "Done on 2026-12-04"
    This migration is finished. The cluster runs Cilium 1.20 with no
    kube-proxy. Keep this page to roll back, or to do the same change on
    the production cluster.

!!! warning "Plan an outage window"
    Flannel and Cilium both use VXLAN on UDP 8472, so they cannot run side
    by side. From step 3 until all nodes are rebooted (step 5), pod-to-pod
    traffic between nodes is broken. Media, authentik, and every app behind
    Traefik are down for that time.

## What changes

| Part | Before | After | Where |
|---|---|---|---|
| CNI | Flannel (Talos default) | Cilium 1.20, VXLAN tunnel | `argocd/dev/apps/cilium.yaml` |
| Services | kube-proxy (iptables) | Cilium kube-proxy replacement (eBPF) | `argocd/dev/values/cilium-values.yaml` |
| Talos config | `cni: flannel`, kube-proxy on | `cni: none`, `proxy.disabled: true` | `development/talos/patches/cilium.yaml` |
| NetworkPolicy | Stored, not enforced | Enforced | `argocd/dev/manifests/network-policies/` |
| LoadBalancer IPs | MetalLB | MetalLB (unchanged) | Cilium LB-IPAM is off |

Cilium reaches the API server through KubePrism (`localhost:7445`), not
the `192.168.10.160` VIP.

## Before you start

```sh
cd development/talos
export TALOSCONFIG=$PWD/talosconfig KUBECONFIG=$PWD/kubeconfig
helm repo add cilium https://helm.cilium.io/ && helm repo update cilium

kubectl get nodes                       # all six Ready
talosctl -n 192.168.10.160 get kubeprismstatuses   # KubePrism healthy
kubectl -n argocd get app cilium network-policies
```

1. Merge the migration branch to `main` first. ArgoCD needs the new
   values in git for step 6.
2. Write down the node IPs. The commands below use `$CP_IPS` and
   `$WORKER_IPS`. Check them with `talosctl get members`. They do not
   match the `.121`-`.126` range in `terraform output`.

```sh
CP_IPS="192.168.10.160 192.168.10.12 192.168.10.41"        # helium neon argon
WORKER_IPS="192.168.10.65 192.168.10.236 192.168.10.207"   # argon helium neon
```

## Procedure

### 1. Stage the Talos patch on every node

Use `talosctl patch` with only `patches/cilium.yaml`, in `staged` mode.

- `patch` changes only the `cni` and `proxy` fields. A full
  `apply-config` from the base files also reverts any drift in the live
  config (for example, OIDC issuers added by hand).
- `--mode=staged` holds the change until the reboot in step 5. A CNI
  change in `auto` mode reboots the node at once.

Do a dry run first. The diff must show only `cni: none` and
`proxy.disabled: true`.

```sh
talosctl -n 192.168.10.65 -e 192.168.10.65 patch machineconfig \
  --patch @patches/cilium.yaml --mode=staged --dry-run

for ip in $WORKER_IPS $CP_IPS; do
  talosctl -n "$ip" -e "$ip" patch machineconfig \
    --patch @patches/cilium.yaml --mode=staged
done
```

This step does not interrupt traffic. Flannel and kube-proxy keep running
until step 3.

!!! note "Why the order matters"
    On boot, Talos creates any missing bootstrap manifests. If a node
    reboots before the staged config is in place, Talos puts the Flannel
    and kube-proxy DaemonSets back.

### 2. Stop ArgoCD from enforcing policies early

The NetworkPolicies take effect the moment Cilium starts. Turn off
auto-sync on `network-policies` so you can remove them fast if an app
breaks. `root-dev` has `selfHeal`, so pause it first or it reverts the
change at once:

```sh
for app in root-dev network-policies; do
  kubectl -n argocd patch app "$app" --type merge \
    -p '{"spec":{"syncPolicy":{"automated":null}}}'
done
```

Do this right before step 3. Step 6 turns auto-sync back on.

### 3. Remove Flannel and kube-proxy, install Cilium

**The outage starts here.**

```sh
kubectl -n kube-system delete daemonset kube-flannel kube-proxy
kubectl -n kube-system delete configmap kube-flannel-cfg kube-proxy --ignore-not-found

helm install cilium cilium/cilium --version 1.20.5 -n kube-system \
  -f ../../argocd/dev/values/cilium-values.yaml

cilium status --wait
```

Install with `helm`, not ArgoCD. ArgoCD's own pods lose their network in
this step.

### 4. Check the Cilium agents

```sh
kubectl -n kube-system get pods -l k8s-app=cilium -o wide   # one per node, Running
cilium status                                               # KubeProxyReplacement: True
```

### 5. Reboot every node

A reboot removes the old `flannel.1` interface, the Flannel CNI config,
and the kube-proxy iptables rules. All pods restart on the Cilium network.
Reboot workers first, then control plane nodes, one at a time:

```sh
for ip in $WORKER_IPS $CP_IPS; do
  talosctl -n "$ip" -e "$ip" reboot --wait
  kubectl wait --for=condition=Ready node --all --timeout=10m
done
```

**The outage ends when the last node is Ready** and pods are Running:

```sh
kubectl get pods -A | grep -vE 'Running|Completed'
```

### 6. Hand Cilium to ArgoCD

```sh
argocd app diff cilium      # expect no real changes
argocd app sync cilium
```

When all apps work (see [Verify](#verify)), turn auto-sync back on for
`root-dev`. It restores the `network-policies` sync policy from git:

```sh
kubectl -n argocd patch app root-dev --type merge \
  -p '{"spec":{"syncPolicy":{"automated":{"prune":true,"selfHeal":true}}}}'
```

The Helm release secret (`sh.helm.release.v1.cilium.v1`) stays in
`kube-system`. It does no harm. Remove it with
`kubectl -n kube-system delete secret -l owner=helm,name=cilium` if you
want ArgoCD to be the only owner.

## Verify

```sh
cilium connectivity test       # takes about 10 minutes
kubectl -n argocd get applications | grep -v 'Synced.*Healthy'
kubectl get svc -A | grep LoadBalancer   # MetalLB IPs unchanged
```

Then check by hand:

- [ ] `https://argocd.lab.pcenicni.dev` loads, and login through authentik works
- [ ] Jellyfin plays a file from the NAS (NFS mounts work)
- [ ] WireGuard connects from a phone on mobile data and reaches the LAN
- [ ] cert-manager renews: `kubectl get certificates -A` all `True`
- [ ] Prometheus targets are up: Grafana dashboards show data

`cilium connectivity test` creates a `cilium-test-*` namespace with images
from `quay.io`. Delete it after the test.

## If an app breaks after the cutover

Most likely cause: a NetworkPolicy that was never tested. Find the drop:

```sh
kubectl -n kube-system exec ds/cilium -- cilium-dbg monitor --type drop
```

Fix the policy in git. To unblock the app at once, delete that
namespace's policies. ArgoCD puts them back when auto-sync is on again.

## What happened on 2026-12-04

The dev cluster migration used this runbook. Two problems came up:

- **NetworkPolicies broke the cluster.** They had never been enforced.
  In `argocd`, `default-deny-all` blocked the controller from reaching
  repo-server and redis. The API server could not reach webhook pods on
  port 9443, so Ballast's `Fail` webhook blocked pod creation for every
  enrolled app. The 74 policies from `network-policies` were deleted and
  the Application set to manual sync. The same day they were fixed
  (webhook ingress by port, egress to Traefik for OIDC callers, API
  server egress for Ballast and authentik, Homepage ingress), tested one
  namespace at a time, and enforced again.
- **DiskPressure on two workers.** After the reboots, every node pulled
  images again onto a 17.8 GiB disk. Kubelet evicted pods for a few
  minutes, until image garbage collection freed space.

## Roll back to Flannel

1. On every node, stage the reverse patch
   (`cluster: {network: {cni: {name: flannel}}, proxy: {disabled: false}}`)
   with `talosctl patch machineconfig --mode=staged`.
2. `helm uninstall cilium -n kube-system` (and delete the `cilium`
   Application, or ArgoCD reinstalls it).
3. Run `talosctl upgrade-k8s --to <current Kubernetes version>`. This
   puts the Flannel and kube-proxy manifests back.
4. Reboot every node, as in step 5.

## After the migration

- Change the `cilium` row in `scripts/gen_stack.py`, and the "Staged"
  labels in `docs/current/` and `docs/future/`, to show Cilium is live.
- Remove the "`cilium` stays `OutOfSync`" note from the
  [quick health check](index.md#quick-health-check).
- Consider turning on automated sync for `cilium`, and Hubble for flow
  visibility.
