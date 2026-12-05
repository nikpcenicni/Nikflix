"""Export users and groups from an authentik instance (run inside it with `ak shell`).

Prints one line, `AKEXPORT:<json>`, with every group (name, superuser flag,
attributes, parents) and every internal/external user (profile, password
hash, password change date, group names, confirmed TOTP devices). Read-only.

The output holds password hashes and TOTP secrets: keep it in a file only
you can read, and delete it after the import.

Usage (legacy authentik in Docker; see docs/operations/authentik-user-migration.md):
    sudo docker exec -i authentik-worker-1 ak shell < legacy_export.py \
        | sed -n 's/^AKEXPORT://p' > ak-export.json

Works with authentik versions that keep the hash on the user (2026.8) - the
`password` attribute also works on 2026.11, where it is a read-only property.
"""
import json
from authentik.core.models import User, Group
from authentik.stages.authenticator_totp.models import TOTPDevice
def ugroups(u):
    rel = getattr(u, "ak_groups", None) or getattr(u, "groups")
    return [g.name for g in rel.all()]
def gparents(g):
    if hasattr(g, "parents"): return [p.name for p in g.parents.all()]
    return [g.parent.name] if getattr(g, "parent", None) else []
out = {"groups": [{"name": g.name, "is_superuser": g.is_superuser, "attributes": g.attributes, "parents": gparents(g)} for g in Group.objects.all()], "users": []}
for u in User.objects.filter(type__in=["internal", "external"]).exclude(username="AnonymousUser"):
    out["users"].append({
        "username": u.username, "name": u.name, "email": u.email, "is_active": u.is_active,
        "type": u.type, "path": u.path, "attributes": u.attributes, "password": u.password,
        "password_change_date": u.password_change_date.isoformat() if u.password_change_date else None,
        "date_joined": u.date_joined.isoformat(), "last_login": u.last_login.isoformat() if u.last_login else None,
        "groups": ugroups(u),
        "totp": [{"name": d.name, "key": d.key, "digits": d.digits, "step": d.step} for d in TOTPDevice.objects.filter(user=u, confirmed=True)],
    })
print("AKEXPORT:" + json.dumps(out))
