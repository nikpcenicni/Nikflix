"""Recreate the lab sender applications in Gotify and print their tokens.

Gotify 3 shows an application's token only when the application is
created, so this deletes each lab application (owned by the built-in admin
`lab`) and creates it again. Every sender that uses the old tokens stops
working until it gets the new ones: run this only when setting Gotify up,
or after losing the tokens. Then put the tokens into the SopsSecrets and
the apps (see docs/tutorials/notifications.md, "Lab sender tokens").

Runs in the gotify-bridge pod (Python, reaches Gotify). The lab password
comes on the first line of stdin; prints one JSON object {name: token}.
"""
import base64
import json
import sys
import urllib.request

NAMES = ["Grafana", "ArgoCD", "authentik", "Media", "Subtitles", "Requests",
         "Proxmox", "Approvals", "Announcements"]
G = "http://gotify.gotify.svc.cluster.local"
pw = sys.stdin.readline().strip()
AUTH = {"Authorization": "Basic " + base64.b64encode(f"lab:{pw}".encode()).decode(),
        "Content-Type": "application/json"}


def call(method, path, body=None):
    req = urllib.request.Request(G + path, method=method, headers=AUTH,
                                 data=json.dumps(body).encode() if body is not None else None)
    with urllib.request.urlopen(req) as r:
        raw = r.read()
        return json.loads(raw) if raw.strip() else None


apps = call("GET", "/application")
tokens = {}
for name in NAMES:
    for a in apps:
        if a["name"] == name:
            call("DELETE", f"/application/{a['id']}")
    created = call("POST", "/application", {"name": name, "description": f"Lab sender: {name}"})
    tokens[name] = created["token"]
print(json.dumps(tokens))
