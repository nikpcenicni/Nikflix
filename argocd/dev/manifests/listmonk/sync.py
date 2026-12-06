"""Copy authentik accounts and family groups into listmonk lists.

Runs every 15 minutes (cronjob.yaml). It reads authentik with the read-only
listmonk-directory token and keeps these listmonk lists in step:

  Everyone          every authentik account: internal, active, not a
                    superuser, with an email address.
  Family - <name>   one list per authentik group named "Family - <name>",
                    with the group's members.

The sync manages only lists tagged "authentik" and subscribers that have
the attribute `authentik_uid`. Lists and subscribers made by hand in
listmonk are left alone.

The person's own choice always wins over authentik:
  - The sync adds a subscriber to a list only if they have no subscription
    to that list yet. If they unsubscribed from it, they stay unsubscribed.
  - A blocklisted subscriber ("unsubscribe from all") is never changed.

When a person leaves a family group, the sync removes that subscription.
When an account is gone from authentik (or disabled), the sync deletes the
subscriber. A family group that is gone deletes its list.
"""

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

FAMILY_PREFIX = "Family - "
EVERYONE = "Everyone"
TAG = "authentik"

AK_URL = os.environ["AUTHENTIK_URL"].rstrip("/")
AK_TOKEN = os.environ["AUTHENTIK_TOKEN"]
LM_URL = os.environ["LISTMONK_URL"].rstrip("/")
LM_AUTH = f"token {os.environ['LISTMONK_API_USER']}:{os.environ['LISTMONK_API_TOKEN']}"


def http(method, url, headers, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        **headers, "Accept": "application/json",
        **({"Content-Type": "application/json"} if data else {}),
    })
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")[:300]
        raise RuntimeError(f"{method} {url} -> {exc.code}: {detail}") from None
    return json.loads(raw) if raw else None


def ak_get_all(path, params):
    """All pages of an authentik list endpoint."""
    page, results = 1, []
    while page:
        query = urllib.parse.urlencode({**params, "page": page, "page_size": 200})
        body = http("GET", f"{AK_URL}/api/v3/{path}?{query}",
                    {"Authorization": f"Bearer {AK_TOKEN}"})
        results.extend(body["results"])
        page = body["pagination"]["next"] or 0
    return results


def lm(method, path, body=None):
    return http(method, f"{LM_URL}/api/{path}", {"Authorization": LM_AUTH}, body)


def lm_all(path):
    return lm("GET", f"{path}?per_page=all")["data"]["results"]


def desired_state():
    """{authentik uid: {email, name, username, lists: set of list names}}."""
    users = ak_get_all(
        "core/users/",
        {"type": "internal", "is_active": "true", "is_superuser": "false"},
    )
    groups = [g["name"] for g in ak_get_all("core/groups/", {"include_users": "false"})
              if g["name"].startswith(FAMILY_PREFIX)]
    people = {}
    for u in users:
        email = (u.get("email") or "").strip().lower()
        if not email:
            continue
        fams = {g["name"] for g in u.get("groups_obj") or []
                if g["name"].startswith(FAMILY_PREFIX)}
        people[u["uid"]] = {
            "email": email,
            "name": (u.get("name") or u["username"]).strip(),
            "username": u["username"],
            "lists": {EVERYONE} | fams,
        }
    return people, {EVERYONE, *groups}


def sync_lists(wanted):
    """Create missing managed lists, delete managed lists that are gone.
    Returns {name: id} of the managed lists."""
    stats = {"lists_created": 0, "lists_deleted": 0}
    managed = {}
    for lst in lm_all("lists"):
        if TAG not in (lst.get("tags") or []):
            continue
        if lst["name"] in wanted:
            managed[lst["name"]] = lst["id"]
        else:
            lm("DELETE", f"lists/{lst['id']}")
            stats["lists_deleted"] += 1
    for name in sorted(wanted - set(managed)):
        desc = ("Every Nikflix account (synced from authentik)." if name == EVERYONE
                else f"Members of the authentik group {name} (synced).")
        created = lm("POST", "lists", {
            "name": name, "type": "private", "optin": "single",
            "tags": [TAG], "description": desc,
        })
        managed[name] = created["data"]["id"]
        stats["lists_created"] += 1
    return managed, stats


def sync_subscribers(people, list_ids):
    managed_ids = set(list_ids.values())
    stats = {"subscribers": len(people), "created": 0, "updated": 0,
             "subscribed": 0, "unsubscribed_removed": 0, "deleted": 0}
    subs = lm_all("subscribers")
    by_uid = {}
    by_email = {}
    for s in subs:
        uid = (s.get("attribs") or {}).get("authentik_uid")
        if uid:
            by_uid[uid] = s
        by_email[s["email"].lower()] = s

    for uid, p in people.items():
        want = {list_ids[n] for n in p["lists"] if n in list_ids}
        sub = by_uid.get(uid) or by_email.get(p["email"])
        other = (sub or {}).get("attribs", {}).get("authentik_uid")
        if other and other != uid:
            # Two authentik accounts with one email address: keep the first.
            print(f"LISTMONKSYNC-SKIP: {p['username']} shares an email address "
                  "with another account", file=sys.stderr)
            continue
        attribs = {"authentik_uid": uid, "username": p["username"]}
        if sub is None:
            lm("POST", "subscribers", {
                "email": p["email"], "name": p["name"], "status": "enabled",
                "lists": sorted(want), "attribs": attribs,
                "preconfirm_subscriptions": True,
            })
            stats["created"] += 1
            continue
        if sub["status"] == "blocklisted":
            continue
        have = {lst["id"] for lst in sub.get("lists") or []}
        merged_attribs = {**(sub.get("attribs") or {}), **attribs}
        if (sub["email"].lower() != p["email"] or sub["name"] != p["name"]
                or merged_attribs != (sub.get("attribs") or {})):
            # Pass the current lists: this update keeps subscription
            # statuses (an unsubscribed list stays unsubscribed).
            lm("PUT", f"subscribers/{sub['id']}", {
                "email": p["email"], "name": p["name"], "status": sub["status"],
                "lists": sorted(have), "attribs": merged_attribs,
            })
            stats["updated"] += 1
        add = sorted(want - have)
        if add:
            lm("PUT", "subscribers/lists", {
                "ids": [sub["id"]], "action": "add",
                "target_list_ids": add, "status": "confirmed",
            })
            stats["subscribed"] += len(add)
        # Left a family group: remove that subscription. Only managed
        # lists; "Everyone" is always in `want`.
        drop = sorted((have & managed_ids) - want)
        if drop:
            lm("PUT", "subscribers/lists", {
                "ids": [sub["id"]], "action": "remove", "target_list_ids": drop,
            })
            stats["unsubscribed_removed"] += len(drop)

    # Accounts gone from authentik (or disabled, or made superuser).
    for uid, sub in by_uid.items():
        if uid not in people:
            lm("DELETE", f"subscribers/{sub['id']}")
            stats["deleted"] += 1
    return stats


def main():
    people, wanted_lists = desired_state()
    list_ids, stats = sync_lists(wanted_lists)
    stats.update(sync_subscribers(people, list_ids))
    print("LISTMONKSYNC:" + json.dumps(stats))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # one clear line in the Job log, then fail the Job
        print(f"LISTMONKSYNC-ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise
