# Notifications (Gotify)

<p class="lead">How Nikflix push notifications work: Gotify with authentik
sign-in, the setup page, the bridge that fans messages out, and the lab
senders. For admins.</p>

!!! info "User setup is in Help Desk"
    The steps for users (sign in, install Gotify or iGotify, test) are the
    Help Desk article **Getting notifications on your phone** (category
    *Getting started*, visible to signed-in users only). This page is the
    architecture and admin side.

## Architecture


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
  USR & ADM --> PH["phones: Gotify app / iGotify via inotify.nikflix.ca"]
```

- **Gotify** (`notify.nikflix.ca`, LAN `gotify.lab.pcenicni.dev`) signs
  users in with authentik (OIDC, application *Notifications*, slug
  `gotify`). Accounts are created at the first sign-in. Members of
  **authentik Admins** and **Lab Admins** are Gotify admins.
- **Gotify shows each user only their own applications**, and nobody can
  create an application in someone else's account. So the lab senders
  post to applications of the built-in admin **`lab`**, and
  **gotify-bridge** copies each message to the people who should get it:
    - lab applications → the admin's application for the stream's group,
      **Lab: Media**, **Lab: Infrastructure** or **Lab: Accounts &
      automation**, with the stream's tag (`[Grafana]`, `[Media:
      downloads]`, …) before the title;
    - **Announcements** → every user's **Nikflix** application;
    - personal updates from n8n → that user's **Nikflix** application.
- Every message belongs to a **stream**, and each user chooses per stream
  how it reaches them (see [Streams and levels](#streams-and-levels)).
- **notify.nikflix.ca/setup** is the bridge's setup page. It signs the user in
  through Gotify's own OIDC flow for native apps, which gives it a Gotify
  client for that user. With it the bridge creates **Nikflix** (and the
  three **Lab: …** applications for admins), keeps only those application
  tokens, and deletes the client again. Admins who set up before the
  groups existed (2026-12-06) keep getting lab alerts in their old **Lab
  alerts** application until they sign in to the setup page again; after
  that they can delete *Lab alerts*.
- **iGotify Notification Assistant** (`inotify.nikflix.ca`) pushes to
  iPhones through Apple's APNs, using the SecNtfy service of the iGotify
  author. The message is end-to-end encrypted on that path.

Users who never open the setup page get nothing: the bridge has no
application to send to. Admins only get lab alerts after they set up too.

!!! note "Setup first, and several sign-ins"
    - **Do `/setup` before the first app sign-in.** Tell users to open
      `notify.nikflix.ca/setup` before they sign in to the Gotify or
      iGotify app for the first time. The setup page creates their
      *Nikflix* application, which is where everything arrives.
    - **Several sign-ins are normal.** The setup page, the app and the web
      UI each run their own authentik sign-in, and Gotify asks authentik
      to always show the sign-in form (`GOTIFY_OIDC_PROMPT` defaults to
      `login`). So users may sign in two or three times, sometimes twice
      in a row, before it completes. The Help Desk article says so.

## Streams and levels

The bridge puts every message in a stream. The streams are in
`argocd/dev/manifests/gotify/streams.json`: a lab message gets the first
stream whose lab application matches and whose title pattern (if it has
one) matches its title. Personal notifications from n8n name their stream
(`my-tickets`, `my-requests`).

Each admin group has its own Gotify application (`groups` in
`streams.json`). On iPhone, the iGotify Notification Assistant (server
side) pushes every message, whatever its priority: it has no filter. The
iGotify app has per-application settings instead: *Apps* → the
application → *Notification Settings* (*Show Notification*, *At
Priority*). Use them, or set the stream to **Off**, to quiet an
application on iPhone; see
[Troubleshooting](#troubleshooting-no-notifications-on-an-iphone).
Silent and Low work as described below on the Gotify Android app.

On the setup page (**Choose your notifications**) each user picks a level
per stream. Users see the *Nikflix* streams; admins also see the lab
streams. A stream nobody changed uses its default.

| Level | Gotify priority | What the phone does |
|---|---|---|
| Off | not sent | nothing |
| Silent | 0 | in the app, no alert |
| Low | 2 | in the notification list, no sound |
| Normal | 5 | normal notification |
| Urgent | 8 | high-priority notification |
| Sender's priority | as sent | as the sender chose (Grafana, ArgoCD, Status) |

The phone column is for the Gotify Android app. On iPhone, iGotify
decides how each priority alerts.

| Group | Stream | Matches | Default |
|---|---|---|---|
| Nikflix (everyone) | Announcements | Announcements | Normal |
| | My Help Desk tickets | n8n, `my-tickets` | Normal |
| | My media requests | n8n, `my-requests` | Normal |
| Media (admins) | Needs attention | Media: manual interaction, failed, unsafe, needs a look, error | Normal |
| | Health checks | Media: health check | Low |
| | Downloads and imports | Media: downloaded, imported, upgraded, import fixed | Silent |
| | Grabs | Media: grabbed | Silent |
| | Library changes | Media: added, renamed, deleted, collection | Silent |
| | Other media messages | the rest of Media | Low |
| | New requests and issues | Requests: new request, pending, issue | Normal |
| | Request updates | the rest of Requests | Low |
| | Subtitles | Subtitles | Silent |
| Infrastructure (admins) | Grafana: resolved | Grafana: `[RESOLVED…` | Low |
| | Grafana: firing | the rest of Grafana | Sender's |
| | ArgoCD | ArgoCD | Sender's |
| | Status page | Status | Sender's |
| | Proxmox | Proxmox | Normal |
| Accounts and automation (admins) | Approvals needed | Approvals: `Approve:…` | Urgent |
| | Failed workflows | Approvals: `n8n failed…` | Urgent |
| | Approval results | the rest of Approvals | Low |
| | authentik | authentik | Sender's |
| | Other lab senders | any other lab application | Normal |

To add or split a stream, edit `streams.json` (keep the specific streams
before the catch-all of the same application) and merge: the bridge
restarts with the new ConfigMap. Users' choices are in the bridge's
database (`prefs` table); a removed stream's choices are ignored.

## Lab senders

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
| Status | Gatus on the status VPS | 8 |

These are the priorities the senders send. What each person receives is
set by their level for the stream (see [Streams and levels](#streams-and-levels));
*Sender's priority* passes these through. A sender that sends no priority
(Grafana) gets the application's default.

The tokens are in the `gotify-senders` SopsSecret
(`argocd/dev/manifests/secrets/gotify-senders.yaml`; the full set is the
`gotify/gotify-lab-tokens` Secret). Gotify shows a token only when the
application is created. To make new ones (this breaks the old ones), run
`scripts/gotify/recreate_lab_apps.py` in the gotify-bridge pod, write the
tokens into the SopsSecrets, and set them again in the media apps and
Proxmox.

## Where each sender is set

| Lab application | Sender | How it is set |
|---|---|---|
| Grafana | Grafana alerting | `argocd/dev/values/kube-prometheus-stack-values.yaml` (`grafana.alerting`): contact point `gotify`, a webhook to `/message` (Gotify reads the webhook's `title` and `message`), policy and *Lab alerts* rules |
| ArgoCD | ArgoCD notifications | `argocd/dev/manifests/argocd-config/argocd-config.yaml` (`argocd-notifications-cm`): webhook `gotify`, sync failures and Degraded health of every Application |
| authentik | authentik | Blueprint `notifications.yaml` in `argocd/dev/values/authentik-values.yaml`: transport `gotify` (body and Bearer header mappings), rule `nikflix-notify-ntfy` for `authentik Admins` |
| Approvals | n8n | Approval requests, results, failed workflows (`scripts/n8n/build_workflows.py`) |
| Media | Sonarr, Radarr (and anime), Prowlarr | *Settings → Connect → Gotify*, server `http://gotify.gotify.svc.cluster.local`, same events as before |
| Media | SABnzbd | *Config → Notifications → Apprise*, `gotify://gotify.gotify.svc.cluster.local/<token>` |
| Media | Maintainerr | *Settings → Notifications*, agent Gotify, linked to the rules |
| Media | Profilarr | *Settings → Notifications* (set by hand) |
| Subtitles | Bazarr (and anime) | *Settings → Notifications*, Apprise provider Gotify |
| Requests | Seerr | *Settings → Notifications → Gotify*: pending, auto-approved, available, failed, issue created |
| Proxmox | Proxmox VE | `ansible/playbooks/notifications.yml` (Gotify target), `GOTIFY_PROXMOX_TOKEN` |
| Announcements | Admins | See [Send an announcement](#send-an-announcement) |

The media apps' settings are in their own databases, not in git. After
rebuilding one, set its Gotify connection again with the token from the
`gotify-lab-tokens` Secret.

## Personal notifications

Personal notifications (Help Desk replies and status, Seerr request and
issue updates) come from n8n: Frappe webhooks `n8n: Ticket reply` and `n8n:
Ticket status`, and Seerr's webhook (*Settings → Notifications → Webhook* to
`http://n8n.n8n.svc.cluster.local:5678/webhook/seerr-request-update`,
header `X-Nikflix-Secret`). n8n finds the person and sends through
gotify-bridge's API.

## Not connected

qBittorrent, Harbor, Vikunja, Homepage.

## Send an announcement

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

## Troubleshooting: no notifications on an iPhone

First find out whether the server sent the push. Each message goes
Gotify → iGotify Notification Assistant → SecNtfy → Apple → the phone.

```sh
export KUBECONFIG=development/talos/kubeconfig
kubectl -n gotify logs deploy/igotify --since=15m | grep -E "Message received|SecNtfy response"
```

- `Message received` and then `SecNtfy response ... "Message is sent!"`
  for the message: the server side works. The problem is on the phone,
  see below.
- No `Message received`: the message did not reach the user's Gotify
  account. Check the bridge log (`kubectl -n gotify logs
  deploy/gotify-bridge`) and the user's level for the stream on the setup
  page (*Off* is not sent).

On the phone, in this order:

1. **In iGotify, check each application's notification settings:**
   *Apps* → the application (*Nikflix*, *Lab: Media*, …) → *Notification
   Settings*. **Turn off *Show Notification*.** With it on, pushes that
   the server sent did not appear on the phone; turning it off fixed it
   (2026-12-06). The same screen has *At Priority* (a priority number,
   0 by default) and *Show Abbreviation*. These are per application, so
   set them on every application.
2. iOS *Settings → Notifications → iGotify*: notifications allowed, with
   banners and sounds. A reinstall or reset of iGotify can turn this off.
3. No Focus mode or scheduled summary holds iGotify back.
4. Send a test from the setup page (**Send me a test notification**).

Old iPhone registrations stay in the assistant after a reinstall: its log
then shows `Connecting` for several `client=gtfy...` values, and the user's
Gotify *Clients* list has old iOS clients. They can cause duplicate or
missing pushes. Delete the old clients in Gotify (*Clients*), not the one
the phone uses now.

## The `lab` account

`lab` is Gotify's built-in admin. Its password is
`GOTIFY_DEFAULTUSER_PASS` in `argocd/dev/manifests/secrets/gotify.yaml`.
Use it only when authentik sign-in is broken, or to look at what the lab
senders sent.

## Addresses

| Address | Use |
|---|---|
| `https://notify.nikflix.ca` | Gotify for everyone: apps, browsers |
| `https://notify.nikflix.ca/setup` | Setup page (gotify-bridge), under the same host |
| `https://inotify.nikflix.ca` | iGotify notification assistant (iPhones) |
| `https://gotify.lab.pcenicni.dev` | Gotify on the LAN; Proxmox posts here |
| `http://gotify.gotify.svc.cluster.local` | Senders in the cluster |
| `http://gotify-bridge.gotify.svc.cluster.local:8081` | n8n's personal-notification API (not public) |

The public names come in through Nginx Proxy Manager (WebSockets on for
`notify` and `inotify`). Traefik sends `notify.nikflix.ca/setup` to the
bridge and the rest of the host to Gotify. Gotify and the setup page accept only signed-in
users; the bridge's API port is not on the Ingress.

The authentik provider *Notifications* (slug `gotify`) has redirect URIs
for the web app, the Android app (`gotify://oidc/callback`), the iGotify
app (`igotify://…`) and the setup page. Gotify makes members of
`authentik Admins` and `Lab Admins` admins through
`GOTIFY_OIDC_GROUPS_ADMIN`.
