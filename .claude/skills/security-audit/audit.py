#!/usr/bin/env python3
"""Read-only security audit collector for the Nikflix repo and the running lab.

Run from the repository root with `python3 -I`. Every phase only reads: it
never applies, patches, deletes or restarts anything. Findings never carry a
secret value, only the name of the key, file, or variable where it sits.

Phases (each writes <out>/raw/<phase>.json):
  repo       custom checks on tracked files (plaintext secrets, SOPS, pins, CI)
  scanners   gitleaks, trufflehog, trivy config, zizmor (whichever are installed)
  cluster    live Kubernetes checks via kubectl (pods, RBAC, policies, certs, ArgoCD)
  exposure   ingress inventory, public DNS, HTTP/TLS probes, optional outside view
  identity   authentik superusers without MFA, open enrollment flows (read-only ak shell query)
  hosts      Proxmox nodes, the VPS and Talos versions over SSH / talosctl
Then:
  merge      combine raw phases into <out>/report/{findings,summary}.json
  save       keep the triaged report as the baseline for the next run
  accept     record an accepted risk (by finding id) outside the repository
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import socket
import ssl
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

try:
    import yaml  # PyYAML; optional
except Exception:  # pragma: no cover
    yaml = None

STATE_DIR = Path(os.environ.get("NIKFLIX_AUDIT_STATE", "~/.local/share/nikflix-security-audit")).expanduser()
DEFAULT_KUBECONFIG = Path("~/nikflix/development/talos/kubeconfig").expanduser()
DEFAULT_TALOSCONFIG = Path("~/nikflix/development/talos/talosconfig").expanduser()
SEVERITIES = ["critical", "high", "medium", "low", "info"]
PLATFORM_NS = {"kube-system", "argocd", "kyverno", "cert-manager", "sops", "traefik", "monitoring",
               "metallb-system", "local-path-storage", "cilium-secrets", "harbor", "headlamp"}
SECRETISH = re.compile(r"(pass(word|wd)?|secret|token|api[_-]?key|private[_-]?key|client[_-]?secret|credential)", re.I)


# ---------------------------------------------------------------- helpers
def now():
    return dt.datetime.now(dt.timezone.utc)


def finding(check, severity, area, resource, title, detail="", fix="", source="audit.py", refs=None):
    fid = hashlib.sha1(f"{check}|{resource}".encode()).hexdigest()[:10]
    return {"id": fid, "check": check, "severity": severity, "area": area, "resource": resource,
            "title": title, "detail": detail, "fix": fix, "source": source, "refs": refs or []}


def run(cmd, timeout=300, input=None, env=None):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, input=input, env=env)
        return p.returncode, p.stdout, p.stderr
    except FileNotFoundError:
        return 127, "", f"{cmd[0]}: not installed"
    except subprocess.TimeoutExpired:
        return 124, "", f"{' '.join(cmd[:3])}: timed out after {timeout}s"


def write_phase(out, phase, findings, notes, ran=True, inventory=None):
    d = Path(out) / "raw"
    d.mkdir(parents=True, exist_ok=True)
    data = {"phase": phase, "ran": ran, "at": now().isoformat(timespec="seconds"),
            "notes": notes, "findings": findings, "inventory": inventory or {}}
    (d / f"{phase}.json").write_text(json.dumps(data, indent=1))
    counts = {s: sum(1 for f in findings if f["severity"] == s) for s in SEVERITIES}
    print(f"[{phase}] {len(findings)} findings {counts}" + ("" if ran else " (did not run)"))
    for n in notes:
        print(f"  note: {n}")


def kubectl_json(args, kubeconfig):
    rc, out, err = run(["kubectl", "--kubeconfig", str(kubeconfig), "--request-timeout=30s", *args, "-o", "json"], timeout=90)
    if rc != 0:
        return None, err.strip()[:300]
    return json.loads(out), None


def tracked_files():
    rc, out, _ = run(["git", "ls-files", "-z"])
    return [f for f in out.split("\0") if f]


def read_text(path, limit=2_000_000):
    try:
        p = Path(path)
        if p.stat().st_size > limit:
            return None
        data = p.read_bytes()
        if b"\0" in data[:4096]:
            return None
        return data.decode("utf-8", errors="replace")
    except OSError:
        return None


# ---------------------------------------------------------------- repo
SENSITIVE_NAME = re.compile(
    r"(^|/)(kubeconfig|talosconfig|controlplane\.yaml|worker\.yaml|talos/secrets\.yaml|age-key\.txt|keys\.txt|"
    r"[^/]*\.tfstate(\.backup)?|[^/]*\.tfvars|id_(rsa|ed25519|ecdsa)|[^/]*\.(pem|key|p12|pfx|kdbx|jks)|\.env)$")
MUST_IGNORE = ["development/talos/kubeconfig", "development/talos/talosconfig", "development/talos/controlplane.yaml",
               "development/talos/worker.yaml", "development/terraform/terraform.tfstate",
               "development/terraform/terraform.tfvars", "terraform/terraform.tfstate", "terraform/terraform.tfvars",
               "age-key.txt", ".env"]
# Built from parts so this file does not match its own check.
AGE_KEY_MARKER = "AGE-SECRET-" + "KEY-1"
PRIVATE_KEY = re.compile(r"-----BEGIN (RSA |EC |OPENSSH |DSA |ENCRYPTED |)PRIVATE KEY-----")
PLAIN_CRED = re.compile(r"^\s*-?\s*[\"']?([A-Za-z0-9_.-]*(?:password|passwd|secret|token|apikey|api_key|apiKey)[A-Za-z0-9_.-]*)[\"']?\s*[:=]\s*[\"']?([^\s\"'#]{8,})", re.I)
CRED_REF = re.compile(r"(^\$|\$\{|\{\{|secretKeyRef|existingSecret|valueFrom|ENC\[|/|^<|^(var|local|data)\.|^true$|^false$|^null$|^[A-Z_]+$|^minutes=|^\d+$)")
CRED_KEY_SKIP = re.compile(r"(existing|envfrom|expiry|expire|date|change|ref$|file$|path$|name$|ttl$|length$|header$|secretname$|(?<!api)(?<!api_)(?<!secret)(?<!secret_)(?<!private)(?<!private_)key$)", re.I)


def check_repo(out, args):
    fs, notes = [], []
    files = tracked_files()
    if not files:
        write_phase(out, "repo", [], ["git ls-files returned nothing: run from the repository root"], ran=False)
        return

    for f in files:
        if SENSITIVE_NAME.search(f) and not f.endswith(".example"):
            fs.append(finding("repo.sensitive-file", "high", "repo", f, "Credential-type file is tracked in git",
                              "The file name matches a credential or state file that must stay out of the public repository.",
                              "Remove it from git (and from history if it ever held real values), rotate what it held, add it to .gitignore."))

    for f in MUST_IGNORE:
        rc, _, _ = run(["git", "check-ignore", "-q", "--no-index", f])
        if rc != 0:
            fs.append(finding("repo.not-ignored", "medium", "repo", f, "Local credential path is not git-ignored",
                              f"`{f}` is written next to the code during a build but no .gitignore rule matches it, so a `git add -A` would commit it.",
                              "Add an ignore rule for it."))

    sops_regex = []
    sops_cfg = read_text(".sops.yaml") or ""
    for m in re.finditer(r"path_regex:\s*(\S+)", sops_cfg):
        try:
            sops_regex.append(re.compile(m.group(1)))
        except re.error:
            pass

    for f in files:
        if f.startswith(("docs/",)) or f.endswith((".md", ".png", ".jpg", ".svg", ".lock")):
            continue
        text = read_text(f)
        if text is None:
            continue
        sops_file = "sops:" in text and ("ENC[" in text or "mac:" in text) or "sops_version" in text
        if AGE_KEY_MARKER in text:
            fs.append(finding("repo.age-key", "critical", "repo", f, "age private key in a tracked file",
                              "The SOPS age key decrypts every secret in this repository.",
                              "Rotate the age key, re-encrypt all SopsSecrets, purge it from history."))
        if PRIVATE_KEY.search(text) and not sops_file:
            fs.append(finding("repo.private-key", "critical", "repo", f, "Private key in a tracked file",
                              "A PEM/OpenSSH private key block is in plaintext.", "Rotate the key and remove it from history."))
        if any(r.search(f) for r in sops_regex) and not sops_file:
            fs.append(finding("repo.sops-missing", "high", "repo", f, "File under a SOPS rule is not encrypted",
                              "The path matches a creation rule in .sops.yaml but the file has no SOPS metadata.",
                              "Encrypt it with `sops -e -i` before it is pushed; rotate anything that was pushed in plaintext."))

        if f.endswith((".yaml", ".yml")) and yaml is not None and not sops_file:
            try:
                docs = list(yaml.safe_load_all(text))
            except Exception:
                docs = []
            for d in docs:
                if not isinstance(d, dict):
                    continue
                if d.get("kind") == "Secret" and (d.get("data") or d.get("stringData")):
                    keys = sorted({*(d.get("data") or {}), *(d.get("stringData") or {})})
                    name = (d.get("metadata") or {}).get("name", "?")
                    fs.append(finding("repo.plain-secret", "high", "repo", f"{f} ({name})", "Plain Kubernetes Secret with values in git",
                                      f"Keys: {', '.join(keys)[:200]}. The repository is public.",
                                      "Move it to a SopsSecret under argocd/*/manifests/secrets/ and rotate the values."))
                if d.get("kind") == "SopsSecret":
                    for t in (d.get("spec") or {}).get("secretTemplates") or []:
                        for k, v in {**(t.get("data") or {}), **(t.get("stringData") or {})}.items():
                            if isinstance(v, str) and v and not v.startswith("ENC["):
                                fs.append(finding("repo.sopssecret-plain", "high", "repo", f"{f} ({t.get('name')}/{k})",
                                                  "SopsSecret value is not encrypted", "", "Run `sops -e -i` on the file and rotate the value."))

        if not sops_file and f.endswith((".yaml", ".yml", ".tf", ".j2", ".env", ".toml", ".ini", ".json")):
            for i, line in enumerate(text.splitlines(), 1):
                m = PLAIN_CRED.match(line)
                if m and not CRED_REF.search(m.group(2)) and not CRED_KEY_SKIP.search(m.group(1)):
                    fs.append(finding("repo.plain-credential", "medium", "repo", f"{f}:{i}",
                                      f"Possible plaintext credential `{m.group(1)}`",
                                      "A key that looks like a credential has a literal value. The value is not shown here; open the line to judge it.",
                                      "If it is real, move it to a SopsSecret and rotate it. If it is a placeholder, accept the finding."))

        if f.startswith("argocd/") and f.endswith((".yaml", ".yml")):
            for i, line in enumerate(text.splitlines(), 1):
                m = re.match(r"^\s*-?\s*image:\s*[\"']?([^\s\"'{}]+)", line)
                if m:
                    img = m.group(1)
                    last = img.rsplit("/", 1)[-1]
                    if "@sha256:" not in img and (":" not in last or last.endswith(":latest")):
                        fs.append(finding("repo.image-latest", "low", "repo", f"{f}:{i}", "Image without a fixed tag",
                                          f"`{img}` follows `latest`, so a restart can pull new code that nobody reviewed and Renovate cannot track it.",
                                          "Pin a version tag (Renovate then proposes updates)."))
                if re.match(r"^\s*tag:\s*[\"']?latest[\"']?\s*$", line):
                    fs.append(finding("repo.image-latest", "low", "repo", f"{f}:{i}", "Helm image tag set to latest", "", "Pin a version tag."))
                if re.search(r"insecureSkipVerify:\s*true|skip-tls-verify|--insecure-skip-tls-verify|sslmode=disable", line):
                    fs.append(finding("repo.tls-skip", "low", "repo", f"{f}:{i}", "TLS verification turned off",
                                      line.strip()[:160], "Check if the hop is in-cluster only; otherwise trust the CA instead of skipping verification."))

        if f.endswith(".tf") and re.search(r"^\s*insecure\s*=\s*true", text, re.M):
            fs.append(finding("repo.tf-insecure", "low", "repo", f, "Terraform provider skips TLS verification",
                              "The Proxmox API certificate is not checked, so a machine in the middle on VLAN 10 could capture the API token.",
                              "Give Proxmox a trusted certificate or pin its CA, then set insecure = false."))
        if f.startswith("ansible/") and re.search(r"validate_certs:\s*(no|false)|host_key_checking\s*=\s*False|StrictHostKeyChecking=no", text, re.I):
            fs.append(finding("repo.ansible-insecure", "low", "repo", f, "Ansible skips certificate or host key checks", "", "Turn the check back on where possible."))

    # GitHub Actions
    for f in files:
        if not f.startswith(".github/workflows/"):
            continue
        text = read_text(f) or ""
        if not re.search(r"^permissions:", text, re.M):
            fs.append(finding("ci.no-permissions", "medium", "ci", f, "Workflow has no top-level permissions block",
                              "Jobs get the repository default GITHUB_TOKEN scope, which can be write-all.",
                              "Add `permissions: contents: read` at the top and widen per job only where needed."))
        if "pull_request_target" in text:
            fs.append(finding("ci.pr-target", "high", "ci", f, "Workflow runs on pull_request_target",
                              "Code from a fork can run with a write token and secrets.", "Use pull_request, or never check out the PR head in it."))
        for i, line in enumerate(text.splitlines(), 1):
            m = re.match(r"^\s*-?\s*uses:\s*([^@\s]+)@(\S+)", line)
            if m and not m.group(1).startswith("./"):
                action, ref = m.groups()
                if re.fullmatch(r"[0-9a-f]{40}", ref):
                    continue
                first_party = action.split("/")[0] in ("actions", "github")
                sev = "high" if ref in ("master", "main") else ("low" if first_party else "medium")
                fs.append(finding("ci.unpinned-action", sev, "ci", f"{f}:{i}", f"Action `{action}` pinned to a moving ref `{ref}`",
                                  "A tag or branch can be moved to new code by the action's owner (or an attacker who takes it over).",
                                  "Pin to the full commit SHA with the version as a comment; Renovate keeps it updated."))
            if re.search(r"run:.*\$\{\{\s*github\.event\.", line):
                fs.append(finding("ci.script-injection", "medium", "ci", f"{f}:{i}", "Event data expanded inside a run: script",
                                  "Untrusted text (titles, branch names) can inject shell commands.", "Pass it through env: and quote it."))

    write_phase(out, "repo", fs, notes, inventory={"tracked_files": len(files)})


# ---------------------------------------------------------------- scanners
def tool(name):
    return shutil.which(name)


def scan_gitleaks(fs, notes, raw):
    if not tool("gitleaks"):
        notes.append("gitleaks not installed (brew install gitleaks): git history secret scan skipped")
        return
    rep = raw / "gitleaks.json"
    rc, _, err = run(["gitleaks", "git", "--redact", "--no-banner", "--report-format", "json", "--report-path", str(rep), "."], timeout=900)
    if rc not in (0, 1):
        rc, _, err = run(["gitleaks", "detect", "--redact", "--no-banner", "--report-format", "json", "--report-path", str(rep), "--source", "."], timeout=900)
    if rc not in (0, 1) or not rep.exists():
        notes.append(f"gitleaks failed: {err.strip()[:200]}")
        return
    for r in json.loads(rep.read_text() or "[]"):
        f = r.get("File", "?")
        fs.append(finding(f"gitleaks.{r.get('RuleID')}", "high", "repo", f"{f}:{r.get('StartLine')} @{(r.get('Commit') or '')[:8]}",
                          f"gitleaks: {r.get('Description') or r.get('RuleID')}",
                          "Match in git history (value redacted). Still exposed even if the file has since changed, because the repository is public.",
                          "If real: rotate it, then consider purging history. If a false positive (SOPS ciphertext, example), accept it.",
                          source="gitleaks"))


def scan_trufflehog(fs, notes, raw):
    if not tool("trufflehog"):
        notes.append("trufflehog not installed (brew install trufflehog): verified-secret scan skipped")
        return
    rc, out, err = run(["trufflehog", "git", "file://.", "--only-verified", "--json", "--no-update"], timeout=1200)
    if rc not in (0, 183):
        notes.append(f"trufflehog failed: {err.strip()[:200]}")
        return
    for line in out.splitlines():
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        git = ((r.get("SourceMetadata") or {}).get("Data") or {}).get("Git") or {}
        fs.append(finding(f"trufflehog.{r.get('DetectorName')}", "critical", "repo",
                          f"{git.get('file', '?')}:{git.get('line', '?')} @{str(git.get('commit', ''))[:8]}",
                          f"Verified live {r.get('DetectorName')} credential in git history",
                          "trufflehog confirmed with the provider that this credential works right now.",
                          "Revoke and rotate it immediately.", source="trufflehog"))


def scan_trivy(fs, notes, raw):
    if not tool("trivy"):
        notes.append("trivy not installed (brew install trivy): IaC misconfiguration scan skipped")
        return
    grouped = {}
    for target in ("argocd", "development", "terraform", "ansible", "vps"):
        if not Path(target).exists():
            continue
        cmd = ["trivy", "config", "-q", "--format", "json", "--severity", "MEDIUM,HIGH,CRITICAL", target]
        if Path(".trivyignore").exists():
            cmd[2:2] = ["--ignorefile", ".trivyignore"]
        rc, out, err = run(cmd, timeout=900)
        if rc != 0 or not out.strip():
            notes.append(f"trivy config {target} failed: {err.strip()[:200]}")
            continue
        (raw / f"trivy-{target}.json").write_text(out)
        for res in json.loads(out).get("Results") or []:
            for m in res.get("Misconfigurations") or []:
                key = m.get("AVDID") or m.get("ID")
                g = grouped.setdefault(key, {"m": m, "targets": set()})
                g["targets"].add(f"{res.get('Target')}:{(m.get('CauseMetadata') or {}).get('StartLine', '')}")
    for key, g in grouped.items():
        m = g["m"]
        t = sorted(g["targets"])
        fs.append(finding(f"trivy.{key}", m.get("Severity", "MEDIUM").lower(), "repo", f"{key} ({len(t)} places)",
                          f"trivy: {m.get('Title')}",
                          f"{m.get('Description', '')[:300]}\nPlaces: " + ", ".join(t[:12]) + (" ..." if len(t) > 12 else ""),
                          m.get("Resolution", ""), source="trivy", refs=[m.get("PrimaryURL")] if m.get("PrimaryURL") else []))


def scan_zizmor(fs, notes, raw):
    exe = tool("zizmor")
    if not exe:
        notes.append("zizmor not installed (brew install zizmor): deep GitHub Actions audit skipped (basic CI checks still ran)")
        return
    rc, out, err = run([exe, "--format", "json", "--offline", ".github/workflows"], timeout=300)
    if not out.strip().startswith("["):
        notes.append(f"zizmor failed: {err.strip()[:200]}")
        return
    for r in json.loads(out):
        sev = str(((r.get("determinations") or {}).get("severity")) or "medium").lower()
        sev = {"unknown": "low", "informational": "info"}.get(sev, sev)
        loc = ""
        try:
            l0 = r["locations"][0]
            sym = l0.get("symbolic", {})
            path = (sym.get("key") or {}).get("Local", {}).get("given_path") or ""
            line = ((l0.get("concrete") or {}).get("location") or {}).get("start_point", {}).get("row")
            loc = f"{path}:{(line or 0) + 1}"
        except Exception:
            pass
        fs.append(finding(f"zizmor.{r.get('ident')}", sev if sev in SEVERITIES else "medium", "ci", loc or r.get("ident", "?"),
                          f"zizmor: {r.get('desc')}", "", r.get("url", ""), source="zizmor", refs=[r.get("url")] if r.get("url") else []))


def check_scanners(out, args):
    fs, notes = [], []
    raw = Path(out) / "raw" / "scanners"
    raw.mkdir(parents=True, exist_ok=True)
    for fn in (scan_gitleaks, scan_trufflehog, scan_trivy, scan_zizmor):
        fn(fs, notes, raw)
    write_phase(out, "scanners", fs, notes)


# ---------------------------------------------------------------- cluster
def owner_of(pod):
    md = pod["metadata"]
    ns = md["namespace"]
    refs = md.get("ownerReferences") or []
    if not refs:
        return f"{ns}/Pod/{md['name']}"
    k, n = refs[0]["kind"], refs[0]["name"]
    if k == "ReplicaSet":
        k, n = "Deployment", n.rsplit("-", 1)[0]
    elif k == "Job" and re.search(r"-\d{6,}$", n):
        k, n = "CronJob", n.rsplit("-", 1)[0]
    return f"{ns}/{k}/{n}"


def check_cluster(out, args):
    kc = args.kubeconfig
    fs, notes, inv = [], [], {}
    pods, err = kubectl_json(["get", "pods", "-A"], kc)
    if pods is None:
        write_phase(out, "cluster", [], [f"cluster not reachable: {err}"], ran=False)
        return

    # --- workloads
    seen = {}
    gaps = {"root": set(), "privesc": set(), "rofs": set(), "caps": set(), "seccomp": set()}
    images = set()
    for p in pods["items"]:
        if p.get("status", {}).get("phase") in ("Succeeded", "Failed"):
            continue
        w = owner_of(p)
        ns = p["metadata"]["namespace"]
        if w in seen:
            continue
        seen[w] = True
        spec = p["spec"]
        psc = spec.get("securityContext") or {}
        platform = ns in PLATFORM_NS
        for flag in ("hostNetwork", "hostPID", "hostIPC"):
            if spec.get(flag):
                fs.append(finding(f"k8s.{flag}", "low" if platform else "medium", "cluster", w, f"Pod uses {flag}",
                                  "The pod shares the node's namespace, so a compromise reaches the node's network or processes.",
                                  "Remove it unless the component needs it (CNI, node exporters, VPN)."))
        for v in spec.get("volumes") or []:
            hp = (v.get("hostPath") or {}).get("path")
            if hp:
                danger = hp in ("/", "/etc", "/root", "/var/lib/kubelet") or "sock" in hp
                sev = ("medium" if danger else "low") if platform else ("high" if danger else "medium")
                fs.append(finding("k8s.hostpath", sev, "cluster", f"{w} {hp}",
                                  f"Mounts host path `{hp}`", "Host paths bypass storage isolation; a socket or /etc mount is a path to root on the node.",
                                  "Use a PVC, or mount read-only and narrow the path."))
        for c in (spec.get("containers") or []) + (spec.get("initContainers") or []):
            images.add(c.get("image", ""))
            sc = c.get("securityContext") or {}
            if sc.get("privileged"):
                fs.append(finding("k8s.privileged", "medium" if platform else "high", "cluster", f"{w} [{c['name']}]", "Privileged container",
                                  "Full access to the node's devices and kernel.", "Drop privileged; grant only the capabilities it needs."))
            add = set((sc.get("capabilities") or {}).get("add") or [])
            risky = add & {"SYS_ADMIN", "NET_ADMIN", "ALL", "SYS_PTRACE", "SYS_MODULE", "DAC_READ_SEARCH", "NET_RAW"}
            if risky:
                fs.append(finding("k8s.capabilities", "low" if platform else "medium", "cluster", f"{w} [{c['name']}]",
                                  f"Adds capabilities {', '.join(sorted(risky))}", "", "Remove capabilities that are not required."))
            run_as = sc.get("runAsUser", psc.get("runAsUser"))
            non_root = sc.get("runAsNonRoot", psc.get("runAsNonRoot"))
            if run_as == 0:
                fs.append(finding("k8s.uid0", "low" if platform else "medium", "cluster", f"{w} [{c['name']}]", "Container set to run as UID 0",
                                  "", "Run as a non-root UID if the image supports it."))
            elif not non_root and run_as is None:
                gaps["root"].add(w)
            if sc.get("allowPrivilegeEscalation") is not False and not sc.get("privileged"):
                gaps["privesc"].add(w)
            if not sc.get("readOnlyRootFilesystem"):
                gaps["rofs"].add(w)
            if "ALL" not in ((sc.get("capabilities") or {}).get("drop") or []):
                gaps["caps"].add(w)
            if not (sc.get("seccompProfile") or psc.get("seccompProfile")):
                gaps["seccomp"].add(w)
            lit = [e["name"] for e in c.get("env") or [] if e.get("value") and SECRETISH.search(e["name"]) and not e.get("valueFrom")
                   and not re.search(r"_(FILE|NAME|PATH|NAMESPACE|LOGIN|ENABLED|URL)$|^(ALLOW|ENABLE|DISABLE)_", e["name"])
                   and not re.fullmatch(r"(true|false|\d+|/.*)", e["value"].strip(), re.I)]
            if lit:
                fs.append(finding("k8s.env-literal-secret", "high", "cluster", f"{w} [{c['name']}]",
                                  "Credential-like env var with a literal value in the pod spec",
                                  f"Variables: {', '.join(lit)}. Literal values are visible to anyone who can read the pod or its ArgoCD manifest.",
                                  "Move the value into a Secret (SopsSecret) and use valueFrom.secretKeyRef."))
    labels = {"root": ("No runAsNonRoot / runAsUser: may run as root", "low"),
              "privesc": ("allowPrivilegeEscalation not set to false", "low"),
              "rofs": ("Writable root filesystem", "info"),
              "caps": ("Capabilities not dropped (drop: [ALL])", "info"),
              "seccomp": ("No seccomp profile set", "info")}
    for k, ws in gaps.items():
        if ws:
            app = sorted(w for w in ws if w.split("/")[0] not in PLATFORM_NS)
            title, sev = labels[k]
            fs.append(finding(f"k8s.hardening.{k}", sev, "cluster", f"{len(ws)} workloads", title,
                              f"{len(app)} app workloads, {len(ws) - len(app)} platform workloads. App workloads: " + ", ".join(app[:40]) + (" ..." if len(app) > 40 else ""),
                              "Add a restricted securityContext in the chart values; a Kyverno mutate policy can add the defaults cluster-wide."))
    inv["workloads"] = len(seen)
    inv["images"] = sorted(i for i in images if i)

    # --- namespaces: PSA + network policy coverage
    nss, _ = kubectl_json(["get", "ns"], kc)
    pod_ns = {p["metadata"]["namespace"] for p in pods["items"]}
    netpol, _ = kubectl_json(["get", "networkpolicy", "-A"], kc)
    cnp, _ = kubectl_json(["get", "ciliumnetworkpolicy", "-A"], kc)
    ccnp, _ = kubectl_json(["get", "ciliumclusterwidenetworkpolicy"], kc)
    covered = {i["metadata"]["namespace"] for src in (netpol, cnp) if src for i in src["items"]}
    inv["clusterwide_network_policies"] = [i["metadata"]["name"] for i in (ccnp or {}).get("items", [])]
    no_pol = sorted(pod_ns - covered - {"kube-system"})
    for ns in no_pol:
        fs.append(finding("k8s.no-netpol", "medium" if ns not in PLATFORM_NS else "low", "cluster", ns,
                          "Namespace has no NetworkPolicy",
                          "Any pod in the cluster can connect to every pod here" + (" (check the cluster-wide Cilium policies: " + ", ".join(inv["clusterwide_network_policies"]) + ")" if inv["clusterwide_network_policies"] else "") + ".",
                          "Add a default-deny ingress policy plus allow rules (argocd/dev/manifests/network-policies/)."))
    labels = {n["metadata"]["name"]: (n["metadata"].get("labels") or {}).get("pod-security.kubernetes.io/enforce")
              for n in (nss or {}).get("items", []) if n["metadata"]["name"] in pod_ns}
    no_psa = sorted(n for n, lvl in labels.items() if not lvl and n != "kube-system")
    # The API server can enforce a default level on unlabelled namespaces (Talos
    # enforces "baseline" by default). Ask it: a server-side dry run of a
    # privileged pod in an unlabelled namespace. Nothing is created.
    default_level = None
    if no_psa:
        probe = json.dumps({"apiVersion": "v1", "kind": "Pod", "metadata": {"name": "audit-psa-probe", "namespace": no_psa[0]},
                            "spec": {"containers": [{"name": "p", "image": "registry.k8s.io/pause:3.10", "securityContext": {"privileged": True}}]}})
        rc, o, e = run(["kubectl", "--kubeconfig", str(kc), "--request-timeout=30s", "create", "--dry-run=server", "-o", "name", "-f", "-"],
                       timeout=60, input=probe)
        m = re.search(r'violates PodSecurity "(\w+):', e)
        default_level = m.group(1) if m else None
    inv["pod_security_default"] = default_level or "none"
    inv["pod_security_privileged_namespaces"] = sorted(n for n, lvl in labels.items() if lvl == "privileged")
    if no_psa and default_level not in ("baseline", "restricted"):
        fs.append(finding("k8s.no-psa", "low", "cluster", f"{len(no_psa)} namespaces", "No Pod Security Admission enforce label",
                          "Namespaces: " + ", ".join(no_psa) + ". The API server enforces no default level either.",
                          "Label app namespaces with enforce=baseline (or restricted) as a second layer to Kyverno."))

    # --- RBAC
    crbs, _ = kubectl_json(["get", "clusterrolebindings"], kc)
    crs, _ = kubectl_json(["get", "clusterroles"], kc)
    rbs, _ = kubectl_json(["get", "rolebindings", "-A"], kc)
    roles, _ = kubectl_json(["get", "roles", "-A"], kc)

    def subj(s):
        return f"{s['kind']}:{(s.get('namespace') + '/') if s.get('namespace') else ''}{s['name']}"

    bound = {}
    for b in (crbs or {}).get("items", []):
        subs = [subj(s) for s in b.get("subjects") or []]
        bound.setdefault(("ClusterRole", b["roleRef"]["name"], None), []).extend(subs)
        if b["roleRef"]["name"] == "cluster-admin":
            for s in b.get("subjects") or []:
                if s["name"].startswith("system:") or s.get("namespace") == "kube-system":
                    continue
                ns = s.get("namespace") or ""
                group = s["kind"] in ("Group", "User")
                fs.append(finding("rbac.cluster-admin", "low" if (ns in PLATFORM_NS or group) else "high", "cluster",
                                  f"{b['metadata']['name']} -> {subj(s)}", "Subject bound to cluster-admin",
                                  "Full control of the cluster, including every Secret." + (" Membership comes from authentik (OIDC): check who is in this group and that they all have MFA." if group else ""),
                                  "Replace with a narrower ClusterRole if the subject does not need everything."))
    for b in (rbs or {}).get("items", []):
        rr = b["roleRef"]
        key = (rr["kind"], rr["name"], None if rr["kind"] == "ClusterRole" else b["metadata"]["namespace"])
        bound.setdefault(key, []).extend(f"{subj(s)} (in {b['metadata']['namespace']})" for s in b.get("subjects") or [])
    builtin = {"cluster-admin", "admin", "edit", "view"}
    for kind, items in (("ClusterRole", (crs or {}).get("items", [])), ("Role", (roles or {}).get("items", []))):
        for r in items:
            name = r["metadata"]["name"]
            ns = r["metadata"].get("namespace")
            if name.startswith("system:") or name in builtin or r.get("aggregationRule"):
                continue
            subs = bound.get((kind, name, ns))
            if not subs:
                continue
            subs_ns = {s.split(":", 1)[1].split("/")[0] for s in subs if s.startswith("ServiceAccount:")}
            platform = (ns in PLATFORM_NS) or (subs_ns and subs_ns <= PLATFORM_NS)
            res_label = f"{kind} {(ns + '/') if ns else ''}{name}"
            for rule in r.get("rules") or []:
                verbs, resources = set(rule.get("verbs") or []), set(rule.get("resources") or [])
                if "*" in verbs and "*" in resources:
                    fs.append(finding("rbac.wildcard", "low" if platform else "high", "cluster", res_label, "Role grants * on *",
                                      "Bound to: " + ", ".join(subs[:8]), "Narrow it to the resources and verbs the component uses."))
                    break
                if verbs & {"escalate", "bind", "impersonate"}:
                    fs.append(finding("rbac.escalate", "low" if platform else "high", "cluster", res_label,
                                      f"Role can {', '.join(sorted(verbs & {'escalate', 'bind', 'impersonate'}))}",
                                      "These verbs let the holder give itself more rights. Bound to: " + ", ".join(subs[:8]), "Remove them unless the component manages RBAC."))
                if "secrets" in resources and verbs & {"get", "list", "watch", "*"} and kind == "ClusterRole" and not platform:
                    fs.append(finding("rbac.secrets", "medium", "cluster", res_label, "Can read Secrets",
                                      "Bound to: " + ", ".join(subs[:8]) + ". With a ClusterRoleBinding this is every Secret in the cluster.",
                                      "Scope it to a Role in one namespace, or to named resources (resourceNames)."))
                if "pods/exec" in resources and verbs & {"create", "*"} and not platform:
                    fs.append(finding("rbac.exec", "medium", "cluster", res_label, "Can exec into pods",
                                      "Bound to: " + ", ".join(subs[:8]), "Limit exec to admins."))

    # --- services
    svcs, _ = kubectl_json(["get", "svc", "-A"], kc)
    exposed = []
    for s in (svcs or {}).get("items", []):
        t = s["spec"].get("type")
        if t in ("LoadBalancer", "NodePort"):
            ips = [i.get("ip") for i in ((s.get("status") or {}).get("loadBalancer") or {}).get("ingress") or []]
            ports = [f"{p.get('port')}/{p.get('protocol')}" for p in s["spec"].get("ports") or []]
            exposed.append(f"{s['metadata']['namespace']}/{s['metadata']['name']} {t} {','.join(filter(None, ips))} {' '.join(ports)}")
    inv["lan_services"] = exposed
    if exposed:
        fs.append(finding("k8s.lan-services", "info", "cluster", f"{len(exposed)} services", "Services reachable on the LAN outside Traefik",
                          "\n".join(exposed), "Check each one is meant to be reachable without going through Traefik and authentik."))

    # --- Kyverno
    cpol, _ = kubectl_json(["get", "clusterpolicy"], kc)
    for p in (cpol or {}).get("items", []):
        spec = p.get("spec") or {}
        actions = {spec.get("validationFailureAction")} | {((r.get("validate") or {}).get("failureAction")) for r in spec.get("rules") or []}
        if any(a and a.lower() == "audit" for a in actions):
            fs.append(finding("kyverno.audit", "low", "cluster", p["metadata"]["name"], "Kyverno policy only audits",
                              "Violations are reported but not blocked.", "Move it to Enforce after the existing violations are fixed or excepted."))
    polr, _ = kubectl_json(["get", "policyreport", "-A"], kc)
    # Kyverno keeps old results for namespaces a policy has since excluded,
    # so drop failures in namespaces the policy excludes now.
    excluded = {p["metadata"]["name"]: {ns for r in (p.get("spec") or {}).get("rules") or []
                                        for blk in ((r.get("exclude") or {}).get("any") or [])
                                        for ns in ((blk.get("resources") or {}).get("namespaces") or [])}
                for p in (cpol or {}).get("items", [])}
    fails = {}
    for r in (polr or {}).get("items", []):
        # Kyverno 1.10+ writes one report per resource and names it in `scope`;
        # older reports list resources per result.
        scope = r.get("scope") or {}
        for res in r.get("results") or []:
            if res.get("result") == "fail":
                for o in res.get("resources") or [scope]:
                    if o.get("kind") in ("Pod", "ReplicaSet", "Job"):
                        continue  # report the controller, not each pod
                    if o.get("namespace", r["metadata"]["namespace"]) in excluded.get(res.get("policy"), set()):
                        continue
                    fails.setdefault(res.get("policy", "?"), set()).add(f"{o.get('namespace', r['metadata']['namespace'])}/{o.get('kind', '')}/{o.get('name', '')}")
    for pol, rs in fails.items():
        fs.append(finding("kyverno.fail", "medium", "cluster", pol, f"{len(rs)} resources fail Kyverno policy {pol}",
                          ", ".join(sorted(rs)[:30]), "Fix the resources or add a PolicyException with a reason.", source="kyverno"))

    # --- cert-manager
    certs, _ = kubectl_json(["get", "certificates", "-A"], kc)
    for c in (certs or {}).get("items", []):
        st = c.get("status") or {}
        name = f"{c['metadata']['namespace']}/{c['metadata']['name']}"
        ready = any(x.get("type") == "Ready" and x.get("status") == "True" for x in st.get("conditions") or [])
        if not ready:
            fs.append(finding("cert.not-ready", "medium", "cluster", name, "Certificate is not Ready", "", "Check `kubectl describe certificate` and the cert-manager logs."))
        na = st.get("notAfter")
        if na:
            days = (dt.datetime.fromisoformat(na.replace("Z", "+00:00")) - now()).days
            if days < 14:
                fs.append(finding("cert.expiring", "high" if days < 3 else "medium", "cluster", name, f"Certificate expires in {days} days", "", "Check why renewal fails."))

    # --- ArgoCD
    cm, _ = kubectl_json(["-n", "argocd", "get", "cm", "argocd-cm"], kc)
    rbac, _ = kubectl_json(["-n", "argocd", "get", "cm", "argocd-rbac-cm"], kc)
    d = (cm or {}).get("data") or {}
    if cm is not None:
        if d.get("users.anonymous.enabled") == "true":
            fs.append(finding("argocd.anonymous", "critical", "cluster", "argocd-cm", "ArgoCD allows anonymous access", "", "Set users.anonymous.enabled to false."))
        if d.get("admin.enabled", "true") != "false":
            fs.append(finding("argocd.local-admin", "low", "cluster", "argocd-cm", "ArgoCD local admin account is enabled",
                              "A password login that bypasses authentik SSO and MFA.", "Set admin.enabled: false once SSO admin access is confirmed (keep the break-glass procedure in the DR doc)."))
        if d.get("exec.enabled") == "true":
            fs.append(finding("argocd.exec", "low", "cluster", "argocd-cm", "ArgoCD web terminal is enabled", "", "Turn it off unless used; it is pods/exec through the UI."))
    pdef = ((rbac or {}).get("data") or {}).get("policy.default", "")
    if "role:admin" in pdef:
        fs.append(finding("argocd.default-admin", "high", "cluster", "argocd-rbac-cm", "Every ArgoCD login gets admin", "policy.default is role:admin.", "Set policy.default to '' or role:readonly and grant admin by group."))
    apps, _ = kubectl_json(["-n", "argocd", "get", "applications"], kc)
    drift = []
    for a in (apps or {}).get("items", []):
        st = a.get("status") or {}
        if (st.get("sync") or {}).get("status") == "OutOfSync" or (st.get("health") or {}).get("status") in ("Degraded", "Missing"):
            drift.append(f"{a['metadata']['name']} ({(st.get('sync') or {}).get('status')}/{(st.get('health') or {}).get('status')})")
    if drift:
        fs.append(finding("argocd.drift", "low", "cluster", f"{len(drift)} applications", "Applications out of sync or unhealthy",
                          ", ".join(drift), "Drift can hide hand-made changes that git does not show; check each one."))

    # --- nodes
    nodes, _ = kubectl_json(["get", "nodes"], kc)
    inv["nodes"] = [f"{n['metadata']['name']} {n['status']['nodeInfo']['osImage']} kubelet {n['status']['nodeInfo']['kubeletVersion']}"
                    for n in (nodes or {}).get("items", [])]
    rc, ver, _ = run(["kubectl", "--kubeconfig", str(kc), "version", "-o", "json"], timeout=30)
    try:
        inv["server_version"] = json.loads(ver)["serverVersion"]["gitVersion"]
    except Exception:
        pass

    # --- optional image CVE scan
    if args.images:
        if not tool("trivy"):
            notes.append("--images asked but trivy is not installed")
        else:
            for img in inv["images"]:
                rc, o, e = run(["trivy", "image", "-q", "--format", "json", "--severity", "CRITICAL,HIGH", "--ignore-unfixed", "--scanners", "vuln", img], timeout=600)
                if rc != 0 or not o.strip():
                    notes.append(f"trivy image {img}: {e.strip()[:120]}")
                    continue
                vulns = [v for r in json.loads(o).get("Results") or [] for v in r.get("Vulnerabilities") or []]
                crit = [v for v in vulns if v.get("Severity") == "CRITICAL"]
                high = [v for v in vulns if v.get("Severity") == "HIGH"]
                if crit or len(high) >= 5:
                    fs.append(finding("image.cves", "high" if crit else "medium", "cluster", img,
                                      f"Image has {len(crit)} critical and {len(high)} high CVEs with fixes available",
                                      ", ".join(sorted({v['VulnerabilityID'] for v in crit})[:15]), "Update the image tag (check Renovate PRs).", source="trivy"))
    else:
        notes.append("image CVE scan not run (add --images; takes 10-30 min)")

    write_phase(out, "cluster", fs, notes, inventory=inv)


# ---------------------------------------------------------------- exposure
def public_dns(host):
    rc, out, _ = run(["dig", "+short", "+time=3", "+tries=1", "@1.1.1.1", host, "A"], timeout=10)
    return [l for l in out.split() if re.fullmatch(r"\d+\.\d+\.\d+\.\d+", l)]


def http_probe(url, timeout=8):
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None
    ctx = ssl.create_default_context()
    opener = urllib.request.build_opener(NoRedirect, urllib.request.HTTPSHandler(context=ctx))
    req = urllib.request.Request(url, headers={"User-Agent": "nikflix-security-audit"})
    try:
        r = opener.open(req, timeout=timeout)
        return r.status, dict(r.headers), r.read(4096).decode("utf-8", "replace"), None
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), (e.read(4096) or b"").decode("utf-8", "replace"), None
    except Exception as e:
        return None, {}, "", str(e)[:160]


def tls_info(host):
    ctx = ssl.create_default_context()
    try:
        with socket.create_connection((host, 443), timeout=6) as s, ctx.wrap_socket(s, server_hostname=host) as t:
            c = t.getpeercert()
            exp = dt.datetime.strptime(c["notAfter"], "%b %d %H:%M:%S %Y %Z").replace(tzinfo=dt.timezone.utc)
            issuer = dict(x[0] for x in c["issuer"]).get("organizationName", "?")
            return {"days": (exp - now()).days, "issuer": issuer, "version": t.version()}
    except ssl.SSLCertVerificationError as e:
        return {"error": f"verify failed: {e.verify_message}"}
    except Exception as e:
        return {"error": str(e)[:120]}


def check_exposure(out, args):
    kc = args.kubeconfig
    fs, notes, inv = [], [], {"hosts": []}
    ing, err = kubectl_json(["get", "ingress", "-A"], kc)
    if ing is None:
        write_phase(out, "exposure", [], [f"cluster not reachable: {err}"], ran=False)
        return
    hosts = {}
    for i in ing["items"]:
        ann = (i["metadata"].get("annotations") or {}).get("traefik.ingress.kubernetes.io/router.middlewares", "")
        for r in i["spec"].get("rules") or []:
            if r.get("host"):
                h = hosts.setdefault(r["host"], {"host": r["host"], "ns": i["metadata"]["namespace"], "middlewares": set()})
                h["middlewares"].update(m for m in ann.split(",") if m)
    ir, _ = kubectl_json(["get", "ingressroutes.traefik.io", "-A"], kc)
    for i in (ir or {}).get("items", []):
        for r in i["spec"].get("routes") or []:
            for h in re.findall(r"Host\(`([^`]+)`\)", r.get("match", "")):
                e = hosts.setdefault(h, {"host": h, "ns": i["metadata"]["namespace"], "middlewares": set()})
                e["middlewares"].update(f"{m.get('namespace', i['metadata']['namespace'])}-{m['name']}" for m in r.get("middlewares") or [])

    no_hsts, disclose = [], []
    for h in sorted(hosts.values(), key=lambda x: x["host"]):
        host = h["host"]
        h["public"] = bool(public_dns(host))
        h["sso"] = any("forward-auth" in m or "authentik" in m for m in h["middlewares"])
        redirect_only = any("redirect" in m or "to-request" in m for m in h["middlewares"])
        status, headers, body, err = http_probe(f"https://{host}/")
        hl = {k.lower(): v for k, v in headers.items()}
        loc = hl.get("location", "")
        h.update(status=status, error=err, location=loc[:120])
        tls = tls_info(host)
        h["tls"] = tls
        res = f"{host} ({h['ns']})"
        if "error" in tls and not err:
            fs.append(finding("tls.invalid", "high" if h["public"] else "medium", "exposure", res, "TLS certificate does not verify", tls["error"], "Check the cert-manager Certificate for this host."))
        elif tls.get("days") is not None and tls["days"] < 14:
            fs.append(finding("tls.expiring", "medium", "exposure", res, f"Served certificate expires in {tls['days']} days", "", "Check renewal."))
        if status is None or redirect_only:
            inv["hosts"].append({k: (sorted(v) if isinstance(v, set) else v) for k, v in h.items()})
            continue
        login_redirect = status in (301, 302, 303, 307, 308) and re.search(r"auth\.|/login|/signin|/sso|oauth|outpost", loc, re.I)
        if not h["sso"] and status == 200 and not login_redirect:
            fs.append(finding("exposure.no-sso", "medium" if h["public"] else "info", "exposure", res,
                              ("Public" if h["public"] else "LAN-only") + " app without authentik forward-auth answers 200",
                              "It relies on its own login page (or has none). Check that the app has a login, uses SSO/OIDC, and that sign-up is closed.",
                              "Add the authentik forward-auth middleware, or confirm the app's own auth and accept."))
        if h["public"]:
            if "strict-transport-security" not in hl:
                no_hsts.append(host)
            for k in ("server", "x-powered-by"):
                if k in hl and re.search(r"\d", hl[k]):
                    disclose.append(f"{host}: {k}={hl[k][:40]}")
            for path, sig in (("/.git/HEAD", r"^ref:"), ("/.env", r"^[A-Z_]+="), ("/metrics", r"# HELP"), ("/server-status", r"Apache Server Status")):
                st, _, b, _ = http_probe(f"https://{host}{path}", timeout=6)
                if st == 200 and re.search(sig, b, re.M):
                    fs.append(finding("exposure.sensitive-path", "high", "exposure", f"{host}{path}", f"Public host serves {path}",
                                      "Readable without login from the internet.", "Block the path in the app or with a Traefik middleware."))
        inv["hosts"].append({k: (sorted(v) if isinstance(v, set) else v) for k, v in h.items()})
    if no_hsts:
        fs.append(finding("exposure.no-hsts", "low", "exposure", f"{len(no_hsts)} public hosts", "Public hosts without HSTS",
                          ", ".join(no_hsts), "Add a Traefik headers middleware with stsSeconds on the websecure entrypoint."))
    if disclose:
        fs.append(finding("exposure.version-header", "info", "exposure", f"{len(disclose)} hosts", "Server version in response headers", "\n".join(disclose), "Strip the header in a Traefik middleware."))

    # Outside view through the VPS: is the WAN closed except for what is meant to be open,
    # and do LAN-only names answer when asked with their Host header?
    if args.outside:
        vps = args.vps
        rc, wan, _ = run(["dig", "+short", "myip.opendns.com", "@resolver1.opendns.com"], timeout=10)
        wan = wan.strip()
        if not re.fullmatch(r"\d+\.\d+\.\d+\.\d+", wan):
            notes.append("outside view skipped: could not learn the WAN address")
        else:
            ports = [21, 22, 23, 25, 53, 80, 81, 110, 111, 135, 139, 143, 389, 443, 445, 636, 993, 1883, 2049, 3000, 3306, 3389,
                     5000, 5432, 5900, 6443, 8000, 8006, 8080, 8081, 8096, 8123, 8443, 8920, 9000, 9090, 9100, 9443, 10250, 32400, 50000]
            script = (f'W={wan}; for p in {" ".join(map(str, ports))}; do timeout 3 bash -c "</dev/tcp/$W/$p" 2>/dev/null && echo open:$p; done; '
                      'base=$(curl -sk --max-time 6 --resolve nonexistent-audit-probe.invalid:443:$W -o /dev/null -w "%{http_code}:%{size_download}" https://nonexistent-audit-probe.invalid/); echo base:$base; ')
            lan_hosts = [x["host"] for x in inv["hosts"] if not x.get("public")]
            for hh in lan_hosts:
                script += f'echo host:{hh}:$(curl -sk --max-time 6 --resolve {hh}:443:$W -o /dev/null -w "%{{http_code}}:%{{size_download}}" https://{hh}/); '
            rc, o, e = run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "-i", str(Path(args.vps_key).expanduser()), f"root@{vps}", script], timeout=400)
            if rc != 0 and not o:
                notes.append(f"outside view failed (ssh to VPS): {e.strip()[:160]}")
            else:
                opened = [int(l.split(":")[1]) for l in o.splitlines() if l.startswith("open:")]
                inv["wan_open_tcp"] = opened
                for p in opened:
                    if p not in (80, 443):
                        fs.append(finding("wan.open-port", "high", "exposure", f"WAN tcp/{p}", f"TCP port {p} is open on the home WAN address",
                                          "Reachable from the internet (tested from the VPS).", "Check the gateway port forwards; close it or restrict the source."))
                base = next((l.split(":", 1)[1] for l in o.splitlines() if l.startswith("base:")), "")
                for l in o.splitlines():
                    if l.startswith("host:"):
                        _, hh, code, size = l.split(":", 3)
                        if code not in ("000", "") and f"{code}:{size}" != base and not code.startswith("5"):
                            fs.append(finding("wan.lan-host-reachable", "high", "exposure", hh, "LAN-only host answers from the internet",
                                              f"Asked from the VPS with the Host header set, the WAN address answered {code} ({size} bytes), unlike an unknown host ({base}).",
                                              "Make the public proxy reject hosts it does not publish (default site returns 444/404)."))
                notes.append(f"outside view: tested {len(ports)} TCP ports and {len(lan_hosts)} LAN-only hosts from the VPS. UDP (WireGuard 51820) is not testable this way.")
    else:
        notes.append("outside view not run (add --outside: probes the WAN address from the VPS)")
    write_phase(out, "exposure", fs, notes, inventory=inv)


# ---------------------------------------------------------------- hosts
HOST_SCRIPT = r"""
echo "== os"; . /etc/os-release; echo "$PRETTY_NAME"; uname -r
command -v pveversion >/dev/null && pveversion
echo "== updates"; apt-get -s -o Debug::NoLocking=1 upgrade 2>/dev/null | grep '^Inst' | wc -l
echo "== secupdates"; apt-get -s -o Debug::NoLocking=1 upgrade 2>/dev/null | grep '^Inst' | grep -ci securi
echo "== reboot"; [ -f /var/run/reboot-required ] && echo yes || echo no
echo "== sshd"; sshd -T 2>/dev/null | grep -Ei '^(permitrootlogin|passwordauthentication|kbdinteractiveauthentication|pubkeyauthentication|x11forwarding|maxauthtries) '
echo "== uid0"; awk -F: '$3==0{print $1}' /etc/passwd
echo "== listen"; ss -tlnH 2>/dev/null | awk '{print $4}' | sort -u
echo "== services"; for s in unattended-upgrades fail2ban ufw pve-firewall docker; do echo "$s $(systemctl is-active $s 2>/dev/null)"; done
echo "== fw"; (command -v pve-firewall >/dev/null && pve-firewall status) || (command -v ufw >/dev/null && ufw status | head -1) || echo none
echo "== pveusers"; command -v pveum >/dev/null && pveum user list --output-format json 2>/dev/null | python3 -c 'import json,sys;[print(u["userid"],u.get("enable",1)) for u in json.load(sys.stdin)]'
echo "== docker"; command -v docker >/dev/null && docker ps --format '{{.Image}} {{.Ports}}' 2>/dev/null
echo "== end"
"""


def parse_sections(text):
    sec, cur = {}, None
    for line in text.splitlines():
        if line.startswith("== "):
            cur = line[3:].strip()
            sec[cur] = []
        elif cur:
            sec[cur].append(line.strip())
    return sec


def check_hosts(out, args):
    fs, notes, inv = [], [], {}
    targets = [("helium", "192.168.10.10", "~/.ssh/id_ed25519_proxmox", "proxmox"),
               ("neon", "192.168.10.20", "~/.ssh/id_ed25519_proxmox", "proxmox"),
               ("argon", "192.168.10.30", "~/.ssh/id_ed25519_proxmox", "proxmox"),
               ("status-vps", args.vps, args.vps_key, "vps")]
    for name, ip, key, role in targets:
        rc, o, e = run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "-i", str(Path(key).expanduser()), f"root@{ip}", "bash -s"],
                       timeout=180, input=HOST_SCRIPT)
        if "== end" not in o:
            notes.append(f"{name}: not checked ({e.strip()[:120] or 'ssh failed'})")
            continue
        s = parse_sections(o)
        inv[name] = {"os": s.get("os", []), "listen": s.get("listen", []), "docker": s.get("docker", [])}
        res = f"{name} ({role})"
        sshd = dict(l.split(" ", 1) for l in s.get("sshd", []) if " " in l)
        if sshd.get("permitrootlogin") == "yes":
            fs.append(finding("host.ssh-root-password", "high", "hosts", res, "SSH allows root login with a password", "", "Set PermitRootLogin prohibit-password."))
        if sshd.get("passwordauthentication") == "yes":
            fs.append(finding("host.ssh-password", "high" if role == "vps" else "medium", "hosts", res, "SSH accepts passwords", "Open to password guessing" + (" from the whole internet." if role == "vps" else "."), "Set PasswordAuthentication no (keys only)."))
        if sshd.get("x11forwarding") == "yes":
            fs.append(finding("host.x11", "info", "hosts", res, "SSH X11 forwarding on", "", "Turn it off."))
        upd = int((s.get("updates") or ["0"])[0] or 0)
        sec = int((s.get("secupdates") or ["0"])[0] or 0)
        if sec:
            fs.append(finding("host.security-updates", "medium", "hosts", res, f"{sec} security updates pending ({upd} updates in total)", "", "Run the update playbook (ansible/playbooks/update.yml) in the maintenance window."))
        elif upd > 20:
            fs.append(finding("host.updates", "low", "hosts", res, f"{upd} package updates pending", "", "Run the update playbook in the maintenance window."))
        if (s.get("reboot") or ["no"])[0] == "yes":
            fs.append(finding("host.reboot", "low", "hosts", res, "Reboot required to load updates (kernel or libraries)", "", "Reboot in the maintenance window."))
        extra_uid0 = [u for u in s.get("uid0", []) if u and u != "root"]
        if extra_uid0:
            fs.append(finding("host.uid0", "high", "hosts", res, "Extra UID 0 accounts", ", ".join(extra_uid0), "Remove them."))
        svc = dict(l.split(" ", 1) for l in s.get("services", []) if " " in l)
        if svc.get("unattended-upgrades") != "active":
            fs.append(finding("host.no-auto-updates", "low" if role == "proxmox" else "medium", "hosts", res, "Unattended security upgrades not active", "", "Enable unattended-upgrades for the security pocket."))
        if role == "vps":
            fw = " ".join(s.get("fw", []))
            if "active" not in fw.lower() or "inactive" in fw.lower():
                fs.append(finding("host.vps-firewall", "medium", "hosts", res, "VPS host firewall is not active",
                                  "Every listening port is reachable from the internet: " + ", ".join(s.get("listen", [])[:20]),
                                  "Enable ufw/nftables allowing only 22, 80, 443 (and restrict 22 by source if possible)."))
            if svc.get("fail2ban") != "active" and sshd.get("passwordauthentication") == "yes":
                fs.append(finding("host.no-fail2ban", "low", "hosts", res, "No fail2ban with password SSH", "", "Install fail2ban or turn off passwords."))
        public_listen = [l for l in s.get("listen", []) if l.startswith(("0.0.0.0", "*", "[::]"))]
        inv[name]["public_listen"] = public_listen

    # Talos versions (read-only API call; never dump machine config, it holds secrets)
    if Path(args.talosconfig).exists() and tool("talosctl"):
        rc, o, e = run(["talosctl", "--talosconfig", str(args.talosconfig), "version", "--short"], timeout=60)
        inv["talos"] = o.strip().splitlines()[-8:] if rc == 0 else [e.strip()[:160]]
    else:
        notes.append("talosctl or talosconfig missing: Talos version not checked")
    notes.append("legacy hosts 192.168.50.140 / .150 and the Mac mini are not checked by the script (password-only SSH); see SKILL.md")
    write_phase(out, "hosts", fs, notes, inventory=inv)


# ---------------------------------------------------------------- identity (authentik)
AK_QUERY = """
from authentik.core.models import User
from authentik.flows.models import Flow
for u in User.objects.filter(groups__is_superuser=True, is_active=True).distinct():
    mfa = any(getattr(u, r).filter(**({'confirmed': True} if r in ('totpdevice_set',) else {})).exists()
              for r in ('totpdevice_set', 'webauthndevice_set', 'duodevice_set', 'smsdevice_set', 'emaildevice_set') if hasattr(u, r))
    print('AUDIT|SUPERUSER|%s|%s|%s' % (u.username, 'mfa' if mfa else 'nomfa', u.last_login.date() if u.last_login else 'never'))
print('AUDIT|USERS|%d' % User.objects.filter(is_active=True, type__in=['internal', 'external']).count())
for f in Flow.objects.filter(designation='enrollment'):
    print('AUDIT|ENROLL|%s|%s' % (f.slug, ','.join(b.stage.__class__.__name__ for b in f.flowstagebinding_set.all())))
"""


def check_identity(out, args):
    fs, notes, inv = [], [], {}
    rc, o, e = run(["kubectl", "--kubeconfig", str(args.kubeconfig), "-n", "authentik", "exec", "deploy/authentik-server", "--",
                    "ak", "shell", "-c", AK_QUERY], timeout=180)
    lines = [l.split("|")[1:] for l in o.splitlines() if l.startswith("AUDIT|")]
    if not lines:
        write_phase(out, "identity", [], [f"authentik query failed: {(e or o).strip()[-200:]}"], ran=False)
        return
    admins = []
    for l in lines:
        if l[0] == "SUPERUSER":
            admins.append(l[1])
            if l[2] == "nomfa":
                fs.append(finding("ak.admin-no-mfa", "high", "identity", f"authentik superuser {l[1]}", "authentik superuser has no MFA device",
                                  f"Last login {l[3]}. A stolen password gives full control of SSO, which gates every app.",
                                  "Enrol TOTP or WebAuthn for this account and add an authenticator-validate stage to the login flow."))
        elif l[0] == "USERS":
            inv["active_users"] = int(l[1])
        elif l[0] == "ENROLL":
            inv.setdefault("enrollment_flows", []).append(f"{l[1]}: {l[2]}")
            if "InvitationStage" not in l[2]:
                fs.append(finding("ak.open-enrollment", "medium" if "source" not in l[1] else "low", "identity", f"flow {l[1]}",
                                  "Enrollment flow without an invitation stage",
                                  f"Stages: {l[2]}. If a login page or source links to it, anyone can create an account.",
                                  "Check which brand or source uses it; add an invitation or expression policy, or unbind it."))
    inv["superusers"] = len(admins)
    if len(admins) > 2:
        fs.append(finding("ak.many-admins", "low", "identity", "authentik superusers", f"{len(admins)} superuser accounts", ", ".join(admins), "Keep superuser to the people who run the lab."))
    write_phase(out, "identity", fs, notes, inventory=inv)


# ---------------------------------------------------------------- merge / save / accept
def load_json(p, default):
    try:
        return json.loads(Path(p).read_text())
    except Exception:
        return default


def previous_run():
    runs = sorted((STATE_DIR / "runs").glob("*/findings.json"))
    return runs[-1] if runs else None


def cmd_merge(out, args):
    raw = Path(out) / "raw"
    phases = [load_json(p, {}) for p in sorted(raw.glob("*.json"))]
    accepted = load_json(STATE_DIR / "accepted.json", {})
    prev_path = previous_run()
    prev = {f["id"]: f for f in load_json(prev_path, [])} if prev_path else {}
    findings, seen = [], set()
    for ph in phases:
        for f in ph.get("findings", []):
            if f["id"] in seen:
                continue
            seen.add(f["id"])
            f["new"] = bool(prev_path) and f["id"] not in prev
            if f["id"] in accepted:
                f["accepted"] = accepted[f["id"]]
            if f["id"] in prev:  # keep the triage from the last run
                for k in ("severity", "note"):
                    if prev[f["id"]].get(k) and prev[f["id"]].get("triaged"):
                        f[k] = prev[f["id"]][k]
                        f["triaged"] = True
            findings.append(f)
    order = {s: i for i, s in enumerate(SEVERITIES)}
    findings.sort(key=lambda f: (bool(f.get("accepted")), order.get(f["severity"], 9), f["area"], f["title"]))
    active = [f for f in findings if not f.get("accepted")]
    resolved = [{"id": i, "title": p["title"], "resource": p["resource"], "severity": p["severity"]}
                for i, p in prev.items() if i not in seen and i not in accepted]
    summary = {
        "generated": now().isoformat(timespec="seconds"),
        "baseline": str(prev_path.parent.name) if prev_path else None,
        "counts": {s: sum(1 for f in active if f["severity"] == s) for s in SEVERITIES},
        "areas": {a: sum(1 for f in active if f["area"] == a) for a in sorted({f["area"] for f in findings})},
        "new": sum(1 for f in active if f.get("new")),
        "accepted": len(findings) - len(active),
        "resolved": resolved,
        "coverage": [{"phase": p.get("phase"), "ran": p.get("ran"), "at": p.get("at"), "notes": p.get("notes", []),
                      "findings": len(p.get("findings", []))} for p in phases],
        "inventory": {p.get("phase"): p.get("inventory", {}) for p in phases},
        "headline": "",
        "top": [],
    }
    rep = Path(out) / "report"
    rep.mkdir(parents=True, exist_ok=True)
    (rep / "findings.json").write_text(json.dumps(findings, indent=1))
    (rep / "summary.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps({k: summary[k] for k in ("counts", "areas", "new", "accepted", "baseline")}, indent=1))
    print(f"resolved since baseline: {len(resolved)}")
    print(f"wrote {rep}/findings.json and summary.json")


def cmd_save(out, args):
    rep = Path(out) / "report"
    dest = STATE_DIR / "runs" / now().strftime("%Y-%m-%d_%H%M")
    dest.mkdir(parents=True, exist_ok=True)
    for n in ("findings.json", "summary.json"):
        shutil.copy2(rep / n, dest / n)
    os.chmod(STATE_DIR, 0o700)
    print(f"saved baseline to {dest}")


def cmd_accept(out, args):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    p = STATE_DIR / "accepted.json"
    acc = load_json(p, {})
    for fid in args.ids:
        acc[fid] = {"reason": args.reason, "date": now().date().isoformat()}
    p.write_text(json.dumps(acc, indent=1))
    print(f"accepted {len(args.ids)} finding(s) in {p}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("phase", choices=["all", "repo", "scanners", "cluster", "identity", "exposure", "hosts", "merge", "save", "accept"])
    ap.add_argument("ids", nargs="*", help="finding ids (accept only)")
    ap.add_argument("--out", required=False, help="output folder (outside the repository)")
    ap.add_argument("--kubeconfig", default=os.environ.get("KUBECONFIG") or str(DEFAULT_KUBECONFIG))
    ap.add_argument("--talosconfig", default=os.environ.get("TALOSCONFIG") or str(DEFAULT_TALOSCONFIG))
    ap.add_argument("--images", action="store_true", help="trivy-scan every running image for CVEs (slow)")
    ap.add_argument("--outside", action="store_true", help="probe the WAN address from the VPS")
    ap.add_argument("--vps", default="104.129.28.176")
    ap.add_argument("--vps-key", default="~/.ssh/id_ed25519")
    ap.add_argument("--reason", default="", help="why the risk is accepted (accept only)")
    args = ap.parse_args()

    if args.phase == "accept":
        if not args.ids or not args.reason:
            ap.error("accept needs finding ids and --reason")
        return cmd_accept(None, args)
    if not args.out:
        ap.error("--out is required")
    out = Path(args.out).expanduser().resolve()
    repo_root = Path.cwd().resolve()
    if out == repo_root or repo_root in out.parents:
        ap.error("--out must be outside the repository (the repository is public)")
    args.kubeconfig = Path(args.kubeconfig).expanduser()
    args.talosconfig = Path(args.talosconfig).expanduser()

    steps = {"repo": check_repo, "scanners": check_scanners, "cluster": check_cluster, "identity": check_identity, "exposure": check_exposure,
             "hosts": check_hosts, "merge": cmd_merge, "save": cmd_save}
    order = ["repo", "scanners", "cluster", "identity", "exposure", "hosts", "merge"] if args.phase == "all" else [args.phase]
    for s in order:
        try:
            steps[s](out, args)
        except Exception as e:  # one phase failing must not stop the others
            write_phase(out, s, [], [f"phase crashed: {type(e).__name__}: {e}"], ran=False)


if __name__ == "__main__":
    sys.exit(main())
