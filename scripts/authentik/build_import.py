#!/usr/bin/env python3
"""Build the `ak shell` import script for the new authentik from an export.

    python3 scripts/authentik/build_import.py ak-export.json --dry-run > import.py
    kubectl -n authentik exec -i deploy/authentik-worker -- ak shell < import.py \
        | sed -n 's/^IMP: //p'

The export is embedded in the output script (base64), because `ak shell`
reads its program from stdin and the pod has no copy of the file. The
output therefore holds password hashes: keep it private and delete it.

Rules (the choices made on 2026-12-05):
  --skip USER          leave these usernames out (repeatable)
  shared emails        only the account with the most recent login is kept
  existing usernames   left alone (safe to re-run)
  existing groups      kept as they are; only memberships are added
Passwords: in authentik 2026.11 the hash lives on a PasswordDevice
(authentik.stages.password.models), so the script stores it with
PasswordDevice._store(user, hash). Everything runs in one transaction.
"""
import argparse, base64, pathlib, sys

TEMPLATE = r'''
import json, base64
from datetime import datetime
from django.db import transaction
from authentik.core.models import User, Group
from authentik.stages.password.models import PasswordDevice
DRY = __DRY__
SKIP = set(__SKIP__)
data = json.loads(base64.b64decode("__DATA__"))
users = [u for u in data["users"] if u["username"] not in SKIP]
best = {}
for u in users:
    e = (u["email"] or "").lower() or ("__noemail__" + u["username"])
    if e not in best or (u["last_login"] or "") > (best[e]["last_login"] or ""):
        best[e] = u
keep = list(best.values())
dropped = sorted(u["username"] for u in users if u not in keep)
log = lambda *a: print("IMP:", *a)
log("users in export:", len(data["users"]), "| skipped:", sorted(SKIP), "| dropped as duplicate email:", dropped, "| to import:", len(keep))
existing_users = set(User.objects.values_list("username", flat=True))
existing_groups = {g.name: g for g in Group.objects.all()}
with transaction.atomic():
    gmap = dict(existing_groups)
    new_groups = [g["name"] for g in data["groups"] if g["name"] not in gmap]
    log("groups already present:", sorted(g["name"] for g in data["groups"] if g["name"] in existing_groups))
    log("groups to create:", len(new_groups))
    if not DRY:
        for g in data["groups"]:
            if g["name"] in new_groups:
                gmap[g["name"]] = Group.objects.create(name=g["name"], is_superuser=g["is_superuser"], attributes=g["attributes"])
        for g in data["groups"]:
            if g["name"] in new_groups and g["parents"]:
                gmap[g["name"]].parents.set([gmap[p] for p in g["parents"] if p in gmap])
    created = skipped = 0
    supers = []
    for u in keep:
        if u["username"] in existing_users:
            skipped += 1
            continue
        if any(g["is_superuser"] for g in data["groups"] if g["name"] in u["groups"]):
            supers.append(u["username"])
        created += 1
        if DRY:
            continue
        nu = User(username=u["username"], name=u["name"], email=u["email"], is_active=u["is_active"],
                  type=u["type"], path=u["path"], attributes=u["attributes"])
        nu.date_joined = datetime.fromisoformat(u["date_joined"])
        nu.save()
        if u["password"] and not u["password"].startswith("!"):
            PasswordDevice._store(nu, u["password"])
            if u["password_change_date"]:
                PasswordDevice.objects.filter(user=nu).update(password_change_date=datetime.fromisoformat(u["password_change_date"]))
        nu.groups.set([gmap[n] for n in u["groups"] if n in gmap])
    log("users to create:" if DRY else "users created:", created, "| already existed:", skipped, "| superusers:", supers)
'''

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("export")
    ap.add_argument("--skip", action="append", default=[])
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    data = base64.b64encode(pathlib.Path(a.export).read_bytes()).decode()
    sys.stdout.write(TEMPLATE.replace("__DRY__", str(a.dry_run)).replace("__SKIP__", repr(a.skip)).replace("__DATA__", data))

if __name__ == "__main__":
    main()
