# Get notifications (ntfy)

<p class="lead">How to get the lab's push notifications on your phone or
in a browser, and how an admin gives someone access.</p>

The lab sends its notifications to **ntfy**, a small push-notification
server at **`https://ntfy.nikflix.ca`**. Each kind of notification
goes to its own **topic**, for example `lab-approvals`. You subscribe to
the topics you want, and the ntfy app shows their messages.

!!! info "Before you start"
    - **You need an ntfy account.** The server does not allow anonymous
      access. An admin makes your account and tells you which topics you
      can read (see [Give someone access](#give-someone-access)).
    - **It works anywhere.** `ntfy.nikflix.ca` is reachable from the
      internet, at home and away. If your phone is offline for a while,
      you get the missed messages when it is online again (ntfy keeps
      them for 72 hours).

## For everyone: subscribe

### 1. Get the app

| Device | Where |
|---|---|
| Android | *ntfy* in Google Play or F-Droid |
| iPhone and iPad | *ntfy* in the App Store |
| Computer | No app: open `https://ntfy.nikflix.ca` in a browser |

### 2. Sign in

The app must know your account for this server. The ntfy server's
address is not the app's default (`ntfy.sh`), so type it each time the
app asks for a server.

- **Phone:** open the app's **Settings** and find the users section
  (*Manage users* on Android). Add a user:

    | Field | Value |
    |---|---|
    | Service URL / server | `https://ntfy.nikflix.ca` |
    | Username | from your admin |
    | Password | from your admin |

- **Browser:** open `https://ntfy.nikflix.ca` and click **Sign in**.

### 3. Subscribe to a topic

1. Tap **+** (*Subscribe to topic* in the browser).
2. Type the topic name exactly, for example `lab-approvals`.
3. On a phone, turn on **Use another server** and type
   `https://ntfy.nikflix.ca`. (The browser uses its own server
   already.)
4. Tap **Subscribe**.

Do this once for each topic. To test, ask your admin to send a test
message, or wait for the next real one.

### Make it quieter or louder

- **Mute a topic:** open it and choose *Mute notifications* (or set a
  time). The messages still arrive in the app.
- **Only important messages:** in the topic's settings, set a minimum
  priority. Approval requests with a problem, and failures, are sent
  with high priority.
- **Unsubscribe:** open the topic and choose *Unsubscribe*.

### If nothing arrives

| Check | Why |
|---|---|
| Does `https://ntfy.nikflix.ca` open in your phone's browser? | If not, the phone has no internet connection, or the server is down: tell an admin. |
| Is the topic name exact? | `lab-approvals`, not `lab-approval` or `Lab-Approvals`. |
| Did you add the server as `https://ntfy.nikflix.ca`? | With the default `ntfy.sh`, you subscribe to a different, public topic of the same name. If you subscribed with the old address `ntfy.lab.pcenicni.dev`, subscribe again with the new one: on iPhone, only the new address gets instant notifications. |
| Does the app show "unauthorized" or a lock? | Your account cannot read that topic. Ask an admin. |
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

Which app sends what, and how it is configured, is in
[`argocd/README.md` → Notifications (ntfy)](https://github.com/nikpcenicni/Nikflix/blob/main/argocd/README.md#notifications-ntfy).

### Your account

The admin account is **`nik`**. It can read every topic. Its password is
in `~/.config/ntfy/credentials` on the admin Mac
(`NTFY_ADMIN_PASSWORD`). Sign in with it as in
[step 2](#2-sign-in), then subscribe to the topics above.

Accounts that can read today:

| Account | Reads | Role |
|---|---|---|
| `nik` | Everything | Admin |
| `gsdavidp` | Every `lab-*` topic (read-only) | User |

The `publisher` account can only send, to `lab-*` topics, with one token
per app. Passwords are in `~/.config/ntfy/credentials` on the admin Mac.

### Give someone access

Accounts are not made in the ntfy web app. They are declared in the
`ntfy-auth` SopsSecret (`argocd/dev/manifests/secrets/ntfy.yaml`), and
ntfy creates them when it starts. A user who is not in the secret is
deleted at the next start.

1. **Choose a username and a password.** Use a long, random password.
2. **Make the password hash.** ntfy makes it for you. Type the password
   twice when it asks:

    ```sh
    export KUBECONFIG=development/talos/kubeconfig
    kubectl -n ntfy exec -it deploy/ntfy -- ntfy user hash
    ```

3. **Add the user and their topics** to the secret:

    ```sh
    SOPS_AGE_KEY_FILE=~/.config/sops/age/keys.txt \
      sops argocd/dev/manifests/secrets/ntfy.yaml
    ```

    Add to the end of each line, after a comma (no spaces):

    | Key | Add | Means |
    |---|---|---|
    | `NTFY_AUTH_USERS` | `,jane:<hash>:user` | Account `jane`, normal user (not admin) |
    | `NTFY_AUTH_ACCESS` | `,jane:lab-requests:ro` | `jane` may only **read** `lab-requests` |

    Add one `NTFY_AUTH_ACCESS` entry per topic. `ro` is read-only, `wo`
    write-only, `rw` both. A `*` matches many topics: `lab-*` is every
    lab topic. Give read access only to the topics the person needs.

4. **Commit it in a pull request.** After ArgoCD syncs the secret,
   restart ntfy so it reads the new accounts (notifications pause for a
   few seconds):

    ```sh
    kubectl -n ntfy rollout restart deploy/ntfy
    ```

5. **Tell the person** the server address, their username and password
   (in a password manager share, not in a chat message), their topics,
   and send them this page.

### Take access away

Remove the user's entries from `NTFY_AUTH_USERS` and `NTFY_AUTH_ACCESS`,
commit, and restart ntfy as above. The account is deleted at the
restart, and their app can no longer read anything.

### Addresses

| Address | Use |
|---|---|
| `https://ntfy.nikflix.ca` | Everyone, from anywhere. Phones, browsers. The server's base URL |
| `https://ntfy.lab.pcenicni.dev` | Home network and VPN only. Same server; you can still use it in a browser |
| `http://ntfy.ntfy.svc.cluster.local` | Apps in the cluster, to publish |

The public address accepts only signed-in users: anonymous access is
denied, nobody can sign up, and ntfy limits the requests from each
client address, which slows down password guessing. Use long, random
passwords for every account.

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
