# Maintenance

<p class="lead">Routine work that keeps the lab patched and recoverable.</p>

## Schedule

| Task | How often | How |
|---|---|---|
| Proxmox security updates | Automatic, daily | `unattended-upgrades` (installed by Ansible) |
| Proxmox full upgrade | Monthly | [Patch Proxmox](#patch-proxmox) |
| Charts, images, Terraform providers, Actions | As PRs arrive | Renovate opens a PR. The auto-merge workflow merges it after its checks pass |
| Talos and Kubernetes | Each Talos minor release | [Upgrade Talos](../tutorials/upgrade-talos.md) |
| Check ArgoCD and certificates | Weekly | [Quick health check](index.md#quick-health-check) |
| App data backup to the NAS | Weekly | Each app's own backup/export |
| Recovery drill | Twice a year | [Drill checklist](disaster-recovery.md#recovery-drill-checklist) |

## Patch Proxmox

```sh
cd ansible
ansible-playbook playbooks/update.yml                         # reports if a reboot is needed
ansible-playbook playbooks/update.yml -e reboot_if_required=true
```

The playbook runs one node at a time. Before a reboot, check
`pvecm status` is quorate. The Talos VMs on the node restart with it, so
the cluster runs on the other two nodes for a short time.

## Renovate and auto-merge

- Renovate opens a PR for each update (`renovate.json`).
- `.github/workflows/auto-merge.yml` waits until every other check on
  the PR's last commit is complete, then squash-merges that commit. If a
  check fails, the PR stays open. Drafts and PRs from forks are not
  merged.
- ArgoCD then syncs the change.

The checks are the TruffleHog and Trivy scans (on every PR) and the docs
build (only when docs-site paths change). They do not test the cluster:
a bad chart bump can still pass them. If an app breaks after a Renovate
merge, revert the commit on `main`. ArgoCD rolls back on its own.

!!! note "A check failed"
    Push a fix to the PR branch: the auto-merge job starts again. Or
    re-run the failed check, then re-run the **Auto-merge** workflow on
    the PR.

### Branch rules

The ruleset **Protect main** applies to `main`:

| Rule | Effect |
|---|---|
| Pull request required | No direct pushes. Every change goes through a PR. No approval needed |
| Required checks | `TruffleHog secrets scan` and `Trivy manifest misconfiguration scan` must pass. Keep this list and `REQUIRED` in `auto-merge.yml` the same |
| Squash only, linear history | One commit on `main` per PR |
| No force push, no deletion | `main` history cannot be rewritten |
| Bypass | Repository admins, through a PR only (merge with failing checks in an emergency). Not for direct pushes |

The repository also allows only squash merges and deletes the PR branch
after the merge. Change the ruleset in **Settings > Rules > Rulesets**.

!!! note "Docs deploys after auto-merge"
    Merges done by the workflow's `GITHUB_TOKEN` do not trigger other
    workflows. So `auto-merge.yml` runs `gh workflow run pages.yml` itself
    when the PR changed a docs-site path. If the site does not update,
    run that command by hand.

## Re-run Ansible after a config change

| You changed | Run |
|---|---|
| Hardening variables | `ansible-playbook playbooks/harden.yml` |
| Corosync or storage IPs | `ansible-playbook playbooks/bootstrap.yml --tags network` |
| Proxmox notifications (Gotify token) | `GOTIFY_PROXMOX_TOKEN=<token> ansible-playbook playbooks/notifications.yml` |
| The status page (`vps/status/`) | `ansible-playbook playbooks/status_vps.yml` (see [Status page](../services/status.md#change-the-checks)) |
| Packages or repos | `ansible-playbook playbooks/update.yml` |
