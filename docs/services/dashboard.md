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
- **Look:** `custom.css` (the "late show" theme: dark background, glass
  cards, a glow in the colours of the season) and `custom.js`. The script
  runs in the browser of the user. It adds the seasonal effects and
  greeting, the **Planned maintenance** panel, and the footer link to this
  repository.

## Planned maintenance

The panel under the header shows each maintenance window that has not
ended. Before the start it shows "In N days". During the window it shows
"In progress". After the end, the window is not shown. With no window, the
panel shows "No maintenance planned".

The list is `maintenance.yaml` at the repository root. The same list
shows on the [status page](status.md#planned-maintenance), so users see
the same windows in the two places. To announce a window:

1. Add it to `maintenance.yaml`:

    ```yaml
    maintenance:
      - title: Server move and new sign-in
        announced: "2026-12-06"   # the day you add it
        start: "2026-12-31"       # all day, in the calendar of the user
        end: "2027-01-02"         # the last day, included
        details: What is offline and what changes.
        link: https://help.nikflix.ca/helpdesk
        linkText: What changes for you
    ```

2. Merge the PR. ArgoCD updates the dashboard: the Argo app `dashboard`
   reads `maintenance.yaml` as a second values file, and Helm writes the
   list into `custom.js`.
3. Run `ansible-playbook playbooks/status_vps.yml` to update the status
   page.

Put quotes around every date. For a window with times, use a full time
with the offset, for example `"2027-02-14T22:00:00-05:00"`. Remove old
windows when you next edit the list. Also tell users with a listmonk
campaign: the panel is not a notification.

## Seasonal effects

The date in the browser of the user selects the season. An event has
priority over the season that it is in.

| Name | Dates | Effect |
|---|---|---|
| `newyear` | Dec 31 - Jan 2 | Fireworks |
| `holidays` | Dec 1 - 30 | Snow |
| `valentine` | Feb 12 - 14 | Hearts |
| `stpat` | Mar 15 - 17 | Clovers |
| `easter` | Good Friday - Easter Monday | Petals |
| `canada` | Jun 29 - Jul 1 | Maple leaves and fireworks |
| `thanksgiving` | Saturday - second Monday of October | Leaves |
| `halloween` | Oct 24 - 31 | Bats |
| `remembrance` | Nov 11 | No animation, muted colours |
| `winter` | Jan 3 - Mar 19 | Light snow |
| `spring` | Mar 20 - Jun 20 | Petals |
| `summer` | Jun 21 - Sep 21 | Fireflies |
| `autumn` | Sep 22 - Nov 30 | Leaves |

- The effects are on a canvas behind the cards. They stop when the tab is
  not visible.
- **Effects: on/off** (bottom left) turns them off. The browser keeps the
  choice. If the device is set to reduce motion, the effects are off until
  the user turns them on.
- To see a season, add `?season=<name>` to the address, for example
  `https://dash.nikflix.ca/?season=halloween`.

## Apps on the page

| Group | Tile | Link |
|---|---|---|
| Watch | Nikflix | `https://nikflix.ca` |
| Watch | Requests | `https://request.nikflix.ca` |
| Watch | Rewind | `https://rewind.nikflix.ca` |
| Read | Books | `https://books.nikflix.ca` |
| Travel | AdventureLog | `https://adventure.nikflix.ca` |
| Games | Switch shop | `https://shop.nikflix.ca` |
| Home | Recipes | `https://recipes.nikflix.ca` |
| Home | Budget | `https://budget.nikflix.ca` |
| Home | AI chat | `https://ai.nikflix.ca` (only members of *Open WebUI Users*; the tile says to ask in Help Desk) |
| Home | Gym | `https://gym.nikflix.ca` (only members of *Gym Users* and Lab Admins; the tile says to ask in Help Desk) |
| Account and help | Nikflix account | `https://auth.nikflix.ca/if/user/` |
| Account and help | Help Desk | `https://help.nikflix.ca/helpdesk` |
| Account and help | Notifications | `https://notify.nikflix.ca/setup` |
| Account and help | Status | `https://status.nikflix.ca` |
| Under the hood (bookmark) | Source code | `https://github.com/nikpcenicni/Nikflix` |
| Under the hood (bookmark) | How it works | `https://pcenicni.dev/Nikflix/` |

To add an app, add a tile to `services.yaml` in the values file. Add only
public `nikflix.ca` apps that every user may open.

## Public name

`dash.nikflix.ca`: NPM proxy host to `http://192.168.10.240:80`
(WebSockets, Force SSL, HSTS, Let's Encrypt). DNS: a Cloudflare `CNAME` record to `nikflix.ca` (DNS only).
