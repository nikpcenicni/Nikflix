#!/usr/bin/env bash
# Puts the App Store Connect API key for the IPA Store into git:
#   - the .p8 file into AuthKey.p8 of the ipa-store-certs SopsSecret
#     (argocd/dev/manifests/secrets/ipa-store.yaml, SOPS-encrypted)
#   - its key ID and issuer ID into argocd/dev/values/ipa-store-values.yaml
# Then commit and push; ArgoCD does the rest.
#
# Usage:
#   scripts/ipa-store/set-apple-key.sh AuthKey_ABC123DEFG.p8 <issuer-id>
#   scripts/ipa-store/set-apple-key.sh AuthKey_ABC123DEFG.p8 ""   # individual key
#
# The key ID comes from the file name (AuthKey_<KEYID>.p8). Set KEY_ID to
# override it. Run it again to replace the key.
set -euo pipefail

usage() { sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//'; exit 1; }
[[ $# -eq 2 ]] || usage

p8=$1
issuer=$2
repo=$(git -C "$(dirname "$0")" rev-parse --show-toplevel)
secret=argocd/dev/manifests/secrets/ipa-store.yaml
values=argocd/dev/values/ipa-store-values.yaml

[[ -f $p8 ]] || { echo "no such file: $p8" >&2; exit 1; }
p8=$(cd "$(dirname "$p8")" && pwd)/$(basename "$p8")
grep -q -- '-----BEGIN PRIVATE KEY-----' "$p8" || { echo "$p8 is not an App Store Connect .p8 key" >&2; exit 1; }

key_id=${KEY_ID:-$(basename "$p8" | sed -n 's/^AuthKey_\([A-Z0-9]\{10\}\)\.p8$/\1/p')}
[[ $key_id =~ ^[A-Z0-9]{10}$ ]] || { echo "cannot read the key ID from the file name; set KEY_ID=<10 characters>" >&2; exit 1; }
if [[ -n $issuer && ! $issuer =~ ^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$ ]]; then
  echo "issuer ID must be a UUID (or \"\" for an individual key)" >&2; exit 1
fi

# The repo's age key (sops' macOS default location holds a different key).
export SOPS_AGE_KEY_FILE=${SOPS_AGE_KEY_FILE:-$HOME/.config/sops/age/keys.txt}

# sops decrypts to a temporary file, runs this "editor" on it, and encrypts
# the result again, so the plaintext key never lands in the repository.
editor=$(mktemp)
trap 'rm -f "$editor"' EXIT
cat >"$editor" <<'PY'
#!/usr/bin/env python3
import os, re, sys
path = sys.argv[1]
key = open(os.environ["IPA_P8"]).read().strip().splitlines()
out, skip_indent = [], None
for line in open(path).read().splitlines():
    if skip_indent is not None:
        if line.strip() and len(line) - len(line.lstrip()) > skip_indent:
            continue                      # old block-scalar body
        skip_indent = None
    m = re.match(r"^(\s*)AuthKey\.p8:", line)
    if m:
        ind = m.group(1)
        out.append(f"{ind}AuthKey.p8: |")
        out += [f"{ind}    {k}" for k in key]
        skip_indent = len(ind)
        continue
    out.append(line)
open(path, "w").write("\n".join(out) + "\n")
PY
chmod +x "$editor"

cd "$repo"
# sops exits 200 when the file did not change (same key again).
rc=0; IPA_P8=$p8 EDITOR="$editor" sops "$secret" || rc=$?
[[ $rc -eq 0 || $rc -eq 200 ]] || exit "$rc"

sed -i.bak -E \
  -e "s/^(    keyId: ).*/\1\"$key_id\"/" \
  -e "s/^(    issuerId: ).*/\1\"$issuer\"/" \
  "$values" && rm -f "$values.bak"

echo "Key $key_id stored. Check and push:"
echo "  git diff --stat && git commit -am 'chore(ipa-store): App Store Connect key' && git push"
