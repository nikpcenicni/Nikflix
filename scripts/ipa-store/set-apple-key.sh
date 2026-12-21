#!/usr/bin/env bash
# Puts the App Store Connect API key for the IPA Store into the cluster:
#   - the .p8 file into the Secret ipa-store/ipa-store-certs (key AuthKey.p8),
#     made with kubectl. The key is never written to git, not even encrypted.
#   - its key ID and issuer ID into argocd/dev/values/ipa-store-values.yaml.
#     These are identifiers, not credentials: Apple puts them in every
#     signed request, and they are of no use without the .p8.
# Then commit and push the values file; ArgoCD does the rest.
#
# Usage:
#   scripts/ipa-store/set-apple-key.sh AuthKey_ABC123DEFG.p8 <issuer-id>
#   scripts/ipa-store/set-apple-key.sh AuthKey_ABC123DEFG.p8 ""   # individual key
#
# The key ID comes from the file name (AuthKey_<KEYID>.p8). Set KEY_ID to
# override it. Run it again to replace the key, or after a cluster rebuild
# (keep the .p8 in the password manager: the cluster has the only other copy).
set -euo pipefail

usage() { sed -n '2,16p' "$0" | sed 's/^# \{0,1\}//'; exit 1; }
[[ $# -eq 2 ]] || usage

p8=$1
issuer=$2
repo=$(git -C "$(dirname "$0")" rev-parse --show-toplevel)
values=$repo/argocd/dev/values/ipa-store-values.yaml
ns=ipa-store
secret=ipa-store-certs

[[ -f $p8 ]] || { echo "no such file: $p8" >&2; exit 1; }
grep -q -- '-----BEGIN PRIVATE KEY-----' "$p8" || { echo "$p8 is not an App Store Connect .p8 key" >&2; exit 1; }

key_id=${KEY_ID:-$(basename "$p8" | sed -n 's/^AuthKey_\([A-Z0-9]\{10\}\)\.p8$/\1/p')}
[[ $key_id =~ ^[A-Z0-9]{10}$ ]] || { echo "cannot read the key ID from the file name; set KEY_ID=<10 characters>" >&2; exit 1; }
if [[ -n $issuer && ! $issuer =~ ^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$ ]]; then
  echo "issuer ID must be a UUID (or \"\" for an individual key)" >&2; exit 1
fi

# The dev cluster (the default kubeconfig points at another cluster).
export KUBECONFIG=${KUBECONFIG:-$HOME/nikflix/development/talos/kubeconfig}
kubectl version --request-timeout=5s >/dev/null 2>&1 || { echo "cannot reach the cluster (KUBECONFIG=$KUBECONFIG)" >&2; exit 1; }

# A Secret that something else owns (for example a SopsSecret) would be
# replaced or deleted by its owner: refuse rather than lose the key.
owners=$(kubectl -n "$ns" get secret "$secret" -o jsonpath='{.metadata.ownerReferences[*].kind}' 2>/dev/null || true)
[[ -z $owners ]] || { echo "$ns/$secret is owned by $owners; remove that first" >&2; exit 1; }

# The namespace normally comes from ArgoCD (CreateNamespace); make it if the
# key is added before the first sync.
kubectl create namespace "$ns" --dry-run=client -o yaml | kubectl apply -f - >/dev/null

# The key goes from the file to the API server through a pipe only.
kubectl -n "$ns" create secret generic "$secret" \
  --from-file=AuthKey.p8="$p8" --dry-run=client -o yaml \
  | kubectl apply -f - >/dev/null
echo "Secret $ns/$secret updated."

sed -i.bak -E \
  -e "s/^(    keyId: ).*/\1\"$key_id\"/" \
  -e "s/^(    issuerId: ).*/\1\"$issuer\"/" \
  "$values" && rm -f "$values.bak"

if git -C "$repo" diff --quiet -- "$values"; then
  echo "Key ID and issuer ID unchanged; nothing to commit."
else
  echo "Key ID $key_id set in the values file. Commit and push it:"
  echo "  git commit -m 'chore(ipa-store): App Store Connect key ID' -- argocd/dev/values/ipa-store-values.yaml && git push"
fi
