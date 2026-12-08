---
name: security-audit
description: Audit the whole Nikflix lab for security issues - the repository (plaintext secrets, SOPS, git history leaks, IaC misconfigurations, GitHub Actions), the running dev cluster (privileged pods, RBAC, network policies, Kyverno, certificates, ArgoCD), authentik (admins without MFA, open enrollment), internet exposure (public hosts without SSO, TLS, open WAN ports and LAN-only hosts reachable from outside, tested from the VPS) and the hosts (Proxmox nodes, status VPS, Talos) - then triage the findings and publish a private report page. Use when the user asks for a security audit, security review of the lab or stack, "is anything exposed", "check our security posture", or wants the security report refreshed. Read-only - it never changes anything.
---

# Security audit

Audits the repository **and** the deployed stack, then publishes a private
report page. Everything is read-only: no apply, patch, restart, delete or
config change. Fixing findings is a separate task that the user must ask for.

## Ground rules

- **Never print, store or publish a secret value.** Findings name the file,
  line, key or variable only. Do not `cat` a decrypted SopsSecret, do not run
  `talosctl get machineconfig` (it holds the cluster CA keys), do not read
  `/etc/pve/priv/`.
- **Output stays out of the repository.** The repository is public. Write
  to the session scratchpad; the script refuses an `--out` inside the repo.
  Never commit a report, `findings.json` or the state folder.
- The report page is a **private** artifact. It is a map of the lab's weak
  points: tell the user not to share it publicly. Do not put the WAN address
  in it.
- The only network probing allowed is what the script does: HTTP(S) GETs to
  the lab's own ingress hosts, and the TCP connect check of the lab's own
  WAN address from the lab's own VPS. Do not scan other addresses.

## 1. Prepare

From the repository root on the admin Mac:

```bash
export KUBECONFIG=~/nikflix/development/talos/kubeconfig
export TALOSCONFIG=~/nikflix/development/talos/talosconfig
OUT="$SCRATCH/security-audit-$(date +%F)"   # the session scratchpad
```

Check the scanners: `command -v trivy gitleaks trufflehog zizmor`. If any are
missing, ask the user once whether to `brew install trivy gitleaks trufflehog
zizmor`. Without them the audit still runs, but history secret scanning,
IaC misconfiguration scanning and the deep Actions audit are recorded as
"not run" in the report.

## 2. Collect

```bash
python3 -I .claude/skills/security-audit/audit.py all --outside --out "$OUT"
```

About 3-5 minutes (the outside view is ~2 minutes; gitleaks and trufflehog
on the full history add a few more). Add `--images` to trivy-scan every
running image for fixable CRITICAL/HIGH CVEs - 10-30 minutes, so offer it,
or run it when the user asks for a full or deep audit (`run_in_background`).

Phases, each into `$OUT/raw/<phase>.json` (run one alone with
`audit.py <phase> --out "$OUT"`, then `merge` again):

| Phase | Checks |
|---|---|
| `repo` | Tracked credential files, paths that must be git-ignored, age/private keys, files under a `.sops.yaml` rule without SOPS metadata, plain `Secret`s and unencrypted `SopsSecret` values, plaintext credential-like keys, `latest` image tags, TLS-skip flags, Terraform `insecure`, Actions pins / permissions / `pull_request_target` / script injection |
| `scanners` | gitleaks (history, redacted), trufflehog (`--only-verified`: live credentials), `trivy config` on argocd/development/terraform/ansible/vps grouped by rule, zizmor |
| `cluster` | Privileged / host namespaces / hostPath / added capabilities / UID 0, hardening gaps grouped, literal credential env vars, namespaces without NetworkPolicy, Pod Security (the default level the API server enforces, probed with a server-side dry run, and namespace labels), cluster-admin bindings, wildcard / escalate / secrets / exec RBAC, LAN LoadBalancer and NodePort services, Kyverno audit-only policies and failing PolicyReports (ignoring namespaces a policy now excludes), cert-manager, ArgoCD anonymous / local admin / exec / default role / drift |
| `identity` | authentik superusers without an MFA device, enrollment flows without an invitation stage, superuser count (a read-only `ak shell` query) |
| `exposure` | Every Ingress/IngressRoute host: public DNS (1.1.1.1), forward-auth middleware, unauthenticated response, TLS validity and expiry, HSTS, version headers, `/.git/HEAD` `/.env` `/metrics` `/server-status` on public hosts. `--outside`: from the VPS, TCP connect to 41 common ports on the WAN address and every LAN-only host name sent with its Host header, compared with an unknown-host baseline |
| `hosts` | Proxmox nodes and the status VPS over SSH keys (`BatchMode`): sshd settings, pending (security) updates, reboot needed, extra UID 0, unattended-upgrades, firewall, listening ports, docker ports; Talos version |

Not covered by the script - do these only if the user agrees, and say in the
report which ones were skipped:

- **Legacy hosts** `192.168.50.140` and `192.168.50.150`: password-only SSH.
  Ask for the password (never store it), open one ControlMaster connection
  as in the access memories, and pipe the `HOST_SCRIPT` from `audit.py`
  through `sudo -S bash -s`. Add what you find to `$OUT/raw/legacy.json` in
  the same shape as the other phases (`phase`, `ran`, `notes`, `findings`),
  then run `merge` again.
- **Gateway, Pi-hole, Nginx Proxy Manager, Jellyfin on the Mac mini, NAS**:
  no access from here. Compare the port-forward table in
  `docs/reference/networking.md` ("Inbound from the internet") with the
  outside-view result and say whether they agree.

## 3. Triage

Raw output is a lead list, not a verdict. Read `$OUT/report/findings.json`
and judge each critical, high and medium finding against the repo and the
docs before it reaches the report.

Severity rubric:

- **critical**: exploitable now from the internet or by any user, or a live
  credential exposed (verified trufflehog hit, age key in git, anonymous
  ArgoCD, LAN-only admin app reachable from the WAN).
- **high**: one step from compromise - password SSH on an internet host,
  SSO admin without MFA, plaintext secret in the public repo (even if
  rotated since: say so), unpinned third-party action on `master`.
- **medium**: weakens a layer of defence - no NetworkPolicy, public app
  that relies only on its own login, pending security updates, secrets
  readable by a non-platform service account.
- **low / info**: hardening and hygiene.

Known, expected exceptions - downgrade to low/info with a note, or suggest
accepting them, rather than reporting them as problems:

- Cilium, cilium-envoy, node-exporter, Alloy, MetalLB speaker, local-path:
  hostNetwork / hostPath / privileged is how they work.
- WireGuard (wg-easy) and qBittorrent's gluetun: `NET_ADMIN` is required
  for a VPN; wg-easy uses hostNetwork.
- `Kubernetes Admins` / `Headlamp Admins` bound to cluster-admin: intended
  human admin access through authentik groups - the real check is who is in
  those groups and whether they have MFA.
- `default-source-enrollment`: enrollment for social-login sources; only a
  problem if a source with open sign-up uses it.
- Public `nikflix.ca` apps without forward-auth (Help Desk, Mealie, Books,
  listmonk, Gotify, Open WebUI, Actual, Rewind, AdventureLog): many use
  their own OIDC login with authentik. Check each app's values for OIDC and
  for open self-registration; a public app with local sign-up open is high.
- ArgoCD `server.insecure` behind Traefik is normal (TLS ends at Traefik).

Record the triage in `$OUT/report/findings.json` with a small script (not
by hand-editing the JSON):

- change `severity` where the rubric says so, add a one-line `note` with the
  reason, and set `"triaged": true` - the next run keeps that triage;
- recompute `counts` in `summary.json` after any severity change;
- set `summary.json` `headline` to one or two plain sentences: the state of
  the lab and the most important thing to do;
- set `summary.json` `top` to the ids of the 3-8 findings to fix first,
  most urgent first.

## 4. Publish the report

1. Copy `page.html` from this skill's folder to `$OUT/report/page.html`.
2. If `~/.local/share/nikflix-security-audit/artifact_url.txt` exists, the
   report has been published before: `read` that URL with the Artifact tool,
   then publish to it (`url`) so the link stays the same. Otherwise publish a
   new artifact (icon `shield`) and write its URL to that file.
3. Publish `$OUT/report/page.html` with `files` mapping `findings.json` and
   `summary.json` from `$OUT/report/`. The page renders everything from those
   two files and needs no edits. Description: one sentence with the date
   and the counts.
4. Save the triaged report as the baseline for the next run (new / fixed
   tracking):

   ```bash
   python3 -I .claude/skills/security-audit/audit.py save --out "$OUT"
   ```

## 5. Answer in the chat

Lead with the verdict and the counts, then the "fix first" list (one line
each: what, where, why it matters), then a single line on what was not
checked. Give the report link. Do not paste the whole finding list.

Offer next steps, without doing them unasked: fixing findings (the
argocd-engineer and terraform-engineer agents for repo changes; host changes
go through the Ansible playbooks in the maintenance window), or accepting a
risk.

## Accepted risks

When the user accepts a finding, record it outside the repository:

```bash
python3 -I .claude/skills/security-audit/audit.py accept <id> [<id> ...] --reason "why"
```

It goes to `~/.local/share/nikflix-security-audit/accepted.json`. Accepted
findings stay in the report under the "Accepted" filter but leave the counts.
Ids are stable (a hash of the check and the resource), so the acceptance
holds across runs.

Related: `.github/workflows/security-scan.yml` (CI scans on each push),
`argocd/dev/manifests/kyverno-policies/`, `argocd/dev/manifests/network-policies/`,
`docs/reference/networking.md`.
