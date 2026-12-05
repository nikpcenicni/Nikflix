"""Copy a GHCR image (linux/amd64) to Harbor with its VOLUME entries removed.

The layers are copied unchanged; only the image config loses
config.Volumes, so the image gets a new digest. Needed for images such as
Tracearr's "supervised" build: on the Talos nodes, containerd lays an
empty volume over every image VOLUME path, even over an explicit PVC
mount (see argocd/dev/values/tracearr-values.yaml).

Usage (Harbor admin password from the cluster, never printed):
  HP=$(kubectl -n harbor get secret harbor-secrets \
         -o jsonpath='{.data.HARBOR_ADMIN_PASSWORD}' | base64 -d) \
  python3 scripts/registry/strip_volumes.py \
      connorgallopo/tracearr supervised-3.3.0 library/tracearr supervised-3.3.0-novolumes

Prints the pushed reference with its digest: pin that in the values file.
"""
import json, os, hashlib, base64, urllib.request, urllib.parse, http.client, ssl, sys
if len(sys.argv) != 5:
    sys.exit(__doc__)
SRC_REPO, SRC_REF, DST_REPO, DST_TAG = sys.argv[1:5]
DST_HOST="registry.lab.pcenicni.dev"
ACCEPT="application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json, application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json"
def get(url, headers):
    return urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=120)
gtok=json.load(get(f"https://ghcr.io/token?scope=repository:{SRC_REPO}:pull",{}))["token"]
gh={"Authorization":"Bearer "+gtok,"Accept":ACCEPT}
r=get(f"https://ghcr.io/v2/{SRC_REPO}/manifests/{SRC_REF}",gh); mt=r.headers["Content-Type"]; m=json.load(r)
if "manifests" in m:
    d=[x for x in m["manifests"] if x.get("platform",{}).get("architecture")=="amd64" and x["platform"].get("os")=="linux"][0]
    r=get(f"https://ghcr.io/v2/{SRC_REPO}/manifests/{d['digest']}",gh); mt=r.headers["Content-Type"]; m=json.load(r)
    print("index -> amd64 manifest", d["digest"][:19])
cfg=json.load(get(f"https://ghcr.io/v2/{SRC_REPO}/blobs/{m['config']['digest']}",gh))
print("volumes in source config:", sorted((cfg.get("config",{}).get("Volumes") or {}).keys()))
cfg["config"].pop("Volumes",None)
cfgb=json.dumps(cfg,separators=(",",":")).encode(); cfgd="sha256:"+hashlib.sha256(cfgb).hexdigest()
# Harbor token (admin basic auth)
basic=base64.b64encode(f"admin:{os.environ['HP']}".encode()).decode()
htok=json.load(get(f"https://{DST_HOST}/service/token?service=harbor-registry&scope=repository:{DST_REPO}:pull,push",{"Authorization":"Basic "+basic}))["token"]
H={"Authorization":"Bearer "+htok}
ctx=ssl.create_default_context()
def harbor(method, path, body=None, headers=None, length=None):
    c=http.client.HTTPSConnection(DST_HOST, context=ctx, timeout=600)
    h=dict(H); h.update(headers or {})
    if length is not None: h["Content-Length"]=str(length)
    c.request(method, path, body=body, headers=h); resp=c.getresponse(); data=resp.read(); return resp, data
def exists(dg):
    resp,_=harbor("HEAD", f"/v2/{DST_REPO}/blobs/{dg}"); return resp.status==200
def upload(dg, size, body):
    resp,data=harbor("POST", f"/v2/{DST_REPO}/blobs/uploads/", length=0)
    assert resp.status==202,(resp.status,data[:200])
    loc=resp.getheader("Location"); u=urllib.parse.urlparse(loc); q=u.query+("&" if u.query else "")+"digest="+urllib.parse.quote(dg)
    resp,data=harbor("PUT", f"{u.path}?{q}", body=body, headers={"Content-Type":"application/octet-stream"}, length=size)
    assert resp.status==201,(resp.status,data[:300])
total=0
for l in m["layers"]:
    if exists(l["digest"]): print("layer present", l["digest"][7:19]); continue
    src=get(f"https://ghcr.io/v2/{SRC_REPO}/blobs/{l['digest']}",{"Authorization":"Bearer "+gtok})
    upload(l["digest"], l["size"], src); total+=l["size"]; print(f"layer copied {l['digest'][7:19]} {l['size']/1e6:.1f} MB")
if not exists(cfgd): upload(cfgd, len(cfgb), cfgb)
m["config"]["digest"]=cfgd; m["config"]["size"]=len(cfgb)
mb=json.dumps(m,separators=(",",":")).encode(); md="sha256:"+hashlib.sha256(mb).hexdigest()
resp,data=harbor("PUT", f"/v2/{DST_REPO}/manifests/{DST_TAG}", body=mb, headers={"Content-Type":mt}, length=len(mb))
assert resp.status==201,(resp.status,data[:300])
print(f"pushed {DST_HOST}/{DST_REPO}:{DST_TAG}@{md}  ({total/1e6:.0f} MB uploaded)")
