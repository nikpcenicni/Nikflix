# Services

<p class="lead">The services that household users sign in to, how they
reach them, and where each one is documented: the admin page on this
site, and the user article in Help Desk.</p>

!!! info "Two sets of documentation"
    - **This site** (public) explains how each service is built and run.
      It is for admins.
    - **The Help Desk knowledge base** at `help.nikflix.ca` (signed-in
      users only) tells users how to use each service. This site names
      those articles by title. It does not copy their steps.

    See [Writing the docs](../reference/writing-docs.md) for which
    content goes where.

## User services

| Service | Public address | LAN address | Users sign in with | Admin page | Help Desk articles |
|---|---|---|---|---|---|
| **Nikflix** (Jellyfin) | `nikflix.ca` | - | Nikflix account, through Jellyfin's LDAP plugin (group **Jellyfin Users**) | [Identity: Jellyfin LDAP](identity.md#jellyfin-ldap) | *Watching on Nikflix (Jellyfin)*, *Recommended Jellyfin apps* |
| **Requests** (Seerr) | `request.nikflix.ca` | `seerr.lab.pcenicni.dev` | Jellyfin account | [Media stack settings: Seerr](media-stack.md#seerr) | *Requesting a show or movie* |
| **Rewind** (Rewindarr) | `rewind.nikflix.ca` | `rewind.lab.pcenicni.dev` | Jellyfin account, or Jellyfin Quick Connect | [Media stack settings: Rewindarr](media-stack.md#rewindarr) | *Your watch stats and Rewind* |
| **Help Desk** (Frappe Helpdesk) | `help.nikflix.ca` | `helpdesk.lab.pcenicni.dev` | authentik only (OIDC) | [Help Desk](help-desk.md), [Help Desk requests](help-desk-requests.md) | *Getting help: opening a ticket*, *Account requests: app access, sign-in help and changes*, *Inviting someone to Nikflix*, *Family groups* |
| **Notifications** (Gotify) | `notify.nikflix.ca`, `inotify.nikflix.ca` | `gotify.lab.pcenicni.dev` | authentik (OIDC) | [Notifications](notifications.md) | *Getting notifications on your phone* |
| **Books** (BookOrbit) | `books.nikflix.ca` | - | authentik (OIDC) | [Books](books.md) | *Reading books and listening to audiobooks* |
| **AdventureLog** | `adventure.nikflix.ca` | - | authentik only (OIDC) | [AdventureLog](adventurelog.md) | *Logging your trips with AdventureLog* |
| **Switch shop** (Aerofoil) | `shop.nikflix.ca` | - | Its own account, made by n8n after an *Access to an app* request | [Aerofoil](aerofoil.md) | *Installing Switch games from the shop with CyberFoil* |
| **Recipes** (Mealie) | `recipes.nikflix.ca` | - | authentik only (OIDC) | [Household apps](household-apps.md#mealie) | *Recipes, budgets and AI chat* |
| **Budget** (Actual) | `budget.nikflix.ca` | - | authentik only (OpenID) | [Household apps](household-apps.md#actual-budget) | *Recipes, budgets and AI chat* |
| **AI chat** (Open WebUI) | `ai.nikflix.ca` | - | authentik only (OIDC), group **Open WebUI Users** (*Access to an app*, *AI chat*) | [Household apps](household-apps.md#open-webui) | *Recipes, budgets and AI chat* |
| **Dashboard** (Homepage) | `dash.nikflix.ca` | - | authentik (forward-auth) | [Dashboard](dashboard.md) | *Welcome: what you can use*, *Signing in to your account* |
| **Status** (Gatus) | `status.nikflix.ca` | - | - (public, read-only) | [Status page](status.md) | *Is Nikflix down? Checking the status page* |
| **Nikflix account** (authentik) | `auth.nikflix.ca` | `auth.lab.pcenicni.dev` | - | [Identity (authentik)](identity.md) | *Welcome: what you can use*, *Signing in to your account*, *Changing or resetting your password* |

One Nikflix account (authentik) works for every service in the table.
Jellyfin checks the password through authentik's LDAP outpost. Seerr and
Rewindarr check it through Jellyfin.

## How users reach a service

```mermaid
flowchart LR
    U["User on the internet"] --> CF["Cloudflare DNS<br/>nikflix.ca names<br/>(cf-ddns keeps the WAN IP current)"]
    CF --> NPM["Nginx Proxy Manager<br/>DMZ, VLAN 60"]
    NPM -->|"nikflix.ca"| JF["Jellyfin<br/>Mac Mini"]
    NPM -->|"auth, help, request,<br/>rewind, notify, inotify,<br/>news, books,<br/>adventure, shop,<br/>recipes, budget, ai,<br/>netbird"| T["Traefik<br/>192.168.10.240"]
    T --> APPS["Cluster apps"]
    L["User on the LAN"] -->|"Pi-hole sends the same names<br/>to the DMZ proxy"| NPM
```

Each public name is set by hand in three places: a Cloudflare record, a
Nginx Proxy Manager proxy host, and a Pi-hole record. Traefik's side is
in git, in `argocd/dev/manifests/ingress-apps/public-nikflix-ca.yaml`
(the Gotify, listmonk and BookOrbit names are in their own app folders). For the full
list and the firewall rules, see
[Public cluster apps on nikflix.ca](../reference/networking.md#public-cluster-apps-on-nikflixca).

## Admin services

All other web apps are on `*.lab.pcenicni.dev`. They are LAN only (or
through a VPN), and most need the **Lab Admins** group. The full
list, with the sign-in method of each, is in
[Apps](../current/apps.md). Three admin services have their own page:
[Homepage](homepage.md) (the admin dashboard),
[Automation (n8n)](automation.md) (the workflows behind Help Desk
requests, Seerr requests and personal notifications), and
[Remote access (NetBird)](netbird.md).

NetBird has a public name, `netbird.nikflix.ca`, but it is not a user
service. Only members of the authentik groups *NetBird Users* and
*NetBird Admins* can sign in. Admins use it for remote maintenance of the
family NAS. To connect a device, see
[Add a machine to NetBird](../tutorials/add-a-machine-to-netbird.md).

## Background services

Some services have no web UI and no sign-in. Users do not open them.
[YouTube SponsorBlock (iSponsorBlockTV)](isponsorblocktv.md) skips
SponsorBlock segments and ads in the YouTube app on the paired TVs.

## Add a user service

When you make a service available to users:

1. Deploy it as in [Add an app](../tutorials/add-an-app.md).
2. Publish it as in
   [Public cluster apps on nikflix.ca](../reference/networking.md#public-cluster-apps-on-nikflixca).
3. Add a row to the table on this page, and to [Apps](../current/apps.md).
4. Write the admin page on this site (settings that are not in git, and
   how to rebuild them).
5. Write the user article in Help Desk, and add it to
   [the knowledge base catalogue](help-desk.md#knowledge-base).
6. Add the service to the Help Desk article *Welcome: what you can use*.
