#!/usr/bin/env bash
# Puts the IPA Store's MDM push certificate (app sync) into the Secret
# ipa-store/ipa-store-certs, keys mdm-push.pem and mdm-push.key, with
# kubectl. The files are never written to git, not even encrypted. The
# other keys in the Secret (AuthKey.p8) stay as they are. Then it restarts
# the backend, which reads the files at start-up.
#
# Usage:
#   scripts/ipa-store/set-mdm-cert.sh mdm-push.pem mdm-push.key
#
# Run it again after a renewal, or after a cluster rebuild (after
# set-apple-key.sh). Keep both files in the password manager.
set -euo pipefail

usage() { sed -n '2,12p' "$0" | sed 's/^# \{0,1\}//'; exit 1; }
[[ $# -eq 2 ]] || usage

pem=$1
key=$2
ns=ipa-store
secret=ipa-store-certs

for f in "$pem" "$key"; do [[ -f $f ]] || { echo "no such file: $f" >&2; exit 1; }; done
openssl x509 -in "$pem" -noout -subject 2>/dev/null | grep -q com.apple.mgmt \
  || { echo "$pem is not an MDM push certificate (no com.apple.mgmt in the subject)" >&2; exit 1; }
[[ $(openssl x509 -in "$pem" -noout -pubkey | openssl sha256) == $(openssl pkey -in "$key" -pubout | openssl sha256) ]] \
  || { echo "$pem and $key do not agree" >&2; exit 1; }
openssl x509 -in "$pem" -noout -checkend 0 >/dev/null || { echo "$pem has expired" >&2; exit 1; }

export KUBECONFIG=${KUBECONFIG:-$HOME/nikflix/development/talos/kubeconfig}
kubectl version --request-timeout=5s >/dev/null 2>&1 || { echo "cannot reach the cluster (KUBECONFIG=$KUBECONFIG)" >&2; exit 1; }
kubectl -n "$ns" get secret "$secret" >/dev/null 2>&1 \
  || { echo "$ns/$secret does not exist; run scripts/ipa-store/set-apple-key.sh first" >&2; exit 1; }

# The files go to the API server through a pipe only. A merge patch adds
# or replaces the two keys and keeps the others.
python3 -I -c '
import base64, json, sys
pem, key = sys.argv[1:]
data = {n: base64.b64encode(open(p, "rb").read()).decode() for n, p in (("mdm-push.pem", pem), ("mdm-push.key", key))}
json.dump({"data": data}, sys.stdout)' "$pem" "$key" \
  | kubectl -n "$ns" patch secret "$secret" --type merge --patch-file /dev/stdin >/dev/null
echo "Secret $ns/$secret updated ($(openssl x509 -in "$pem" -noout -enddate))."

kubectl -n "$ns" rollout restart deploy/ipa-store-backend >/dev/null 2>&1 \
  && echo "Backend restarted." || echo "No backend yet; it reads the files when it starts."
