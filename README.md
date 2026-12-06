# Nikflix

[![Docs site](https://github.com/nikpcenicni/Nikflix/actions/workflows/pages.yml/badge.svg)](https://pcenicni.dev/Nikflix/)
[![Security Scan](https://github.com/nikpcenicni/Nikflix/actions/workflows/security-scan.yml/badge.svg)](https://github.com/nikpcenicni/Nikflix/actions/workflows/security-scan.yml)

Nikflix is a home lab defined as code. A three-node Proxmox cluster hosts
Talos Linux VMs that run Kubernetes. ArgoCD deploys every workload from
this repository: the platform (ingress, TLS, SSO, secrets, monitoring),
a self-hosted media stack, and a few household apps.

**Documentation site: <https://pcenicni.dev/Nikflix/>**

The site is the place to start if you want to:

- [explore the stack](https://pcenicni.dev/Nikflix/explore/) on an interactive map generated from this repo,
- [build your own copy of the lab](https://pcenicni.dev/Nikflix/tutorials/build/), step by step, or
- [recover the lab after a failure](https://pcenicni.dev/Nikflix/operations/disaster-recovery/).

The site source is in [`docs/`](docs). It publishes from `main` through
[`.github/workflows/pages.yml`](.github/workflows/pages.yml).

## Clusters

| Cluster | State | Runs on |
|---|---|---|
| Development (`dev-noble`) | **Running.** Every procedure in the docs uses it | Six Talos VMs, two on each of `helium`, `neon`, `argon` |
| Production | Design only | Needs four more Proxmox nodes (`krypton`, `xenon`, `radon`, `oganesson`), already racked in Rack 1 U12–U15 |

## Repository layout

| Path | Content |
|---|---|
| [`ansible/`](ansible) | Playbooks that patch, harden, network, and cluster the Proxmox nodes |
| [`development/terraform/`](development/terraform) | Creates the dev cluster's Talos VMs on Proxmox |
| [`development/talos/`](development/talos) | Per-node Talos patches (base configs and secrets are git-ignored) |
| [`terraform/`](terraform) | Production VM definitions (scaffold, not applied) |
| [`argocd/`](argocd) | App-of-apps tree: `bootstrap/`, `shared/`, `dev/`, `prod/` |
| [`docs/`](docs) | Documentation site: build guide, disaster recovery, networking, architecture |
| [`scripts/`](scripts) | Helper scripts: docs stack map, n8n workflows, authentik and Help Desk setup, media cleanup analysis |
| [`vps/status/`](vps/status) | The status page (Gatus + Caddy) on the VPS, deployed with Ansible |

## Build order

1. **Network** - VLANs 10, 100, and 110, set as native VLANs on node ports.
2. **Proxmox** - `ansible-playbook playbooks/bootstrap.yml` forms the `noble` cluster.
3. **VMs** - `terraform apply` in `development/terraform/`.
4. **Kubernetes** - `talosctl apply-config` with the per-node patches, then bootstrap once.
5. **GitOps** - install the SOPS age key and Cloudflare token, install
   ArgoCD, apply `argocd/bootstrap/root-app-{shared,dev}.yaml`.
6. **Apps** - set up authentik and each app's own settings.

The [build guide](https://pcenicni.dev/Nikflix/tutorials/build/) gives
the full commands and checks for each step.

## What is running

- **Platform:** ArgoCD, Traefik, MetalLB, cert-manager (Let's Encrypt via
  Cloudflare DNS-01), authentik SSO, sops-secrets-operator, Kyverno,
  Harbor, Headlamp, Ballast, WireGuard.
- **Monitoring:** kube-prometheus-stack (Prometheus and Grafana), Loki,
  Alloy, Proxmox exporter, uptime and SLA probes.
- **Media:** Seerr, Sonarr, Radarr and Bazarr (each with an anime
  instance), Prowlarr, qBittorrent (through a VPN), SABnzbd, Profilarr,
  Maintainerr, Tracearr, Rewindarr. Jellyfin runs on a Mac Mini outside
  the cluster.
- **User services:** Help Desk (Frappe Helpdesk), Gotify notifications,
  Books (BookOrbit), email announcements (listmonk), and a users'
  dashboard. Users reach them on `nikflix.ca`. n8n carries out Help Desk
  requests and routes Seerr requests. A status page (Gatus) runs on a VPS
  outside the home network.
- **Other:** Homepage, Vikunja, OpenGym.

The [applications reference](https://pcenicni.dev/Nikflix/current/apps/)
lists every Application with its namespace, URL, and login method.

## Networking

Each Proxmox node has three NICs, each with one native (untagged) VLAN:
corosync on VLAN 100, management and the Talos VMs on VLAN 10, storage on
VLAN 110. The [networking reference](https://pcenicni.dev/Nikflix/reference/networking/)
has the VLAN layout, the IP plan, DNS, and inbound access. Rack layouts
and switch ports are in [`docs/hardware/`](docs/hardware/README.md) and
[`docs/reference/port-map.md`](docs/reference/port-map.md).

## Secrets

Secrets in git are SOPS-encrypted with age (see [`.sops.yaml`](.sops.yaml)).
The age private key, the Talos base configs, `talosconfig`, and Terraform
state are **never** in git. Keep them outside the lab, as listed in
[disaster recovery](https://pcenicni.dev/Nikflix/operations/disaster-recovery/#what-you-must-have-before-a-disaster).

## Local docs preview

```sh
pip install -r docs/requirements.txt
python scripts/gen_stack.py   # builds docs/explore/stack.json for the stack map
mkdocs serve
```
