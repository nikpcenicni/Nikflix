"""gotify-bridge: one Gotify for admins and users.

Gotify shows each user only the messages of applications that user owns,
and no one can create an application in someone else's account. This
service fills the gaps:

1. Setup page (PUBLIC_URL, https://notify.nikflix.ca/setup; Gotify has the
   rest of notify.nikflix.ca). The user signs in
   through Gotify's own OIDC flow for native apps (Gotify -> authentik).
   That gives a Gotify client token for the user, with their consent. With
   it, the bridge creates (or finds) the user's application "Nikflix", and
   for Gotify admins one application per stream group ("Lab: Media",
   "Lab: Infrastructure", ... - the `groups` in streams.json), and keeps
   only those applications' tokens. The temporary client is deleted again.

2. Forwarder. Lab senders (Grafana, ArgoCD, authentik, the media apps,
   Proxmox, n8n approvals) post to applications of the service user `lab`
   (Gotify's built-in admin). Every POLL_SECONDS the bridge reads lab's new
   messages, puts each one in a stream (streams.json: lab application plus
   an optional title pattern, for example Media + "downloaded" = "Downloads
   and imports") and sends it:
     - a "user" stream (Announcements): to every set-up user's "Nikflix"
       application;
     - an "admin" stream: to every set-up admin's application for the
       stream's group ("Lab: Media", ...), with "[<stream tag>]" before the
       title. Admins who set up before the groups existed get it in their
       old "Lab alerts" application until they sign in again.
   Each user chooses a level per stream on the setup page (off, silent,
   low, normal, urgent, the sender's priority); it sets the Gotify
   priority, which decides how the phone alerts.

3. API for n8n (API_PORT, not on the Ingress): POST /api/notify with
   {"username", "title", "message", "priority", "click", "stream"} sends a
   personal notification to that user's "Nikflix" application, at the level
   the user chose for that stream ("my-tickets", "my-requests").

Only the Python standard library. Data (application tokens, the last
forwarded message) is in an SQLite file on the data volume. See
docs/reference/architecture/notifications.md.
"""

import base64
import hashlib
import hmac
import html
import json
import logging
import os
import secrets
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ENV = os.environ
GOTIFY_URL = ENV["GOTIFY_URL"].rstrip("/")                  # in the cluster
GOTIFY_PUBLIC_URL = ENV["GOTIFY_PUBLIC_URL"].rstrip("/")    # what apps use
IGOTIFY_PUBLIC_URL = ENV.get("IGOTIFY_PUBLIC_URL", "").rstrip("/")
PUBLIC_URL = ENV["PUBLIC_URL"].rstrip("/")
# The page is served under this path (Gotify has the rest of the host).
BASE = urllib.parse.urlparse(PUBLIC_URL).path.rstrip("/")
LAB_USER = ENV.get("GOTIFY_LAB_USER", "lab")
LAB_PASSWORD = ENV["GOTIFY_LAB_PASSWORD"]
SESSION_KEY = ENV["SESSION_KEY"].encode()
API_TOKEN = ENV["BRIDGE_API_TOKEN"]
DB_PATH = ENV.get("DB_PATH", "/data/bridge.db")
POLL_SECONDS = float(ENV.get("POLL_SECONDS", "5"))
LAB_APPS = [a.strip() for a in ENV.get("LAB_APPS", "").split(",") if a.strip()]
ANNOUNCE_APP = ENV.get("ANNOUNCE_APP", "Announcements")
USER_APP = ENV.get("USER_APP", "Nikflix")
ADMIN_APP = ENV.get("ADMIN_APP", "Lab alerts")
STREAMS_PATH = ENV.get("STREAMS_PATH", "/app/streams.json")
SESSION_SECONDS = 3600
SETUP_CLIENT = "Nikflix setup"   # name of the temporary Gotify client of the setup sign-in

# Levels a user can choose per stream, and the Gotify priority each one
# sends with. Gotify apps alert by priority: 0 shows in the app without an
# alert, 1-3 without sound, 4-7 normally, 8+ as urgent. "sender" keeps the
# priority the sender gave.
LEVELS = {"off": None, "silent": 0, "low": 2, "normal": 5, "high": 8, "sender": "sender"}
LEVEL_LABELS = [("off", "Off"), ("silent", "Silent: in the app, no alert"), ("low", "Low: no sound"),
                ("normal", "Normal"), ("high", "Urgent"), ("sender", "Sender's priority")]


def load_streams(path):
    """streams.json -> (streams with compiled title regexes, {admin group: its Gotify application})."""
    import re
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    groups = {k: v for k, v in data.get("groups", {}).items() if not k.startswith("_")}
    streams = data["streams"]
    ids = set()
    for s in streams:
        if s["id"] in ids or s.get("default") not in LEVELS or s.get("who") not in ("user", "admin"):
            raise ValueError(f"streams.json: bad stream {s.get('id')}")
        if s["who"] == "admin" and s.get("group") not in groups:
            raise ValueError(f"streams.json: stream {s['id']}: group {s.get('group')!r} is not in groups")
        ids.add(s["id"])
        s["title_re"] = re.compile(s["title"], re.I) if s.get("title") else None
    return streams, groups


STREAMS, GROUPS = load_streams(STREAMS_PATH)
STREAM_BY_ID = {s["id"]: s for s in STREAMS}
# The admin's Gotify applications, one per group ("Lab: Media", ...).
GROUP_APPS = [g["app"] for g in GROUPS.values()]


def classify(app_name, title):
    """The first non-API stream matching a lab message (app, then optional title regex)."""
    for s in STREAMS:
        if s.get("api") or s.get("app") not in (app_name, "*"):
            continue
        if s["title_re"] is None or s["title_re"].search(title or ""):
            return s
    return None


def priority_for(stream, prefs, sent_priority):
    """The priority to send with for this user, or None if they turned the stream off."""
    level = (prefs or {}).get(stream["id"]) or stream["default"]
    value = LEVELS.get(level, LEVELS[stream["default"]])
    if value == "sender":
        return int(sent_priority if sent_priority is not None else 5)
    return value

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("gotify-bridge")
LAB_AUTH = "Basic " + base64.b64encode(f"{LAB_USER}:{LAB_PASSWORD}".encode()).decode()


# ------------------------------------------------------------------ HTTP
def http_json(method, url, headers=None, body=None, timeout=20):
    data, hdrs = None, {"Accept": "application/json", **(headers or {})}
    if body is not None:
        data = json.dumps(body).encode()
        hdrs["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method=method, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            return resp.status, (json.loads(raw) if raw.strip() else None)
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw)
        except ValueError:
            return e.code, {"error": raw.decode(errors="replace")[:200]}
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        return 0, {"error": str(e)}


def lab(method, path, body=None):
    return http_json(method, f"{GOTIFY_URL}{path}", {"Authorization": LAB_AUTH}, body)


def as_client(token, method, path, body=None):
    return http_json(method, f"{GOTIFY_URL}{path}", {"X-Gotify-Key": token}, body)


def send(app_token, title, message, priority=5, extras=None):
    body = {"title": title or "", "message": message or " ", "priority": int(priority or 0)}
    if extras:
        body["extras"] = extras
    return http_json("POST", f"{GOTIFY_URL}/message", {"X-Gotify-Key": app_token}, body)[0]


def click_extras(url):
    return {"client::notification": {"click": {"url": url}}} if url else None


# ------------------------------------------------------------------ storage
class Store:
    def __init__(self, path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.lock = threading.Lock()
        with self.lock, self.db:
            self.db.execute("""create table if not exists registrations (
                username text primary key, user_id integer, admin integer not null default 0,
                user_token text, admin_token text, updated_at real)""")
            self.db.execute("create table if not exists state (key text primary key, value text)")
            # Tokens of the admin's per-group applications ("Lab: Media", ...).
            self.db.execute("""create table if not exists app_tokens (
                username text not null, app text not null, token text not null,
                primary key (username, app))""")
            self.db.execute("""create table if not exists prefs (
                username text not null, stream text not null, level text not null,
                primary key (username, stream))""")

    def get(self, key, default=None):
        with self.lock:
            row = self.db.execute("select value from state where key=?", (key,)).fetchone()
        return row[0] if row else default

    def put(self, key, value):
        with self.lock, self.db:
            self.db.execute("insert or replace into state values (?, ?)", (key, str(value)))

    def register(self, username, user_id, admin, user_token, admin_token):
        with self.lock, self.db:
            self.db.execute("insert or replace into registrations values (?, ?, ?, ?, ?, ?)",
                            (username, user_id, int(admin), user_token, admin_token, time.time()))

    def registration(self, username):
        with self.lock:
            row = self.db.execute("select username, user_id, admin, user_token, admin_token "
                                  "from registrations where username=?", (username,)).fetchone()
        return dict(zip(("username", "user_id", "admin", "user_token", "admin_token"), row)) if row else None

    def all(self):
        with self.lock:
            rows = self.db.execute("select username, user_id, admin, user_token, admin_token from registrations").fetchall()
        return [dict(zip(("username", "user_id", "admin", "user_token", "admin_token"), r)) for r in rows]

    def update(self, username, **fields):
        sets = ", ".join(f"{k}=?" for k in fields)
        with self.lock, self.db:
            self.db.execute(f"update registrations set {sets} where username=?", (*fields.values(), username))

    def delete(self, username):
        with self.lock, self.db:
            self.db.execute("delete from registrations where username=?", (username,))
            self.db.execute("delete from prefs where username=?", (username,))
            self.db.execute("delete from app_tokens where username=?", (username,))

    def app_tokens(self, username):
        with self.lock:
            return dict(self.db.execute("select app, token from app_tokens where username=?", (username,)).fetchall())

    def all_app_tokens(self):
        with self.lock:
            rows = self.db.execute("select username, app, token from app_tokens").fetchall()
        out = {}
        for user, app, token in rows:
            out.setdefault(user, {})[app] = token
        return out

    def set_app_token(self, username, app, token):
        with self.lock, self.db:
            if token:
                self.db.execute("insert or replace into app_tokens values (?, ?, ?)", (username, app, token))
            else:
                self.db.execute("delete from app_tokens where username=? and app=?", (username, app))

    def prefs(self, username):
        """{stream id: level} that the user chose; streams not in it use the default."""
        with self.lock:
            rows = self.db.execute("select stream, level from prefs where username=?", (username,)).fetchall()
        return dict(rows)

    def all_prefs(self):
        with self.lock:
            rows = self.db.execute("select username, stream, level from prefs").fetchall()
        out = {}
        for user, stream, level in rows:
            out.setdefault(user, {})[stream] = level
        return out

    def set_prefs(self, username, levels):
        """Store only the levels that differ from the stream default."""
        with self.lock, self.db:
            self.db.execute("delete from prefs where username=?", (username,))
            self.db.executemany("insert into prefs values (?, ?, ?)",
                                [(username, k, v) for k, v in levels.items()
                                 if k in STREAM_BY_ID and v in LEVELS and v != STREAM_BY_ID[k]["default"]])


STORE = Store(DB_PATH)
HEALTH = {"poll_ok": 0.0}


# ------------------------------------------------------------------ lab side
def ensure_lab_apps():
    status, apps = lab("GET", "/application")
    if status != 200:
        raise RuntimeError(f"lab: GET /application HTTP {status} {apps}")
    have = {a["name"] for a in apps}
    for name in LAB_APPS + [ANNOUNCE_APP]:
        if name not in have:
            st, body = lab("POST", "/application", {"name": name, "description": f"Lab sender: {name}"})
            log.info("created lab application %s: HTTP %s", name, st)


def lab_app_names():
    status, apps = lab("GET", "/application")
    return {a["id"]: a["name"] for a in apps} if status == 200 else {}


def new_lab_messages(last_id):
    """Lab's messages newer than last_id, oldest first."""
    out, since = [], None
    while True:
        q = "?limit=100" + (f"&since={since}" if since else "")
        status, page = lab("GET", f"/message{q}")
        if status != 200:
            raise RuntimeError(f"lab: GET /message HTTP {status}")
        msgs = page.get("messages") or []
        fresh = [m for m in msgs if m["id"] > last_id]
        out.extend(fresh)
        if len(fresh) < len(msgs) or not msgs or not (page.get("paging") or {}).get("since"):
            break
        since = page["paging"]["since"]
    return sorted(out, key=lambda m: m["id"])


def forward(msg, app_name):
    regs = STORE.all()
    extras = msg.get("extras")
    stream = classify(app_name, msg.get("title"))
    if stream is None:
        log.info("message %s from %s matches no stream; not forwarded", msg["id"], app_name)
        return
    # targets: (registration, token, where the token is kept)
    if stream["who"] == "user":
        targets = [(r, r["user_token"], "user_token") for r in regs if r["user_token"]]
        title = msg.get("title") or "Nikflix"
    else:
        group_app = GROUPS[stream["group"]]["app"]
        tokens = STORE.all_app_tokens()
        targets = []
        for r in regs:
            if not r["admin"]:
                continue
            # The group's own application; until the admin signs in again, the old "Lab alerts".
            tok = tokens.get(r["username"], {}).get(group_app)
            if tok:
                targets.append((r, tok, group_app))
            elif r["admin_token"]:
                targets.append((r, r["admin_token"], "admin_token"))
        tag = stream.get("tag") or app_name
        title = f"[{tag}] {msg.get('title') or ''}".strip()
    prefs = STORE.all_prefs()
    sent = muted = 0
    for reg, token, where in targets:
        priority = priority_for(stream, prefs.get(reg["username"]), msg.get("priority"))
        if priority is None:
            muted += 1
            continue
        status = send(token, title, msg.get("message"), priority, extras)
        if status == 200:
            sent += 1
        elif status == 401:
            # The user deleted the application: forget it until they set up again.
            log.warning("%s: %s token rejected; cleared", reg["username"], where)
            if where in ("user_token", "admin_token"):
                STORE.update(reg["username"], **{where: None})
            else:
                STORE.set_app_token(reg["username"], where, None)
        else:
            log.warning("%s: send failed HTTP %s", reg["username"], status)
    log.info("forwarded message %s from %s (stream %s) to %d of %d (%d turned it off)",
             msg["id"], app_name, stream["id"], sent, len(targets), muted)


def refresh_users():
    """Keep admin flags in step with Gotify (group mapping), drop deleted users."""
    status, users = lab("GET", "/user")
    if status != 200:
        log.warning("lab: GET /user HTTP %s", status)
        return
    by_name = {u["name"]: u for u in users}
    for reg in STORE.all():
        u = by_name.get(reg["username"])
        if not u:
            log.info("%s no longer exists in Gotify; removed", reg["username"])
            STORE.delete(reg["username"])
        elif bool(u.get("admin")) != bool(reg["admin"]):
            STORE.update(reg["username"], admin=int(bool(u.get("admin"))))


def poll_loop():
    next_refresh = 0.0
    while True:
        try:
            if STORE.get("last_id") is None:
                ensure_lab_apps()
                _, page = lab("GET", "/message?limit=1")
                newest = ((page or {}).get("messages") or [{"id": 0}])[0]["id"]
                STORE.put("last_id", newest)   # start now; do not replay history
                log.info("started at message %s", newest)
            if time.time() > next_refresh:
                ensure_lab_apps()
                refresh_users()
                next_refresh = time.time() + 300
            last_id = int(STORE.get("last_id"))
            msgs = new_lab_messages(last_id)
            if msgs:
                names = lab_app_names()
                for m in msgs:
                    forward(m, names.get(m.get("appid"), "Lab"))
                    STORE.put("last_id", m["id"])
            HEALTH["poll_ok"] = time.time()
        except Exception:
            log.exception("poll failed")
        time.sleep(POLL_SECONDS)


# ------------------------------------------------------------------ setup flow
def sign(data):
    raw = base64.urlsafe_b64encode(json.dumps(data, separators=(",", ":")).encode()).decode()
    return f"{raw}.{hmac.new(SESSION_KEY, raw.encode(), hashlib.sha256).hexdigest()}"


def unsign(value):
    try:
        raw, mac = (value or "").rsplit(".", 1)
        if not hmac.compare_digest(mac, hmac.new(SESSION_KEY, raw.encode(), hashlib.sha256).hexdigest()):
            return None
        data = json.loads(base64.urlsafe_b64decode(raw.encode()))
        return data if data.get("exp", 0) > time.time() else None
    except (ValueError, TypeError):
        return None


def ensure_app(client_token, name, description, known_token=None):
    """The token of the user's application `name`, created if it is missing.

    Gotify returns an application's token only when it is created (its
    application list has no `token`). So for an existing application the
    bridge uses the token it stored at the first setup. If it has none (it
    was cleared after a 401), the application is made again: the old one is
    deleted, with its messages, because its token cannot be read.
    """
    status, apps = as_client(client_token, "GET", "/application")
    if status != 200:
        raise RuntimeError(f"GET /application HTTP {status}")
    existing = [a for a in apps if a["name"] == name]
    if existing:
        if existing[0].get("token"):
            return existing[0]["token"]
        if known_token:
            return known_token
        for a in existing:
            st, _ = as_client(client_token, "DELETE", f"/application/{a['id']}")
            log.warning("%s: token unknown; deleted application %s to make it again: HTTP %s", name, a["id"], st)
    status, app = as_client(client_token, "POST", "/application", {"name": name, "description": description})
    if status != 200:
        raise RuntimeError(f"create {name}: HTTP {status}")
    return app["token"]


def set_up_user(client_token, user):
    known = STORE.registration(user["name"]) or {}
    user_token = ensure_app(client_token, USER_APP, "Your Nikflix notifications: tickets, requests, announcements",
                            known.get("user_token"))
    # The old single "Lab alerts" application is no longer created; its token
    # is kept only as the fallback for groups without their own application.
    admin_token = known.get("admin_token")
    if user.get("admin"):
        have = STORE.app_tokens(user["name"])
        for name, g in GROUPS.items():
            tok = ensure_app(client_token, g["app"], f"Lab alerts: {name} ({g.get('description', '')})",
                             have.get(g["app"]))
            STORE.set_app_token(user["name"], g["app"], tok)
    STORE.register(user["name"], user.get("id"), bool(user.get("admin")), user_token, admin_token)
    # The clients the setup flow created ("Nikflix setup") are not needed any
    # more. Gotify does not list client tokens, so find them by name; that
    # also removes ones left over from earlier sign-ins. Delete the current
    # one last: the calls are made with its token.
    status, clients = as_client(client_token, "GET", "/client")
    if status == 200:
        setup = sorted((c for c in clients if c.get("name") == SETUP_CLIENT), key=lambda c: c["id"])
        for c in setup:
            st, _ = as_client(client_token, "DELETE", f"/client/{c['id']}")
            if st != 200:
                log.warning("could not delete setup client %s: HTTP %s", c["id"], st)
    log.info("set up %s (admin=%s)", user["name"], bool(user.get("admin")))


# ------------------------------------------------------------------ pages
STYLE = """
body{font-family:system-ui,-apple-system,Segoe UI,sans-serif;max-width:40rem;margin:2rem auto;padding:0 1rem;
 color:#1d1d1f;background:#fafafa;line-height:1.5}
h1{font-size:1.5rem;margin-bottom:.25rem}.muted{color:#666}
.card{background:#fff;border:1px solid #e3e3e3;border-radius:12px;padding:1rem 1.25rem;margin:1rem 0}
code{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;background:#f2f2f2;padding:.1rem .35rem;border-radius:4px}
button,a.btn{font:inherit;padding:.55rem 1rem;border-radius:8px;border:0;background:#2563eb;color:#fff;cursor:pointer;
 text-decoration:none;display:inline-block}
.ok{color:#15803d}
table.prefs{width:100%;border-collapse:collapse}table.prefs td{padding:.5rem 0;vertical-align:top;
 border-top:1px solid #eee}table.prefs td+td{padding-left:.75rem;text-align:right}
th.grp{text-align:left;padding:1rem 0 .25rem;font-size:1.05rem}
select{font:inherit;padding:.35rem;border-radius:6px;max-width:14rem}
button.secondary{background:#6b7280}
@media (prefers-color-scheme:dark){body{background:#111;color:#eee}.card{background:#1b1b1b;border-color:#333}
 code{background:#2a2a2a}.muted{color:#aaa}}
"""


def page(title, body):
    return (f"<!doctype html><html lang=en><head><meta charset=utf-8>"
            f"<meta name=viewport content='width=device-width,initial-scale=1'>"
            f"<title>{html.escape(title)}</title><style>{STYLE}</style></head><body>{body}</body></html>")


def csrf(session):
    return hmac.new(SESSION_KEY, f"csrf:{session['user']}:{session['exp']}".encode(), hashlib.sha256).hexdigest()


def home_page(session, notice=""):
    e = html.escape
    reg = STORE.registration(session["user"])
    server = e(GOTIFY_PUBLIC_URL)
    if not reg or not reg["user_token"]:
        status = f"<p>Not set up yet. <a class=btn href='{BASE}/login'>Set up again</a></p>"
    else:
        apps = STORE.app_tokens(reg["username"])
        extra = "".join(f"<li><strong>{e(g['app'])}</strong>: lab alerts, {e(name.lower())} "
                        f"({e(g.get('description', ''))})</li>" for name, g in GROUPS.items()
                        if reg["admin"] and g["app"] in apps)
        if reg["admin"] and not apps:
            extra = (f"<li><strong>{e(ADMIN_APP)}</strong>: all lab alerts. <a href='{BASE}/login'>Sign in "
                     f"again</a> to split them into one application per group.</li>")
        status = (f"<p class=ok><strong>You are set up.</strong> Your Gotify account has:</p><ul>"
                  f"<li><strong>{e(USER_APP)}</strong>: replies on your Help Desk tickets, your media requests, "
                  f"and server announcements</li>{extra}</ul>"
                  f"<form method=post action='{BASE}/test'><input type=hidden name=csrf value='{csrf(session)}'>"
                  f"<button>Send me a test notification</button></form>")
    ios = (f"<li>Notification assistant (the app asks for it): <code>{e(IGOTIFY_PUBLIC_URL)}</code></li>"
           if IGOTIFY_PUBLIC_URL else "")
    choices = settings_card(session, reg) if reg and reg["user_token"] else ""
    body = f"""
<h1>Nikflix notifications</h1>
<p class=muted>Signed in as {e(session['user'])} &middot; <a href='{BASE}/logout'>sign out</a></p>
{f"<div class=card>{e(notice)}</div>" if notice else ""}
<div class=card><h2>1. Your account</h2>{status}</div>
{choices}
<div class=card><h2>2. Get the app</h2>
<p><strong>Android:</strong> install <em>Gotify</em> (Google Play or F-Droid). Server <code>{server}</code>,
then <em>Login with Nikflix</em>.</p>
<p><strong>iPhone and iPad:</strong> install <em>iGotify</em> (App Store).</p>
<ul><li>Gotify server: <code>{server}</code>, then sign in with Nikflix</li>{ios}</ul>
<p><strong>Computer:</strong> open <a href='{server}'>{server}</a> and sign in with Nikflix.</p></div>
"""
    return page("Nikflix notifications", body)


def visible_streams(reg):
    """The streams this user can choose: everyone's, plus the lab streams for admins."""
    admin = bool(reg["admin"] and (reg["admin_token"] or STORE.app_tokens(reg["username"])))
    return [s for s in STREAMS if s["who"] == "user" or admin]


def settings_card(session, reg):
    e = html.escape
    prefs = STORE.prefs(session["user"])
    rows, group = [], None
    for s in visible_streams(reg):
        if s["group"] != group:
            group = s["group"]
            rows.append(f"<tr><th colspan=2 class=grp>{e(group)}</th></tr>")
        current = prefs.get(s["id"], s["default"])
        opts = "".join(f"<option value={k}{' selected' if k == current else ''}>"
                       f"{e(label)}{' (default)' if k == s['default'] else ''}</option>"
                       for k, label in LEVEL_LABELS)
        rows.append(f"<tr><td><label for='s-{e(s['id'])}'><strong>{e(s['label'])}</strong></label>"
                    f"<br><span class=muted>{e(s.get('description', ''))}</span></td>"
                    f"<td><select id='s-{e(s['id'])}' name='s-{e(s['id'])}'>{opts}</select></td></tr>")
    return f"""
<div class=card><h2>Choose your notifications</h2>
<p class=muted><strong>Silent</strong> keeps the message in the app without alerting you.
<strong>Low</strong> shows it without a sound. <strong>Off</strong> does not send it at all.
On iPhone, how each level alerts depends on iGotify.</p>
<form method=post action='{BASE}/prefs'><input type=hidden name=csrf value='{csrf(session)}'>
<table class=prefs>{''.join(rows)}</table>
<p><button name=action value=save>Save</button>
<button name=action value=reset class=secondary>Reset to defaults</button></p></form></div>"""


class Handler(BaseHTTPRequestHandler):
    server_version = "gotify-bridge"

    def log_message(self, fmt, *args):
        if "/healthz" not in self.path:
            log.info("%s %s", self.command, self.path.split("?")[0])

    def send(self, status, body="", ctype="text/html; charset=utf-8", headers=None, cookies=()):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        for c in cookies:
            self.send_header("Set-Cookie", c)
        self.end_headers()
        self.wfile.write(data)

    def cookie(self, name):
        c = SimpleCookie(self.headers.get("Cookie", ""))
        return c[name].value if name in c else None

    @staticmethod
    def set_cookie(name, value, max_age):
        return f"{name}={value}; Path={BASE or '/'}; Max-Age={max_age}; HttpOnly; Secure; SameSite=Lax"

    def route(self):
        """The request path without BASE ("/setup/login" -> "/login")."""
        path = urllib.parse.urlparse(self.path).path
        if BASE and (path == BASE or path.startswith(BASE + "/")):
            path = path[len(BASE):] or "/"
        return path

    def read_body(self, limit=8192):
        n = min(int(self.headers.get("Content-Length") or 0), limit)
        return self.rfile.read(n)

    # ---- the internal API (API port only)
    def handle_api(self):
        if self.command != "POST" or urllib.parse.urlparse(self.path).path != "/api/notify":
            return self.send(404, '{"error":"not found"}', "application/json")
        if not hmac.compare_digest(self.headers.get("Authorization", ""), f"Bearer {API_TOKEN}"):
            return self.send(401, '{"error":"unauthorized"}', "application/json")
        try:
            b = json.loads(self.read_body() or b"{}")
        except ValueError:
            return self.send(400, '{"error":"bad json"}', "application/json")
        reg = STORE.registration(str(b.get("username", "")))
        if not reg or not reg["user_token"]:
            return self.send(404, '{"sent":false,"error":"user not set up"}', "application/json")
        priority = b.get("priority", 5)
        stream = STREAM_BY_ID.get(str(b.get("stream", "")))
        if stream and stream.get("api") and stream["who"] == "user":
            priority = priority_for(stream, STORE.prefs(reg["username"]), priority)
            if priority is None:
                return self.send(200, json.dumps({"sent": False, "muted": True}), "application/json")
        status = send(reg["user_token"], str(b.get("title", ""))[:250], str(b.get("message", ""))[:4000],
                      priority, click_extras(b.get("click")))
        if status == 401:
            STORE.update(reg["username"], user_token=None)
        return self.send(200 if status == 200 else 502, json.dumps({"sent": status == 200}), "application/json")

    def is_api(self):
        return self.server.server_address[1] != WEB_PORT

    # ---- the setup page (web port)
    def do_POST(self):
        if self.is_api():
            return self.handle_api()
        route = self.route()
        if route not in ("/test", "/prefs"):
            return self.send(404, page("Not found", "<h1>Not found</h1>"))
        s = unsign(self.cookie("gbsession"))
        if not s:
            return self.send(302, headers={"Location": f"{BASE}/"})
        form = urllib.parse.parse_qs(self.read_body(65536).decode())
        if not hmac.compare_digest((form.get("csrf") or [""])[0], csrf(s)):
            return self.send(400, page("Expired", f"<h1>This page expired</h1><p><a href='{BASE}/'>Start again</a></p>"))
        reg = STORE.registration(s["user"])
        if route == "/prefs":
            if not reg or not reg["user_token"]:
                return self.send(200, home_page(s, "Set up first, then choose your notifications."))
            if (form.get("action") or [""])[0] == "reset":
                STORE.set_prefs(s["user"], {})
                return self.send(200, home_page(s, "Back to the default notifications."))
            levels = {st["id"]: (form.get(f"s-{st['id']}") or [""])[0] for st in visible_streams(reg)}
            # Keep the admin streams' choices of someone who is no longer an admin out of it.
            STORE.set_prefs(s["user"], {k: v for k, v in levels.items() if v in LEVELS})
            log.info("%s saved notification choices", s["user"])
            return self.send(200, home_page(s, "Saved. New notifications use your choices."))
        ok = reg and reg["user_token"] and send(reg["user_token"], "Test notification",
                                                "Notifications work. You can delete this message.", 5) == 200
        return self.send(200, home_page(s, "Test sent: it should appear on your phone in a few seconds." if ok
                                        else "The test could not be sent. Set up again."))

    def do_GET(self):
        if self.is_api():
            return self.send(404, '{"error":"not found"}', "application/json")
        url = urllib.parse.urlparse(self.path)
        path = self.route()
        if path == "/healthz":
            ok = time.time() - HEALTH["poll_ok"] < max(60, POLL_SECONDS * 10)
            return self.send(200 if ok else 503, "ok" if ok else "poll stale", "text/plain")
        if path == "/login":
            return self.login()
        if path == "/callback":
            return self.callback(urllib.parse.parse_qs(url.query))
        if path == "/logout":
            return self.send(302, headers={"Location": f"{BASE}/"}, cookies=[self.set_cookie("gbsession", "", 0)])
        if path != "/":
            return self.send(404, page("Not found", "<h1>Not found</h1>"))
        s = unsign(self.cookie("gbsession"))
        if not s:
            return self.send(200, page("Nikflix notifications", "<h1>Nikflix notifications</h1>"
                                       "<p>Get your Help Desk replies, media request updates and server "
                                       "announcements on your phone.</p>"
                                       f"<p><a class=btn href='{BASE}/login'>Sign in with Nikflix</a></p>"))
        return self.send(200, home_page(s))

    def login(self):
        verifier = secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        status, body = http_json("POST", f"{GOTIFY_URL}/auth/oidc/external/authorize", body={
            "code_challenge": challenge, "redirect_uri": f"{PUBLIC_URL}/callback", "name": SETUP_CLIENT})
        if status != 200 or not body or "authorize_url" not in body:
            log.error("authorize failed: HTTP %s %s", status, body)
            return self.send(502, page("Unavailable", "<h1>Sign-in is unavailable</h1><p>Try again later.</p>"))
        flow = sign({"v": verifier, "s": body["state"], "exp": time.time() + 600})
        return self.send(302, headers={"Location": body["authorize_url"]},
                         cookies=[self.set_cookie("gbflow", flow, 600)])

    def callback(self, q):
        flow = unsign(self.cookie("gbflow"))
        state, code = (q.get("state") or [""])[0], (q.get("code") or [""])[0]
        failed = page("Sign-in failed", f"<h1>Sign-in failed</h1><p><a href='{BASE}/login'>Try again</a></p>")
        if not flow or not code or not hmac.compare_digest(flow["s"], state):
            return self.send(400, failed)
        status, body = http_json("POST", f"{GOTIFY_URL}/auth/oidc/external/token",
                                 body={"code": code, "state": state, "code_verifier": flow["v"]})
        if status != 200 or not body or "token" not in body:
            log.warning("token exchange failed: HTTP %s %s", status, body)
            return self.send(400, failed)
        user = body.get("user") or {}
        try:
            set_up_user(body["token"], user)
        except Exception:
            log.exception("setup failed for %s", user.get("name"))
            return self.send(502, page("Setup failed", "<h1>Setup failed</h1><p>Try again later.</p>"))
        session = sign({"user": user["name"], "exp": int(time.time()) + SESSION_SECONDS})
        return self.send(302, headers={"Location": f"{BASE}/"},
                         cookies=[self.set_cookie("gbsession", session, SESSION_SECONDS),
                                  self.set_cookie("gbflow", "", 0)])


WEB_PORT = int(ENV.get("PORT", "8080"))
API_PORT = int(ENV.get("API_PORT", "8081"))


def main():
    threading.Thread(target=poll_loop, daemon=True).start()
    api = ThreadingHTTPServer(("0.0.0.0", API_PORT), Handler)
    threading.Thread(target=api.serve_forever, daemon=True).start()
    web = ThreadingHTTPServer(("0.0.0.0", WEB_PORT), Handler)
    log.info("web on %s, API on %s, public URL %s", WEB_PORT, API_PORT, PUBLIC_URL)
    web.serve_forever()


if __name__ == "__main__":
    main()
