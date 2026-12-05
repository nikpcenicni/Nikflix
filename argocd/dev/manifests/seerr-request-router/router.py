"""Seerr request router.

Seerr sends every request to its default Sonarr/Radarr server; its own
override rules can change a request's profile, root folder and tags, but
not its server. This script fills that gap: for each *pending* request it
looks up the title on TMDB (through Seerr), finds the first rule in
rules.json that matches, and moves the request to that rule's server, with
the server's default profile and root folder. The request stays pending -
approving it is unchanged and sends it to the new server.

A rule matches when its mediaType matches and any one of its "any" entries
matches. An entry matches when all of its keys match:
  keywords          TMDB keyword ids, any of them (210024 = "anime")
  genres            TMDB genre ids, any of them (16 = Animation)
  originalLanguage  ISO 639-1 codes, any of them

A rule whose server is not in Seerr's settings is skipped. Requests already
on the rule's server are left alone. Set DRY_RUN=true to only log.
"""
import json
import os
import sys
import urllib.error
import urllib.request

URL = os.environ.get("SEERR_URL", "http://seerr.media.svc.cluster.local:5055").rstrip("/")
KEY = os.environ["SEERR_API_KEY"]
RULES_FILE = os.environ.get("RULES_FILE", "/etc/router/rules.json")
DRY_RUN = os.environ.get("DRY_RUN", "false").lower() == "true"


def api(path, method="GET", body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(URL + "/api/v1" + path, data=data, method=method,
                                 headers={"X-Api-Key": KEY, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
    return json.loads(raw) if raw else None


def pending_requests():
    out, skip = [], 0
    while True:
        page = api(f"/request?take=100&skip={skip}&filter=pending")
        out += page["results"]
        skip += 100
        if skip >= page["pageInfo"]["results"]:
            return out


def entry_matches(entry, details):
    if "keywords" in entry:
        ids = {k["id"] for k in details.get("keywords") or []}
        if not ids & set(entry["keywords"]):
            return False
    if "genres" in entry:
        ids = {g["id"] for g in details.get("genres") or []}
        if not ids & set(entry["genres"]):
            return False
    if "originalLanguage" in entry and details.get("originalLanguage") not in entry["originalLanguage"]:
        return False
    return True


def main():
    rules = json.load(open(RULES_FILE))
    servers = {"tv": api("/settings/sonarr"), "movie": api("/settings/radarr")}
    moved = errors = 0
    requests = pending_requests()
    for req in requests:
        kind = req["type"]
        rules_for_kind = [r for r in rules if r["mediaType"] == kind]
        if not rules_for_kind:
            continue
        details = api(f"/{kind}/{req['media']['tmdbId']}")
        title = details.get("title") or details.get("name")
        rule = next((r for r in rules_for_kind if any(entry_matches(e, details) for e in r["any"])), None)
        if not rule:
            continue
        server = next((s for s in servers[kind] if s["name"] == rule["server"]), None)
        if server is None:
            print(f"request {req['id']} ({title}): rule '{rule['name']}' matched, but Seerr has no server '{rule['server']}' - left as is")
            continue
        if req.get("serverId") == server["id"]:
            continue
        body = {
            "mediaType": kind,
            "serverId": server["id"],
            "profileId": server["activeProfileId"],
            "rootFolder": server["activeDirectory"],
            "tags": server.get("tags") or [],
            "userId": req["requestedBy"]["id"],
        }
        if kind == "tv":
            body["seasons"] = [s["seasonNumber"] for s in req.get("seasons") or []]
            if server.get("activeLanguageProfileId"):
                body["languageProfileId"] = server["activeLanguageProfileId"]
        print(f"request {req['id']} ({title}): rule '{rule['name']}' -> {server['name']}" + (" [dry run]" if DRY_RUN else ""))
        if DRY_RUN:
            continue
        try:
            api(f"/request/{req['id']}", "PUT", body)
            moved += 1
        except urllib.error.HTTPError as e:
            errors += 1
            print(f"  failed: {e.code} {e.read().decode()[:300]}")
    print(f"pending requests: {len(requests)}, moved: {moved}, errors: {errors}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
