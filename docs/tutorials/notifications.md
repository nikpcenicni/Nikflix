# Get notifications (Gotify)

<p class="lead">How to get Nikflix notifications on your phone: updates on
your own Help Desk tickets and media requests, and server news. For
admins: lab alerts, announcements, and how it fits together.</p>

Nikflix sends notifications through **Gotify**, a push-notification server
at **`https://gotify.nikflix.ca`**. You sign in with your Nikflix account.

## For everyone

### 1. Set up, once

1. Open **[notify.nikflix.ca](https://notify.nikflix.ca)** and click
   **Sign in with Nikflix** (the same account as for Help Desk and
   Requests). It is also on the app list at `auth.nikflix.ca`, as
   **Notifications**.
2. The page says **You are set up**. It has added an application named
   **Nikflix** to your Gotify account. Everything for you arrives there.
3. Click **Send me a test notification** after step 2 below, to check
   your phone.

| You get | When |
|---|---|
| Replies on your Help Desk tickets | An agent replies, or your ticket is resolved or closed |
| Your media requests | Received, approved, declined, available, failed; comments and updates on issues you reported |
| Server news | Updates, maintenance windows, planned downtime |

Nobody else gets your notifications.

### 2. Get the app

=== "Android"

    1. Install **Gotify** (Google Play or F-Droid).
    2. Server: `https://gotify.nikflix.ca`.
    3. Tap **Login with Nikflix** and sign in.

=== "iPhone and iPad"

    Gotify has no official iOS app. Use **iGotify** (App Store), which
    gets real push notifications through Apple.

    1. Install **iGotify**.
    2. Gotify server: `https://gotify.nikflix.ca`. Sign in with Nikflix.
    3. When it asks for the **notification assistant** (iGotify
       Assistant), enter `https://igotify.nikflix.ca`.

=== "Computer"

    Open [gotify.nikflix.ca](https://gotify.nikflix.ca) and sign in with
    Nikflix. Allow notifications in the browser if you want pop-ups.

### Make it quieter or louder

In the Gotify app, open the **Nikflix** application to see past messages
or delete them. Notification sound and importance are set by your phone's
notification settings for the app.

### If nothing arrives

| Check | Why |
|---|---|
| Does [notify.nikflix.ca](https://notify.nikflix.ca) say **You are set up**? | If not, click **Set up again**. Deleting the *Nikflix* application in Gotify also needs this. |
| Does the test notification arrive? | If not, but it shows in the Gotify web page, the phone app is not signed in or not allowed to notify. |
| iPhone: did you enter the notification assistant? | Without `https://igotify.nikflix.ca`, iGotify shows messages only when it is open. |
| Android: is battery optimization off for Gotify? | Android can stop the app in the background. |

## For admins

### How it fits together

```mermaid
flowchart LR
  subgraph lab ["Gotify user 'lab' (built-in admin)"]
    G["Grafana"]; A["ArgoCD"]; K["authentik"]; M["Media / Subtitles / Requests"]; P["Proxmox"]; AP["Approvals (n8n)"]; AN["Announcements"]
  end
  B["gotify-bridge"]
  lab -->|"read every 5 s"| B
  B -->|"lab apps"| ADM["each admin's 'Lab alerts' app"]
  B -->|"Announcements"| USR["each user's 'Nikflix' app"]
  N8N["n8n: ticket and request updates"] -->|"API"| B
  B --> USR
  USR & ADM --> PH["phones: Gotify app / iGotify via igotify.nikflix.ca"]
```

- **Gotify** (`gotify.nikflix.ca`, LAN `gotify.lab.pcenicni.dev`) signs
  users in with authentik (OIDC, application *Notifications*, slug
  `gotify`). Accounts are created at the first sign-in. Members of
  **authentik Admins** and **Lab Admins** are Gotify admins.
- **Gotify shows each user only their own applications**, and nobody can
  create an application in someone else's account. So the lab senders
  post to applications of the built-in admin **`lab`**, and
  **gotify-bridge** copies each message to the people who should get it:
    - lab applications → every admin's **Lab alerts** application, with
      `[Grafana]`, `[ArgoCD]`, … before the title;
    - **Announcements** → every user's **Nikflix** application;
    - personal updates from n8n → that user's **Nikflix** application.
- **notify.nikflix.ca** is the bridge's setup page. It signs the user in
  through Gotify's own OIDC flow for native apps, which gives it a Gotify
  client for that user. With it the bridge creates **Nikflix** (and **Lab
  alerts** for admins), keeps only those application tokens, and deletes
  the client again.
- **iGotify Notification Assistant** (`igotify.nikflix.ca`) pushes to
  iPhones through Apple's APNs, using the SecNtfy service of the iGotify
  author. The message is end-to-end encrypted on that path.

Users who never open the setup page get nothing: the bridge has no
application to send to. Admins only get lab alerts after they set up too.

### Lab senders

| Gotify application (user `lab`) | Sender | Default priority |
|---|---|---|
| Grafana | Grafana alerting, contact point `gotify` | 8 |
| ArgoCD | ArgoCD notifications: sync failed, app degraded | 8 |
| authentik | authentik notification rule `nikflix-notify-ntfy`, transport `gotify` | 8 |
| Approvals | n8n: Help Desk requests that need approval, results, failed workflows | 8 |
| Proxmox | Proxmox VE (Ansible `playbooks/notifications.yml`) | 5 |
| Media | Sonarr, Radarr (and anime), Prowlarr, SABnzbd, Maintainerr | 5 |
| Requests | Seerr (admin notifications) | 5 |
| Announcements | Admins: server news for every user | 5 |
| Subtitles | Bazarr (and anime) | 2 |

Priorities: 8 and up is urgent, 4–7 normal, 1–3 quiet. A sender that sends
no priority (Grafana) gets the application's default.

The tokens are in the `gotify-senders` SopsSecret
(`argocd/dev/manifests/secrets/gotify-senders.yaml`; the full set is the
`gotify/gotify-lab-tokens` Secret). Gotify shows a token only when the
application is created. To make new ones (this breaks the old ones), run
`scripts/gotify/recreate_lab_apps.py` in the gotify-bridge pod, write the
tokens into the SopsSecrets, and set them again in the media apps and
Proxmox.

### Send an announcement

Send server news to every set-up user with the **Announcements** token:

```sh
export KUBECONFIG=development/talos/kubeconfig
TOKEN=$(kubectl -n gotify get secret gotify-lab-tokens -o jsonpath='{.data.ANNOUNCEMENTS}' | base64 -d)
curl -s -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"title": "Maintenance on Sunday", "message": "Nikflix is down from 09:00 to 10:00 for updates.", "priority": 5}' \
  https://gotify.lab.pcenicni.dev/message
unset TOKEN
```

The bridge sends it to every user within a few seconds. It shows in the
`lab` account as well.

### The `lab` account

`lab` is Gotify's built-in admin. Its password is
`GOTIFY_DEFAULTUSER_PASS` in `argocd/dev/manifests/secrets/gotify.yaml`.
Use it only when authentik sign-in is broken, or to look at what the lab
senders sent.

### Addresses

| Address | Use |
|---|---|
| `https://gotify.nikflix.ca` | Gotify for everyone: apps, browsers |
| `https://igotify.nikflix.ca` | iGotify notification assistant (iPhones) |
| `https://notify.nikflix.ca` | Setup page (gotify-bridge) |
| `https://gotify.lab.pcenicni.dev` | Gotify on the LAN; Proxmox posts here |
| `http://gotify.gotify.svc.cluster.local` | Senders in the cluster |
| `http://gotify-bridge.gotify.svc.cluster.local:8081` | n8n's personal-notification API (not public) |

The public names come in through Nginx Proxy Manager (WebSockets on for
`gotify` and `igotify`). Gotify and the setup page accept only signed-in
users; the bridge's API port is not on the Ingress.
