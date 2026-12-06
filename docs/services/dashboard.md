# Dashboard

<p class="lead">The users' dashboard at <code>dash.nikflix.ca</code>: one
page with every public Nikflix app. For admins.</p>

Users' guide: the Help Desk article *Welcome: what you can use* and *Signing in to your account* (Help Desk knowledge base, signed-in users only).


## How it works

```mermaid
flowchart LR
  U["User"] --> NPM["Nginx Proxy Manager<br/>dash.nikflix.ca"] --> T["Traefik"]
  T -->|"forward-auth"| O["Nikflix outpost<br/>(authentik proxy)"]
  O -->|"not signed in"| AK["auth.nikflix.ca login"]
  T --> H["Homepage<br/>(dashboard namespace)"]
```

- **App:** a second Homepage (`ghcr.io/gethomepage/homepage`), Argo
  Application `dashboard`, values `argocd/dev/values/dashboard-values.yaml`.
  The admin dashboard (`dash.lab.pcenicni.dev`, Application `homepage`) is
  separate.
- **Sign-in:** authentik forward-auth. Application **Dashboard** (slug
  `dashboard`, group *Apps*), proxy provider **Dashboard**
  (`forward_single`). Every Nikflix user may open it: there is no policy
  binding. **Sign out** (top of the page) ends the dashboard session.
- **Outpost:** **Nikflix outpost**
  (`argocd/dev/manifests/authentik-outpost/nikflix.yaml`). It sends
  browsers to `auth.nikflix.ca`. The media outpost cannot do this: it
  sends them to the LAN-only `auth.lab.pcenicni.dev`. Its token is the
  SopsSecret `authentik-outpost-nikflix-token`. Add other public
  forward-auth apps to this outpost.
- **Network:** the pod has no egress except DNS, so it calls no app. The
  tiles are plain links. The **Status** tile goes to
  [`status.nikflix.ca`](status.md).

## Apps on the page

| Group | Tile | Link |
|---|---|---|
| Watch | Nikflix | `https://nikflix.ca` |
| Watch | Requests | `https://request.nikflix.ca` |
| Watch | Rewind | `https://rewind.nikflix.ca` |
| Read | Books | `https://books.nikflix.ca` |
| Account and help | Nikflix account | `https://auth.nikflix.ca/if/user/` |
| Account and help | Help Desk | `https://help.nikflix.ca/helpdesk` |
| Account and help | Notifications | `https://notify.nikflix.ca/setup` |
| Account and help | Status | `https://status.nikflix.ca` |

To add an app, add a tile to `services.yaml` in the values file. Add only
public `nikflix.ca` apps that every user may open.

## Public name

`dash.nikflix.ca`: NPM proxy host to `http://192.168.10.240:80`
(WebSockets, Force SSL, HSTS, Let's Encrypt). DNS: a Cloudflare `CNAME` record to `nikflix.ca` (DNS only).
