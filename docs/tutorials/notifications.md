# Get notifications (ntfy)

<p class="lead">How to get Nikflix notifications on your phone: updates on
your own Help Desk tickets and media requests, and server news. For
admins: the lab topics, announcements, and how accounts work.</p>

Nikflix sends notifications through **ntfy**, a push-notification server
at **`https://ntfy.nikflix.ca`**. Each kind of notification goes to its
own **topic**. You subscribe to your topics, and the ntfy app shows their
messages.

## For everyone

You already have an ntfy account: every Nikflix account gets one. You
only need its password, and you get it with your Nikflix sign-in.

| Your topic | What arrives |
|---|---|
| Your own topic, `u-` and your username (for example `u-jane_smith`) | Replies on your Help Desk tickets, and when they are resolved or closed. Your media requests: received, approved, declined, available, failed; comments on and updates to issues you reported |
| `nikflix-announcements` | Server news: updates, maintenance windows, planned downtime |

Nobody else can read your topic, and you can read only these two.

### 1. Get your password

1. Open **[notify.nikflix.ca](https://notify.nikflix.ca)** and sign in
   with your Nikflix account (the same as for Help Desk and Requests). It
   is also on the app list at `auth.nikflix.ca`, as **Notifications**.
2. The page shows the server, your ntfy **username** and your topics.
3. Click **Get a new password**. Copy the password: it is shown only
   once. If you lose it, come back and get a new one (phones signed in
   with the old one must then sign in again).

### 2. Get the app and sign in

| Device | Where |
|---|---|
| Android | *ntfy* in Google Play or F-Droid |
| iPhone and iPad | *ntfy* in the App Store |
| Computer | No app: open `https://ntfy.nikflix.ca` in a browser and click **Sign in** |

On a phone, open the app's **Settings** and find the users section
(*Manage users* on Android). Add a user:

| Field | Value |
|---|---|
| Service URL / server | `https://ntfy.nikflix.ca` |
| Username | from the page in step 1 |
| Password | from the page in step 1 |

The server is not the app's default (`ntfy.sh`): type it each time the
app asks for one.

### 3. Subscribe

On your phone, tap the **Subscribe in the app** buttons on the page from
step 1. Or, in the app:

1. Tap **+** (*Subscribe to topic* in the browser).
2. Type the topic name exactly, as the page shows it.
3. On a phone, turn on **Use another server** and type
   `https://ntfy.nikflix.ca`.
4. Tap **Subscribe**.

Do this for both topics. It works anywhere, at home and away. If your
phone is offline for a while, you get the missed messages when it is
back online (ntfy keeps them for 72 hours).

### Make it quieter or louder

- **Mute a topic:** open it and choose *Mute notifications* (or set a
  time). The messages still arrive in the app.
- **Only important messages:** in the topic's settings, set a minimum
  priority. (Admins: approval requests with a problem, and failures,
  are sent with high priority.)
- **Unsubscribe:** open the topic and choose *Unsubscribe*.

### If nothing arrives

| Check | Why |
|---|---|
| Does `https://ntfy.nikflix.ca` open in your phone's browser? | If not, the phone has no internet connection, or the server is down: tell an admin. |
| Is the topic name exact? | Copy it from the page at `notify.nikflix.ca`. `nikflix-announcements`, not `nikflix-announcement`. |
| Did you add the server as `https://ntfy.nikflix.ca`? | With the default `ntfy.sh`, you subscribe to a different, public topic of the same name. If you subscribed with the old address `ntfy.lab.pcenicni.dev`, subscribe again with the new one: on iPhone, only the new address gets instant notifications. |
| Does the app show "unauthorized", or a lock? | Your account cannot read that topic: you can read only your own topic and `nikflix-announcements`. Or the password changed: sign in again. |
| Does the page say "No notifications account"? | New Nikflix accounts get one within 5 minutes. Try again later, or open a Help Desk ticket. |
| Android: are notifications allowed for ntfy, and battery optimization off for it? | Android can stop the app in the background. |

## For admins

### Topics

| Topic | What arrives | Suggested setting |
|---|---|---|
| `lab-approvals` | Help Desk requests that need your approval, their results, failed n8n workflows | Keep loud: you act on these. **Review** opens the approval form |
| `lab-alerts` | Grafana alerts: service down, node not ready, pods restarting, disk almost full, Proxmox node down | Keep loud |
| `lab-argocd` | ArgoCD: sync failed, app degraded | Keep loud |
| `lab-auth` | authentik: configuration errors, failed logins, update notices | Normal |
| `lab-proxmox` | Proxmox VE: backups, replication, updates, fencing | Normal |
| `lab-media` | Sonarr, Radarr, Prowlarr, SABnzbd, Maintainerr, Profilarr: imports, health, failures | Normal, or minimum priority *high* |
| `lab-requests` | Seerr: requests waiting for approval, available, failed, issues | Normal |
| `lab-subtitles` | Bazarr: every downloaded subtitle | Muted: it is busy, and it has its own topic so it can be muted |
| `nikflix-announcements` | Server news that admins send (below). Every user reads it | Normal |
| `u-<username>` | One per user: their own tickets and requests (n8n). Admins read them all, but there is no need to subscribe | - |

Which app sends what, and how it is configured, is in
[`argocd/README.md` → Notifications (ntfy)](https://github.com/nikpcenicni/Nikflix/blob/main/argocd/README.md#notifications-ntfy).

### How accounts work

| Account | Comes from | Reads | Writes |
|---|---|---|---|
| Every active Nikflix account | authentik, through **ntfy-provisioner** | Its own `u-<username>` and `nikflix-announcements` | Nothing |
| `nik` | `ntfy-auth` SopsSecret | Everything (admin) | Everything |
| `gsdavidp` | `ntfy-auth` SopsSecret | Every `lab-*` topic, `nikflix-announcements`, `u-gsdavidp` | Nothing |
| `publisher` | `ntfy-auth` SopsSecret | Nothing | `lab-*` and `u-*`, one token per app |

ntfy has no OIDC sign-in. **ntfy-provisioner**
(`argocd/dev/manifests/ntfy-provisioner/`) fills the gap:

- **Every 5 minutes** it reads authentik (every active, internal account
  that is not a superuser) and creates a missing ntfy account, with read
  access to that user's two topics. When an account is deactivated or
  deleted in authentik, its ntfy account is deleted at the next run.
  Accounts declared in the `ntfy-auth` SopsSecret are never touched.
- **[notify.nikflix.ca](https://notify.nikflix.ca)** signs users in with
  authentik (OIDC, the *Notifications* application) and lets them set a
  new random password, shown once. New accounts start with a password
  nobody knows, so this page is the only way in. Nothing is emailed.

Usernames with characters ntfy does not allow get `_` in their place;
the page shows the result. The topic is `u-` plus the username, with
every character other than letters, digits, `-` and `_` replaced by `_`.

The admin account `nik` can read every topic. Its password is in
`~/.config/ntfy/credentials` on the admin Mac (`NTFY_ADMIN_PASSWORD`), as
is `gsdavidp`'s.

### Send an announcement

Send server news to every user with the admin account. In the ntfy web
app (signed in as `nik`), subscribe to `nikflix-announcements` and use
the message field at the bottom, or:

```sh
source ~/.config/ntfy/credentials
curl -u "$NTFY_ADMIN_USER:$NTFY_ADMIN_PASSWORD" \
  -H "Title: Maintenance on Sunday" -H "Tags: wrench" \
  -d "Nikflix is down from 09:00 to 10:00 for updates." \
  https://ntfy.nikflix.ca/nikflix-announcements
```

To announce it in advance, add `-H "In: 2h"` (or `-H "At: tomorrow, 9am"`):
ntfy sends it later.

### Give an admin reader access

Normal users need nothing: they get their account from authentik. For
someone who should also read the **lab** topics (like `gsdavidp`),
declare the account in the `ntfy-auth` SopsSecret
(`argocd/dev/manifests/secrets/ntfy.yaml`). ntfy creates declared
accounts when it starts, and deletes them when they are removed.

1. **Choose a password** (long and random) and **make its hash**. Type
   the password twice when it asks:

    ```sh
    export KUBECONFIG=development/talos/kubeconfig
    kubectl -n ntfy exec -it deploy/ntfy -- ntfy user hash
    ```

2. **Add the user and their topics** to the secret:

    ```sh
    SOPS_AGE_KEY_FILE=~/.config/sops/age/keys.txt \
      sops argocd/dev/manifests/secrets/ntfy.yaml
    ```

    Add to the end of each line, after a comma (no spaces):

    | Key | Add | Means |
    |---|---|---|
    | `NTFY_AUTH_USERS` | `,jane:<hash>:user` | Account `jane`, normal user (not admin) |
    | `NTFY_AUTH_ACCESS` | `,jane:lab-*:ro,jane:nikflix-announcements:ro,jane:u-jane:ro` | `jane` may only **read** the lab topics, announcements and her own topic |

    `ro` is read-only, `wo` write-only, `rw` both. A `*` matches many
    topics. A declared account replaces the one from authentik, so give
    it the user's own topic and the announcements too.

3. **Commit it in a pull request.** After ArgoCD syncs the secret,
   restart ntfy so it reads the new accounts (notifications pause for a
   few seconds):

    ```sh
    kubectl -n ntfy rollout restart deploy/ntfy
    ```

4. **Give them the password** in a password manager share, not in a chat
   message. The notify page cannot change a declared account's password.

To take this access away, remove their entries, commit, and restart
ntfy. If they still have an authentik account, ntfy-provisioner gives
them a normal account again at its next run.

### Addresses

| Address | Use |
|---|---|
| `https://ntfy.nikflix.ca` | Everyone, from anywhere. Phones, browsers. The server's base URL |
| `https://ntfy.lab.pcenicni.dev` | Home network and VPN only. Same server; you can still use it in a browser |
| `http://ntfy.ntfy.svc.cluster.local` | Apps in the cluster, to publish |
| `https://notify.nikflix.ca` | The self-service page (ntfy-provisioner) |

The public address accepts only signed-in users: anonymous access is
denied, nobody can sign up, and ntfy limits the requests from each
client address, which slows down password guessing. Passwords from the
notify page are random and 20 characters long.

### Send a test message

To check a topic and a phone, send a message with the admin account:

```sh
source ~/.config/ntfy/credentials
curl -u "$NTFY_ADMIN_USER:$NTFY_ADMIN_PASSWORD" \
  -H "Title: Test" -d "Test message, you can ignore it." \
  https://ntfy.nikflix.ca/lab-approvals
```

Apps send with their own tokens instead (`NTFY_AUTH_TOKENS`, one per
app). To connect a new app, see the README section linked above.
