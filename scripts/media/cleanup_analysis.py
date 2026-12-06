#!/usr/bin/env python3
"""Find media that nobody watches: candidates for cleanup. Read-only.

Collects, from the dev cluster (KUBECONFIG=development/talos/kubeconfig):
  - Tracearr (media/tracearr pod, its own PostgreSQL): the library with file
    sizes, the date Tracearr first saw each item, and every playback session.
  - Jellyfin (URL and API token from Tracearr's `servers` table, held in
    memory only): every user's played movies and episodes, with the last
    played date. This history is longer than Tracearr's.
  - Radarr and Sonarr (and the anime instances): series status, monitored,
    quality. Their API keys are read inside their own pods.
  - Seerr: who requested what, and when.

Writes to --out (default: a new folder under the system temp directory,
never the repository - the files name users):
  candidates.csv  one row per candidate title and category
  summary.json    the figures (TB and counts per category, library split)

Changes nothing anywhere. See .claude/skills/media-cleanup-analysis/SKILL.md
and docs/services/media-stack.md.

  python3 scripts/media/cleanup_analysis.py [--stale-days 180] [--out DIR]
"""
import argparse, collections, csv, io, json, os, re, subprocess, sys, tempfile, urllib.request
from datetime import datetime, timedelta, timezone

NS = "media"


def sh(args, stdin=None):
    r = subprocess.run(args, input=stdin, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"command failed: {' '.join(args[:6])} ...\n{r.stderr[-800:]}")
    return r.stdout


def pod(instance):
    out = sh(["kubectl", "-n", NS, "get", "pod", "-l", f"app.kubernetes.io/instance={instance}",
              "--field-selector=status.phase=Running", "-o", "name"]).split()
    return out[0] if out else None


def tracearr_sql(p, sql, csv_out=True):
    q = f"copy ({sql}) to stdout with (format csv, header)" if csv_out else sql
    return sh(["kubectl", "-n", NS, "exec", "-i", p, "--", "sh", "-c", 'psql "$DATABASE_URL" -X -q -At -f -'], stdin=q + ";\n")


def rows(text):
    return list(csv.DictReader(io.StringIO(text)))


def arr(instance, port, endpoint):
    p = pod(instance)
    if not p:
        return []
    out = sh(["kubectl", "-n", NS, "exec", p, "--", "sh", "-c",
              f"K=$(grep -o '<ApiKey>[^<]*' /config/config.xml | cut -d'>' -f2); "
              f"curl -s -H \"X-Api-Key: $K\" http://localhost:{port}/api/v3/{endpoint}"])
    return json.loads(out or "[]")


def seerr_requests():
    p = pod("seerr")
    if not p:
        return []
    out = sh(["kubectl", "-n", NS, "exec", p, "--", "sh", "-c",
              'K=$(sed -n "s/.*\\"apiKey\\": *\\"\\([^\\"]*\\)\\".*/\\1/p" /app/config/settings.json | head -1); '
              'for s in 0 1000 2000 3000 4000; do wget -qO- --header "X-Api-Key: $K" '
              '"http://localhost:5055/api/v1/request?take=1000&skip=$s&filter=all"; echo; done'])
    res = []
    for line in out.splitlines():
        if line.strip():
            res += json.loads(line).get("results", [])
    return res


def jellyfin_played(url, token):
    def get(path):
        req = urllib.request.Request(url.rstrip("/") + path, headers={"X-Emby-Token": token})
        return json.load(urllib.request.urlopen(req, timeout=120))
    out = []
    for u in get("/Users"):
        start = 0
        while True:
            d = get(f"/Users/{u['Id']}/Items?Recursive=true&IncludeItemTypes=Movie,Episode&Filters=IsPlayed"
                    f"&Fields=ProviderIds&EnableImages=false&StartIndex={start}&Limit=2000")
            for it in d["Items"]:
                last = (it.get("UserData") or {}).get("LastPlayedDate")
                key = it["Id"] if it["Type"] == "Movie" else it.get("SeriesId")
                if last and key:
                    out.append((key.replace("-", ""), last, "jf-" + u["Id"][:8]))
            start += len(d["Items"])
            if not d["Items"] or start >= d["TotalRecordCount"]:
                break
    return out


def dt(s):
    if not s:
        return None
    s = s.replace("Z", "+00:00")
    if re.search(r"[+-]\d\d$", s):
        s += ":00"
    s = re.sub(r"\.(\d{6})\d+", r".\1", s)
    return datetime.fromisoformat(s)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--stale-days", type=int, default=180, help="last play older than this = stale (default 180)")
    ap.add_argument("--request-days", type=int, default=60, help="requested this long ago and never played (default 60)")
    ap.add_argument("--min-play-minutes", type=int, default=10, help="a Tracearr session counts from this length (default 10)")
    ap.add_argument("--big-gb", type=float, default=30, help="large-movie threshold in GB (default 30)")
    ap.add_argument("--out", help="output folder (default: new temp folder)")
    a = ap.parse_args()
    if not os.environ.get("KUBECONFIG"):
        sys.exit("Set KUBECONFIG=development/talos/kubeconfig first.")
    now = datetime.now(timezone.utc)
    out = a.out or tempfile.mkdtemp(prefix=f"media-cleanup-{now:%Y-%m-%d}-")
    os.makedirs(out, exist_ok=True)

    tp = pod("tracearr") or sys.exit("no running Tracearr pod")
    print("Tracearr ...", file=sys.stderr)
    lib = "(select distinct library_id, name from libraries)"
    movies = rows(tracearr_sql(tp, f"select i.rating_key, i.title, i.year, i.tmdb_id, i.file_size, l.name lib, "
        f"coalesce(i.first_seen_at, i.created_at) first_seen, i.video_resolution from library_items i left join {lib} l "
        f"on l.library_id = i.library_id where i.removed_at is null and i.media_type = 'movie'"))
    series = rows(tracearr_sql(tp, f"select i.grandparent_rating_key k, max(i.grandparent_title) title, max(l.name) lib, "
        f"count(*) episodes, sum(i.file_size) size, min(split_part(i.file_path, '/Season', 1)) path, "
        f"min(coalesce(i.first_seen_at, i.created_at)) first_seen from library_items i left join {lib} l "
        f"on l.library_id = i.library_id where i.removed_at is null and i.media_type = 'episode' group by 1"))
    shows = {r["rating_key"]: r for r in rows(tracearr_sql(tp, "select rating_key, tvdb_id from library_items "
        "where media_type = 'show' and removed_at is null"))}
    sessions = rows(tracearr_sql(tp, "select s.rating_key, s.media_type, s.started_at, md5(s.server_user_id::text) uid, "
        "s.watched, s.duration_ms, coalesce(e.grandparent_rating_key, '') series_key from sessions s left join "
        "library_items e on e.rating_key = s.rating_key and e.media_type = 'episode'"))
    srv = tracearr_sql(tp, "select url || ' ' || token from servers where type = 'jellyfin' limit 1", csv_out=False).split()
    # Tracearr's first library scan: items first seen up to a week after it can be judged.
    first_scan = min(dt(m["first_seen"]) for m in movies + series)
    judge_until = first_scan + timedelta(days=7)
    hist_start = min((dt(s["started_at"]) for s in sessions), default=now)

    plays = collections.defaultdict(list)
    for s in sessions:
        if s["watched"] != "t" and int(s["duration_ms"] or 0) < a.min_play_minutes * 60000:
            continue
        key = s["rating_key"] if s["media_type"] == "movie" else s["series_key"]
        if key:
            plays[key].append((dt(s["started_at"]), s["uid"]))
    jf_rows = 0
    if len(srv) == 2:
        print("Jellyfin played history ...", file=sys.stderr)
        for key, last, uid in jellyfin_played(*srv):
            plays[key].append((dt(last), uid)); jf_rows += 1
    srv = None  # drop the token

    print("Radarr, Sonarr, Seerr ...", file=sys.stderr)
    radarr = {m["tmdbId"]: m for i in ("radarr", "radarr-anime") for m in arr(i, 7878, "movie")}
    sonarr = {s["tvdbId"]: s for i in ("sonarr", "sonarr-anime") for s in arr(i, 8989, "series")}
    req = {}
    for r in seerr_requests():
        m = r.get("media") or {}
        key = ("movie", m.get("tmdbId")) if r["type"] == "movie" else ("tv", m.get("tvdbId"))
        req.setdefault(key, []).append((dt(r["createdAt"]), (r.get("requestedBy") or {}).get("displayName") or "?"))

    items = []
    def add(kind, title, lib_, size, first_seen, key, req_key, extra, managed):
        ps = plays.get(key, [])
        rq = req.get(req_key, [])
        items.append(dict(kind=kind, title=title, library=lib_, size=size, first_seen=dt(first_seen), plays=len(ps),
                          users=len({u for _, u in ps}), last=max((w for w, _ in ps), default=None),
                          requested_by=", ".join(sorted({w for _, w in rq})), requested_at=min((t for t, _ in rq), default=None),
                          managed=managed, **extra))
    for m in movies:
        tmdb = int(m["tmdb_id"]) if m["tmdb_id"] else None
        add("Movie", f'{m["title"]} ({m["year"]})' if m["year"] else m["title"], m["lib"], int(m["file_size"] or 0),
            m["first_seen"], m["rating_key"], ("movie", tmdb), dict(status="", episodes="", resolution=m["video_resolution"] or ""),
            tmdb in radarr)
    for s in series:
        tv = shows.get(s["k"], {}).get("tvdb_id") or (re.search(r"\{tvdb-(\d+)\}", s["path"] or "") or [None, None])[1]
        tv = int(tv) if tv else None
        add("Series", s["title"], s["lib"], int(s["size"] or 0), s["first_seen"], s["k"], ("tv", tv),
            dict(status=sonarr.get(tv, {}).get("status", ""), episodes=s["episodes"], resolution=""), tv in sonarr)

    judge = [x for x in items if x["first_seen"] and x["first_seen"] <= judge_until]
    cats = {
        "Never played": [x for x in judge if x["plays"] == 0],
        f"Last played over {a.stale_days} days ago": [x for x in judge if x["last"] and now - x["last"] >= timedelta(days=a.stale_days)],
        "Requested, never played": [x for x in items if x["plays"] == 0 and x["requested_at"] and now - x["requested_at"] >= timedelta(days=a.request_days)],
        f"Large movie ({a.big_gb:g} GB+), 0-1 plays": [x for x in judge if x["kind"] == "Movie" and x["size"] >= a.big_gb * 1e9 and x["plays"] <= 1],
    }
    tb = lambda xs: round(sum(x["size"] for x in xs) / 1e12, 2)
    recent = [x for x in judge if x["last"] and now - x["last"] < timedelta(days=a.stale_days)]
    too_new = [x for x in items if x not in judge]
    summary = {
        "generated": now.date().isoformat(), "stale_days": a.stale_days,
        "history": {"tracearr_sessions_from": hist_start.date().isoformat(), "jellyfin_played_rows": jf_rows,
                    "tracearr_first_scan": first_scan.date().isoformat()},
        "library": {"titles": len(items), "tb": tb(items)},
        "split_tb": {"played recently": tb(recent), f"last played over {a.stale_days} days ago": tb(cats[f"Last played over {a.stale_days} days ago"]),
                     "never played": tb(cats["Never played"]), "too new to judge": tb(too_new)},
        "categories": {k: {"titles": len(v), "tb": tb(v), "movies": sum(1 for x in v if x["kind"] == "Movie"),
                           "series": sum(1 for x in v if x["kind"] == "Series")} for k, v in cats.items()},
    }
    cols = ["category", "kind", "library", "title", "size_gb", "status", "episodes", "play_records", "users", "last_played",
            "requested_by", "requested_at", "resolution", "in_radarr_sonarr"]
    with open(os.path.join(out, "candidates.csv"), "w", newline="") as f:
        w = csv.writer(f); w.writerow(cols)
        for cat, xs in cats.items():
            for x in sorted(xs, key=lambda x: -x["size"]):
                w.writerow([cat, x["kind"], x["library"], x["title"], round(x["size"] / 1e9, 1), x["status"], x["episodes"],
                            x["plays"], x["users"], x["last"].date().isoformat() if x["last"] else "", x["requested_by"],
                            x["requested_at"].date().isoformat() if x["requested_at"] else "", x["resolution"],
                            "yes" if x["managed"] else "no"])
    json.dump(summary, open(os.path.join(out, "summary.json"), "w"), indent=1)
    print(json.dumps(summary, indent=1))
    print(f"\nWrote {out}/candidates.csv and summary.json", file=sys.stderr)


if __name__ == "__main__":
    main()
