"""Copy authentik accounts, family groups and apps into Helpdesk's pickers.

Runs every 15 minutes (cronjob.yaml) with Frappe's own Python, inside the
Helpdesk image, against the Helpdesk site. It reads authentik with the
read-only helpdesk-directory token and rewrites three Helpdesk lists:

  NF Account       one row per person: internal, active, not a superuser.
                   Named by display name, which is all that requesters see.
                   Username, email and family groups are permlevel 1:
                   agents only.
  NF Family Group  one row per authentik group named "Family - <name>".
                   Contact (from the group attribute `contact`, a username)
                   and members are permlevel 1: agents only.
  NF App           one row per authentik group with the attribute
                   `self_service_app` (the app's name, for example
                   "Jellyfin"); the group's members may use the app. The
                   attribute `self_service_description` is shown to
                   requesters. The group name is permlevel 1: agents only.
                   Used by the "Access to an app" request.

authentik is the source of truth: rows that are gone from authentik are
deleted here. The doctypes come from scripts/helpdesk/request_templates.py;
this script only fills them. See docs/services/help-desk-requests.md.
"""

import json
import os
import sys
import urllib.parse
import urllib.request

BENCH = "/home/frappe/frappe-bench"
FAMILY_PREFIX = "Family - "
APP_ATTRIBUTE = "self_service_app"

AK_URL = os.environ["AUTHENTIK_URL"].rstrip("/")
AK_TOKEN = os.environ["AUTHENTIK_TOKEN"]
SITE = os.environ["FRAPPE_SITE"]


def ak_get_all(path, params):
    """All pages of an authentik list endpoint."""
    page, results = 1, []
    while page:
        query = urllib.parse.urlencode({**params, "page": page, "page_size": 200})
        req = urllib.request.Request(
            f"{AK_URL}/api/v3/{path}?{query}",
            headers={"Authorization": f"Bearer {AK_TOKEN}", "Accept": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = json.load(resp)
        results.extend(body["results"])
        page = body["pagination"]["next"] or 0
    return results


def unique_names(users):
    """Display name per user uid. A repeated name gets " (2)", " (3)" in uid
    order, so a name stays the same from one run to the next."""
    by_name = {}
    for u in sorted(users, key=lambda u: u["uid"]):
        base = (u["name"] or u["username"]).strip()
        by_name.setdefault(base, []).append(u["uid"])
    names = {}
    for base, uids in by_name.items():
        for i, uid in enumerate(uids):
            names[uid] = base if i == 0 else f"{base} ({i + 1})"
    return names


def main():
    users = ak_get_all(
        "core/users/",
        {"type": "internal", "is_active": "true", "is_superuser": "false"},
    )
    all_groups = ak_get_all("core/groups/", {"include_users": "false"})
    groups = [g for g in all_groups if g["name"].startswith(FAMILY_PREFIX)]
    apps = {}
    for g in all_groups:
        attrs = g.get("attributes") or {}
        app = str(attrs.get(APP_ATTRIBUTE) or "").strip()
        if app and not g.get("is_superuser"):
            apps[app] = {"app_name": app, "group_name": g["name"],
                         "description": str(attrs.get("self_service_description") or "")}
    names = unique_names(users)
    by_username = {u["username"]: u for u in users}
    family_names = {g["name"] for g in groups}

    os.chdir(f"{BENCH}/sites")
    import frappe

    frappe.init(site=SITE, sites_path=".")
    frappe.connect()
    try:
        stats = sync(frappe, users, groups, names, by_username, family_names)
        stats["apps"] = sync_apps(frappe, apps)
        frappe.db.commit()
    finally:
        frappe.destroy()
    print("HDDIRECTORY:" + json.dumps(stats))


def upsert(frappe, doctype, name, values):
    if frappe.db.exists(doctype, name):
        doc = frappe.get_doc(doctype, name)
        if all(doc.get(k) == v for k, v in values.items()):
            return 0
        doc.update(values)
        doc.save(ignore_permissions=True)
    else:
        frappe.get_doc({"doctype": doctype, **values}).insert(ignore_permissions=True)
    return 1


def prune(frappe, doctype, keep):
    removed = 0
    for name in frappe.get_all(doctype, pluck="name"):
        if name not in keep:
            # force: tickets keep the old name as text; the link check would
            # otherwise block deleting a row a ticket points at.
            frappe.delete_doc(doctype, name, ignore_permissions=True, force=True)
            removed += 1
    return removed


def sync(frappe, users, groups, names, by_username, family_names):
    changed = 0
    for u in users:
        fams = sorted(g["name"] for g in u.get("groups_obj") or [] if g["name"] in family_names)
        values = {
            "full_name": names[u["uid"]],
            "ak_uid": u["uid"],
            "username": u["username"],
            "email": u["email"] or "",
            "family_groups": "\n".join(fams),
        }
        existing = frappe.db.get_value("NF Account", {"ak_uid": u["uid"]}, "name")
        if existing and existing != values["full_name"]:
            # display name changed: the name is the key, so replace the row
            frappe.delete_doc("NF Account", existing, ignore_permissions=True, force=True)
        changed += upsert(frappe, "NF Account", values["full_name"], values)
    removed = prune(frappe, "NF Account", set(names.values()))

    members = {g: [] for g in family_names}
    for u in users:
        for g in u.get("groups_obj") or []:
            if g["name"] in members:
                members[g["name"]].append(f"{names[u['uid']]} <{u['email'] or u['username']}>")
    for g in groups:
        contact = by_username.get((g.get("attributes") or {}).get("contact") or "")
        changed += upsert(frappe, "NF Family Group", g["name"], {
            "group_name": g["name"],
            "contact": names[contact["uid"]] if contact else None,
            "members": "\n".join(sorted(members[g["name"]])),
        })
    removed += prune(frappe, "NF Family Group", family_names)

    return {"accounts": len(users), "family_groups": len(groups),
            "changed": changed, "removed": removed}


def sync_apps(frappe, apps):
    """NF App rows: one per authentik group marked with APP_ATTRIBUTE."""
    if not frappe.db.exists("DocType", "NF App"):
        return 0  # scripts/helpdesk/request_templates.py has not run yet
    for name, values in apps.items():
        upsert(frappe, "NF App", name, values)
    prune(frappe, "NF App", set(apps))
    return len(apps)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # one clear line in the Job log, then fail the Job
        print(f"HDDIRECTORY-ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise
