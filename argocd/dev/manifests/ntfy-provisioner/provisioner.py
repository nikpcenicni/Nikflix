"""ntfy-provisioner: ntfy accounts from authentik, and a self-service page.

ntfy has no OIDC sign-in, so this service connects the two:

1. Sync (every SYNC_INTERVAL seconds): every active, internal, non-superuser
   authentik account gets an ntfy account (role user) that may only READ:
     - its own topic  u-<username>      (its Help Desk tickets and Seerr
                                          requests, sent by n8n)
     - ANNOUNCE_TOPIC nikflix-announcements (updates, maintenance windows)
   ntfy accounts made by this sync that are no longer in authentik are
   deleted. Accounts declared in the ntfy-auth Secret (nik, publisher,
   gsdavidp: "provisioned" in ntfy) are never touched.

2. Page (PUBLIC_URL, https://notify.nikflix.ca): sign-in with authentik
   (OIDC, authorization code flow). It shows the user's ntfy username and
   topics, and "Get a new password" sets a random password and shows it
   once. That is how users learn their password; nothing is emailed.

Only the Python standard library. Settings come from the environment (see
deployment.yaml). See docs/tutorials/notifications.md.
"""

import base64
import hashlib
import hmac
import html
import json
import logging
import os
import re
import secrets
import string
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ENV = os.environ
AK_URL = ENV["AUTHENTIK_URL"].rstrip("/")                 # back channel (API, token)
AK_PUBLIC_URL = ENV["AUTHENTIK_PUBLIC_URL"].rstrip("/")   # what browsers use
AK_TOKEN = ENV["AUTHENTIK_TOKEN"]
OIDC_CLIENT_ID = ENV["OIDC_CLIENT_ID"]
OIDC_CLIENT_SECRET = ENV["OIDC_CLIENT_SECRET"]
NTFY_URL = ENV["NTFY_URL"].rstrip("/")                    # in the cluster
NTFY_PUBLIC_URL = ENV["NTFY_PUBLIC_URL"].rstrip("/")      # what phones use
NTFY_ADMIN_TOKEN = ENV["NTFY_ADMIN_TOKEN"]
PUBLIC_URL = ENV["PUBLIC_URL"].rstrip("/")
SESSION_KEY = ENV["SESSION_KEY"].encode()
ANNOUNCE_TOPIC = ENV.get("ANNOUNCE_TOPIC", "nikflix-announcements")
SYNC_INTERVAL = int(ENV.get("SYNC_INTERVAL", "300"))
DRY_RUN = ENV.get("DRY_RUN", "false").lower() == "true"
SESSION_SECONDS = 3600

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("ntfy-provisioner")

NTFY_USER_RE = re.compile(r"^[-_.+@a-zA-Z0-9]+$")


def ntfy_username(username):
    """authentik username -> ntfy username (ntfy allows fewer characters)."""
    if NTFY_USER_RE.match(username) and len(username) <= 64:
        return username
    return re.sub(r"[^-_.+@a-zA-Z0-9]", "_", username)[:64]


def personal_topic(username):
    """authentik username -> personal topic. n8n builds the same name
    (scripts/n8n/build_workflows.py, personalTopic): keep them in step."""
    return ("u-" + re.sub(r"[^A-Za-z0-9_-]", "_", username))[:64]


# ------------------------------------------------------------------ HTTP
def http_json(method, url, headers=None, body=None, form=None, timeout=20):
    data, hdrs = None, {"Accept": "application/json", **(headers or {})}
    if form is not None:
        data = urllib.parse.urlencode(form).encode()
        hdrs["Content-Type"] = "application/x-www-form-urlencoded"
    elif body is not None:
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


def ak_get_all(path, params):
    page, out = 1, []
    while page:
        q = urllib.parse.urlencode({**params, "page": page, "page_size": 200})
        status, body = http_json("GET", f"{AK_URL}/api/v3/{path}?{q}",
                                 headers={"Authorization": f"Bearer {AK_TOKEN}"})
        if status != 200:
            raise RuntimeError(f"authentik {path}: HTTP {status}")
        out.extend(body["results"])
        page = body["pagination"]["next"] or 0
    return out


def ntfy_admin(method, path, body=None):
    return http_json(method, f"{NTFY_URL}{path}", body=body,
                     headers={"Authorization": f"Bearer {NTFY_ADMIN_TOKEN}"})


def random_password(n=24):
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(n))


# ------------------------------------------------------------------ sync
class Directory:
    """The last sync's view: authentik username -> (ntfy user, topic)."""

    def __init__(self):
        self.lock = threading.Lock()
        self.accounts = {}
        self.provisioned = set()
        self.last_ok = 0.0


DIRECTORY = Directory()


def wanted_accounts():
    users = ak_get_all("core/users/", {"type": "internal", "is_active": "true",
                                       "is_superuser": "false", "include_groups": "false"})
    accounts, taken = {}, {}
    for u in sorted(users, key=lambda u: u["pk"]):
        name, topic = ntfy_username(u["username"]), personal_topic(u["username"])
        if name in taken or topic in taken.values():
            log.warning("skipped %r: its ntfy name or topic collides with %r", u["username"], taken.get(name))
            continue
        taken[name] = topic
        accounts[u["username"]] = {"ntfy": name, "topic": topic, "name": u.get("name") or u["username"]}
    return accounts


def ensure_access(user, topic, grants):
    if any(g.get("topic") == topic and g.get("permission") == "read-only" for g in grants):
        return False
    if not DRY_RUN:
        status, body = ntfy_admin("PUT", "/v1/users/access",
                                  {"username": user, "topic": topic, "permission": "read-only"})
        if status != 200:
            raise RuntimeError(f"grant {topic} to {user}: HTTP {status} {body}")
    return True


def sync_once():
    wanted = wanted_accounts()
    status, users = ntfy_admin("GET", "/v1/users")
    if status != 200:
        raise RuntimeError(f"ntfy /v1/users: HTTP {status}")
    existing = {u["username"]: u for u in users if u.get("username") and u["username"] != "*"}
    provisioned = {n for n, u in existing.items() if u.get("provisioned")}
    stats = {"created": 0, "granted": 0, "deleted": 0, "skipped_provisioned": 0}

    for a in wanted.values():
        name = a["ntfy"]
        if name in provisioned:
            stats["skipped_provisioned"] += 1   # declared in the ntfy-auth Secret
            continue
        if name not in existing:
            if not DRY_RUN:
                # A random password nobody knows; the user sets a new one
                # on the page.
                st, body = ntfy_admin("POST", "/v1/users", {"username": name, "password": random_password(32)})
                if st != 200:
                    log.error("create %s: HTTP %s %s", name, st, body)
                    continue
            stats["created"] += 1
            grants = []
        else:
            grants = existing[name].get("grants") or []
        for topic in (a["topic"], ANNOUNCE_TOPIC):
            stats["granted"] += ensure_access(name, topic, grants)

    keep = {a["ntfy"] for a in wanted.values()} | provisioned
    if not wanted:
        # authentik answered but returned nobody: more likely an API or
        # permission problem than an empty directory. Do not delete.
        log.error("authentik returned no accounts: not deleting any ntfy account")
        existing = {}
    for name, u in existing.items():
        if name not in keep and u.get("role") != "admin":
            if not DRY_RUN:
                st, body = ntfy_admin("DELETE", "/v1/users", {"username": name})
                if st != 200:
                    log.error("delete %s: HTTP %s %s", name, st, body)
                    continue
            stats["deleted"] += 1

    with DIRECTORY.lock:
        DIRECTORY.accounts, DIRECTORY.provisioned = wanted, provisioned
        DIRECTORY.last_ok = time.time()
    log.info("sync%s: %d authentik accounts, %s", " (dry run)" if DRY_RUN else "", len(wanted), json.dumps(stats))


def sync_loop():
    while True:
        try:
            sync_once()
        except Exception:  # keep serving the page; log and retry
            log.exception("sync failed")
        time.sleep(SYNC_INTERVAL)


# ------------------------------------------------------------------ sessions
def sign(data):
    raw = base64.urlsafe_b64encode(json.dumps(data, separators=(",", ":")).encode()).decode()
    mac = hmac.new(SESSION_KEY, raw.encode(), hashlib.sha256).hexdigest()
    return f"{raw}.{mac}"


def unsign(value):
    try:
        raw, mac = value.rsplit(".", 1)
        if not hmac.compare_digest(mac, hmac.new(SESSION_KEY, raw.encode(), hashlib.sha256).hexdigest()):
            return None
        data = json.loads(base64.urlsafe_b64decode(raw.encode()))
        return data if data.get("exp", 0) > time.time() else None
    except (ValueError, TypeError):
        return None


def csrf_token(session):
    return hmac.new(SESSION_KEY, f"csrf:{session['user']}:{session['exp']}".encode(), hashlib.sha256).hexdigest()


# ------------------------------------------------------------------ pages
STYLE = """
body{font-family:system-ui,-apple-system,Segoe UI,sans-serif;max-width:40rem;margin:2rem auto;padding:0 1rem;
 color:#1d1d1f;background:#fafafa;line-height:1.5}
h1{font-size:1.5rem;margin-bottom:.25rem}.muted{color:#666}
.card{background:#fff;border:1px solid #e3e3e3;border-radius:12px;padding:1rem 1.25rem;margin:1rem 0}
code,.mono{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;background:#f2f2f2;padding:.1rem .35rem;border-radius:4px}
.pw{font-size:1.25rem;letter-spacing:.03em;user-select:all;display:inline-block;padding:.4rem .6rem}
button{font:inherit;padding:.55rem 1rem;border-radius:8px;border:0;background:#2563eb;color:#fff;cursor:pointer}
a.btn{display:inline-block;padding:.45rem .9rem;border-radius:8px;border:1px solid #2563eb;color:#2563eb;text-decoration:none;margin:.2rem 0}
table{border-collapse:collapse}td{padding:.2rem .75rem .2rem 0;vertical-align:top}
@media (prefers-color-scheme:dark){body{background:#111;color:#eee}.card{background:#1b1b1b;border-color:#333}
 code,.mono{background:#2a2a2a}.muted{color:#aaa}}
"""


def page(title, body):
    return (f"<!doctype html><html lang=en><head><meta charset=utf-8>"
            f"<meta name=viewport content='width=device-width,initial-scale=1'>"
            f"<title>{html.escape(title)}</title><style>{STYLE}</style></head><body>{body}</body></html>")


def account_page(session, account, provisioned, new_password=None, error=None):
    e = html.escape
    server = e(NTFY_PUBLIC_URL)
    host = e(urllib.parse.urlparse(NTFY_PUBLIC_URL).netloc)
    topics = [(account["topic"], "Your Help Desk tickets and media requests"),
              (ANNOUNCE_TOPIC, "Server news: updates and maintenance windows")]
    rows = "".join(
        f"<tr><td><code>{e(t)}</code></td><td>{e(d)}<br>"
        f"<a class=btn href='ntfy://{host}/{e(t)}'>Subscribe in the app</a></td></tr>" for t, d in topics)
    if provisioned:
        pw_block = ("<p>An admin manages this account's password. Ask them if you need it.</p>")
    elif new_password:
        pw_block = (f"<p><strong>Your new password:</strong></p><p><span class='mono pw'>{e(new_password)}</span></p>"
                    "<p class=muted>Copy it into the ntfy app now. It is shown only this once; "
                    "if you lose it, come back and get a new one.</p>")
    else:
        pw_block = (f"<form method=post action='/password'><input type=hidden name=csrf value='{csrf_token(session)}'>"
                    "<p>New here, or forgot your password? Get a new one. "
                    "Phones signed in with the old password must sign in again.</p>"
                    "<button>Get a new password</button></form>")
    err = f"<div class=card><strong>Something went wrong:</strong> {e(error)}</div>" if error else ""
    body = f"""
<h1>Nikflix notifications</h1>
<p class=muted>Signed in as {e(account['name'])} &middot; <a href='/logout'>sign out</a></p>
{err}
<div class=card><h2>1. Your ntfy account</h2>
<table><tr><td>Server</td><td><code>{server}</code></td></tr>
<tr><td>Username</td><td><code>{e(account['ntfy'])}</code></td></tr></table>
{pw_block}</div>
<div class=card><h2>2. Install the app and sign in</h2>
<p>Install <strong>ntfy</strong> (Google Play, F-Droid or the App Store). In the app's settings, add a user:
server <code>{server}</code>, your username and password.</p></div>
<div class=card><h2>3. Subscribe</h2>
<p>Tap a button on your phone, or in the app tap <strong>+</strong>, type the topic, turn on
<em>Use another server</em> and type <code>{server}</code>.</p><table>{rows}</table></div>
<p class=muted>You can only read these two topics. Your topic shows only your own tickets and requests.</p>
"""
    return page("Nikflix notifications", body)


class Handler(BaseHTTPRequestHandler):
    server_version = "ntfy-provisioner"

    def log_message(self, fmt, *args):  # health checks would fill the log
        if not self.path.startswith("/healthz"):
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

    def redirect(self, url, cookies=()):
        self.send(302, "", headers={"Location": url}, cookies=cookies)

    def cookie(self, name):
        c = SimpleCookie(self.headers.get("Cookie", ""))
        return c[name].value if name in c else None

    @staticmethod
    def set_cookie(name, value, max_age):
        return f"{name}={value}; Path=/; Max-Age={max_age}; HttpOnly; Secure; SameSite=Lax"

    def session(self):
        v = self.cookie("nfsession")
        return unsign(v) if v else None

    def account_for(self, session):
        with DIRECTORY.lock:
            return DIRECTORY.accounts.get(session["user"]), \
                DIRECTORY.accounts.get(session["user"], {}).get("ntfy") in DIRECTORY.provisioned

    # -- routes
    def do_GET(self):
        path = urllib.parse.urlparse(self.path)
        if path.path == "/healthz":
            ok = time.time() - DIRECTORY.last_ok < SYNC_INTERVAL * 3
            return self.send(200 if ok else 503, "ok" if ok else "sync stale", "text/plain")
        if path.path == "/login":
            state = secrets.token_urlsafe(24)
            q = urllib.parse.urlencode({"response_type": "code", "client_id": OIDC_CLIENT_ID,
                                        "redirect_uri": f"{PUBLIC_URL}/callback",
                                        "scope": "openid profile email", "state": state})
            return self.redirect(f"{AK_PUBLIC_URL}/application/o/authorize/?{q}",
                                 [self.set_cookie("nfstate", sign({"s": state, "exp": time.time() + 600}), 600)])
        if path.path == "/callback":
            return self.callback(urllib.parse.parse_qs(path.query))
        if path.path == "/logout":
            return self.redirect("/signed-out", [self.set_cookie("nfsession", "", 0)])
        if path.path == "/signed-out":
            return self.send(200, page("Signed out", "<h1>Signed out</h1><p><a href='/'>Sign in again</a></p>"))
        if path.path != "/":
            return self.send(404, page("Not found", "<h1>Not found</h1>"))
        s = self.session()
        if not s:
            return self.redirect("/login")
        account, provisioned = self.account_for(s)
        if not account:
            return self.send(403, page("No account", "<h1>No notifications account</h1><p>Your account is not "
                                       "set up for notifications yet. Try again in a few minutes, or ask an admin.</p>"))
        return self.send(200, account_page(s, account, provisioned))

    def callback(self, q):
        st = unsign(self.cookie("nfstate") or "")
        if not st or not hmac.compare_digest(st["s"], (q.get("state") or [""])[0]) or "code" not in q:
            return self.send(400, page("Sign-in failed", "<h1>Sign-in failed</h1><p><a href='/login'>Try again</a></p>"))
        status, tok = http_json("POST", f"{AK_URL}/application/o/token/", form={
            "grant_type": "authorization_code", "code": q["code"][0],
            "redirect_uri": f"{PUBLIC_URL}/callback",
            "client_id": OIDC_CLIENT_ID, "client_secret": OIDC_CLIENT_SECRET})
        if status != 200 or not tok or "access_token" not in tok:
            log.warning("token exchange failed: HTTP %s", status)
            return self.send(400, page("Sign-in failed", "<h1>Sign-in failed</h1><p><a href='/login'>Try again</a></p>"))
        status, info = http_json("GET", f"{AK_URL}/application/o/userinfo/",
                                 headers={"Authorization": f"Bearer {tok['access_token']}"})
        user = (info or {}).get("preferred_username")
        if status != 200 or not user:
            return self.send(400, page("Sign-in failed", "<h1>Sign-in failed</h1><p><a href='/login'>Try again</a></p>"))
        session = sign({"user": user, "exp": int(time.time()) + SESSION_SECONDS})
        log.info("signed in: %s", user)
        return self.redirect("/", [self.set_cookie("nfsession", session, SESSION_SECONDS),
                                   self.set_cookie("nfstate", "", 0)])

    def do_POST(self):
        if urllib.parse.urlparse(self.path).path != "/password":
            return self.send(404, page("Not found", "<h1>Not found</h1>"))
        s = self.session()
        if not s:
            return self.redirect("/login")
        length = min(int(self.headers.get("Content-Length") or 0), 4096)
        form = urllib.parse.parse_qs(self.rfile.read(length).decode())
        if not hmac.compare_digest((form.get("csrf") or [""])[0], csrf_token(s)):
            return self.send(400, page("Expired", "<h1>This page expired</h1><p><a href='/'>Start again</a></p>"))
        account, provisioned = self.account_for(s)
        if not account:
            return self.redirect("/")
        if provisioned:
            return self.send(200, account_page(s, account, True))
        password = random_password(20)
        status, body = ntfy_admin("PUT", "/v1/users", {"username": account["ntfy"], "password": password})
        if status != 200:
            log.error("set password for %s: HTTP %s %s", account["ntfy"], status, body)
            return self.send(200, account_page(s, account, False, error="the password could not be changed. Try again later."))
        log.info("new password for %s", account["ntfy"])
        return self.send(200, account_page(s, account, False, new_password=password))


def main():
    threading.Thread(target=sync_loop, daemon=True).start()
    srv = ThreadingHTTPServer(("0.0.0.0", int(ENV.get("PORT", "8080"))), Handler)
    log.info("listening on %s, public URL %s", srv.server_address, PUBLIC_URL)
    srv.serve_forever()


if __name__ == "__main__":
    main()
