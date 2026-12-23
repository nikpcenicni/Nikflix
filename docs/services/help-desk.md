# Help Desk

<p class="lead">Nikflix Help Desk is where users open tickets and read the
user guides. This page is for admins: how the site is set up, which
settings are not in git, and the knowledge base.</p>

| | |
|---|---|
| Software | Frappe Helpdesk, image `ghcr.io/frappe/helpdesk`, Frappe's `erpnext` Helm chart |
| Application | `argocd/dev/apps/helpdesk.yaml`, values in `argocd/dev/values/helpdesk-values.yaml` |
| Addresses | `https://help.nikflix.ca` (public), `https://helpdesk.lab.pcenicni.dev` (LAN) |
| Frappe site name | `helpdesk.lab.pcenicni.dev` (use it in every `bench --site` command) |
| User portal | `/help` (tickets and knowledge base) |
| Agent desk | `/helpdesk` (agents only) |
| Sign-in | authentik only (the **Login with Nikflix** button). Username and password login is off |
| Outgoing email | `noreply@nikflix.ca` through Fastmail. No incoming email: users reply in the portal |
| Data | MariaDB and the `sites` volume, both on `local-path` |

## Users and agents

- **Users** sign in with their Nikflix account. Helpdesk creates their
  profile at the first sign-in (a *Website User*, matched by email).
  On 2026-12-06 a profile was made in advance for every account that
  existed then (role *HD Customer*, a contact, and the authentik login
  linked by the user's authentik `uid`, no welcome email), so agents can
  open tickets for these users. Accounts made later get a profile at
  their first sign-in.
- **Agents** are added by hand in *Helpdesk > Admin > Agents*.
- **n8n** works on tickets as the agent `n8n@example.com` (API key only).
  See [Help Desk requests](help-desk-requests.md).

Ticket types: *Question*, *Incident*, *Bug* (and Frappe's *Unspecified*).
Agents set them. The new-ticket form does not ask for a type: users pick
a request in *What do you need?* (see [Help Desk requests](help-desk-requests.md)).
There are no teams: Frappe's sample teams *Product Experts* and *Billing*
were deleted on 2026-12-05, with their assignment rules. Only the
*Support Rotation* rule is left.

## Settings that are not in git

Most of the Help Desk set-up is data in the site's database. If you
rebuild the site, set these again. The exact values are in the comments
at the top of `argocd/dev/values/helpdesk-values.yaml`.

| Setting | Where | How to restore |
|---|---|---|
| authentik login (Social Login Key `authentik`, shown as *Nikflix*) | Frappe database | By hand, values in the values file (create it as `authentik`, then rename the provider) |
| `host_name` = `https://help.nikflix.ca` | Site config | `bench set-config` |
| Username and password login off | System Settings | By hand |
| Email Account *Nikflix Help Desk* | Frappe database | By hand, with a new Fastmail app password |
| Branding (name, logo, favicon, email footer) | HD Settings, Website Settings, Email Account | By hand |
| Request templates, `nf_` fields, pickers, new-ticket form script | Frappe database | [`scripts/helpdesk/request_templates.py`](https://github.com/nikpcenicni/Nikflix/blob/main/scripts/helpdesk/request_templates.py) |
| n8n webhooks and agent | Frappe database | The `helpdesk-directory-sync` CronJob puts them back |
| Agents | Frappe database | By hand |
| Knowledge base articles and categories | Frappe database | The `helpdesk-kb-sync` CronJob publishes them again from Git within 5 minutes. See below |

!!! note "The articles are in a private Git repository, not in this one"
    The articles are for signed-in users only, and this repository is
    public, so they are in the private Forgejo repository
    [`nikflix/helpdesk-articles`](https://git.lab.pcenicni.dev/nikflix/helpdesk-articles)
    (LAN only). Forgejo keeps it on the NAS. See
    [Where the articles live](#where-the-articles-live).

## Knowledge base

### Where the articles live

The source is the Forgejo repository
[`nikflix/helpdesk-articles`](https://git.lab.pcenicni.dev/nikflix/helpdesk-articles):
one Markdown file per article, a folder per category, and
`categories.yaml` for the category names, descriptions and order. Its
`README.md` has the file format.

The CronJob `helpdesk-kb-sync` (`argocd/dev/manifests/helpdesk-kb-sync/`)
publishes the repository to the Help Desk every 5 minutes:

- It creates or updates every category and article that differs from Git.
  A new article gets its `id` (or its file name without hyphens) as its
  Help Desk name, so its address `/help/articles/<id>` is known before it
  is published. Article ids have **no hyphens**: the portal opens
  `/help/articles/<id>-<title slug>` and reads the id up to the first
  hyphen, so an id with a hyphen never opens. The sync refuses one.
- It archives (does not delete) every article that is not in Git, except
  in the category *General*.
- It checks the whole repository first. An error (no front matter, an
  unknown folder, a repeated id) stops the run before it changes anything,
  and the Job fails.
- It reads the repository with the read-only token of the Forgejo user
  `helpdesk-sync` (SopsSecret `helpdesk-kb-sync`).

**Edit articles only in Git.** A change made in the agent desk is
overwritten on the next run. To see what a run changed:
`kubectl -n helpdesk logs job/<latest helpdesk-kb-sync job>`.

### Rules

The knowledge base holds every guide for users. Rules:

- One task or topic per article. The title says what the user wants to
  do ("Requesting a show or movie"), not the name of the app.
- Write for users, not admins: no host names on `lab.pcenicni.dev`, no
  cluster terms.
- Link to other articles with a real link (`/help/articles/<id>`), not
  only with the title.
- End with what to do when it does not work: usually, open a ticket.
- When a user-facing change goes live, change the article on the same
  day. Pages on this site name the article by title and do not copy its
  steps.

### Catalogue

| Category | Article | Covers |
|---|---|---|
| Getting started | Welcome: what you can use | The dashboard (`dash.nikflix.ca`), each service and its address, with a link to its article (AdventureLog, the Switch shop, Recipes, Budget, AI chat and Gym included), the status page |
| Getting started | Signing in to your account | One account; Help Desk, Jellyfin, Seerr, Books, AdventureLog and dashboard sign-in; MFA and passkeys (links to *Signing in with a passkey*) |
| Getting started | Signing in with a passkey | Add a passkey (*MFA Devices → Enroll → WebAuthn device*), sign in from the username field, where passkeys do not work (Jellyfin, Seerr, old passkeys), lost device. Article id `passkey` |
| Getting started | Changing or resetting your password | Change, forgotten password, when an admin must help |
| Getting started | Getting notifications on your phone | Gotify set-up page, Gotify and iGotify apps, test |
| Watching with Jellyfin | Watching on Nikflix (Jellyfin) | Web and apps, old address, audio, subtitles, anime |
| Watching with Jellyfin | Requesting a show or movie | Seerr, approval, language rules, problems with a title |
| Watching with Jellyfin | Recommended Jellyfin apps | Apps for each device |
| Watching with Jellyfin | Your watch stats and Rewind | `rewind.nikflix.ca`, sign-in, sharing |
| Reading books | Reading books and listening to audiobooks | Books (`books.nikflix.ca`): sign-in, moved accounts from the old address, BookOrbit app, Kobo, KOReader, OPDS, Send to Kindle, missing books; links to the two articles below |
| Reading books | Requesting a book | *Requests* in Books (every account), what each status means, failed or wrong book |
| Reading books | Recommended e-reader set-up: KOReader with ZenOS, ZenPM and BookOrbit | Install KOReader (Kobo: see the next article), ZenOS, ZenPM; the *Books* download and home folder; the KOReader login in Books; the BookOrbit plugin from ZenPM (or the preconfigured USB download) |
| Reading books | Setting up a Kobo for KOReader (KoboPatch Web UI) | `kp.nicoverbruggen.be` for software 4.x, the beta `kp-dev.nicoverbruggen.be` for software 6 (5.x not supported), every option (NickelModManager on for software 6) and its setting (KOReader on, Sideload Mode only without a Kobo account), new Kobo, moving from an old Kobo (copy *Books* and KOReader statistics, not `.kobo`), folder layout, the Bluetooth/NickelMenu problem |
| Travel | Logging your trips with AdventureLog | AdventureLog (`adventure.nikflix.ca`): sign-in with the Nikflix account only, accounts moved from the old address, what you can do, home-screen app, problems. Category id `travel`, article id `adventurelog` |
| Games | Installing Switch games from the shop with CyberFoil | Switch shop (`shop.nikflix.ca`): *Sign in with Nikflix* after the *Access to an app* request (app *Switch shop*), an app password from *Profile* for CyberFoil, a Switch that already runs homebrew (no help with that), browsing and *Requests* on the web, installing CyberFoil, *Settings › Remote* (WAN only, `shop.nikflix.ca`), installing games, updates and DLC, problems (old address, lockout after 5 wrong passwords). Category id `games`, article id `switchshop` |
| Home | Planning meals and saving recipes | Recipes (Mealie, `recipes.nikflix.ca`): Nikflix account sign-in, data moved from the old app, problems. Category id `home`, article id `recipes` |
| Home | Keeping a budget | Budget (Actual, `budget.nikflix.ca`): *Sign in with OpenID*, data moved from the old app, problems. Article id `budget` |
| Home | Chatting with AI | AI chat (Open WebUI, `ai.nikflix.ca`): asking for access (*Access to an app*, *AI chat*), *Continue with Nikflix*, data moved, problems. Article id `aichat` |
| Home | Tracking your workouts | Gym (OpenGym, `gym.nikflix.ca`): asking for access (*Access to an app*, *Gym*), *Sign in with Nikflix* on the web, home-screen icon, the openGym phone app paired with a 5-minute code from *Settings › Account › Pair the mobile app* on the website (the app does not sign in with Nikflix), problems. Article id `gym`. Until 2026-12-08 Recipes, Budget and AI chat shared one article (`household`, archived) |
| Getting help | Getting help: opening a ticket | *What do you need?*, check the status page first, what to include, no sign-in |
| Getting help | Is Nikflix down? Checking the status page | `status.nikflix.ca`: what green and red mean, when to open a ticket |
| Getting help | Account requests: app access, sign-in help and changes | The *Access to an app*, *Sign-in help* and *Change or close an account* requests |
| Getting help | Inviting someone to Nikflix | The *Invite a new user* request, what the new user gets |
| Getting help | Family groups | What a family group is, the *Family group change* request |

Keep this table current when you add, rename or remove an article.

### Order

The table above is in the order that users see.

- **Categories:** the knowledge base home (`/help`) shows the *pinned*
  categories in *pinned order*: 1 Getting started, 2 Watching with
  Jellyfin, 3 Reading books, 4 Travel, 5 Games, 6 Home, 7 Getting help. (The category *Requesting
  shows and movies* was merged into *Watching with Jellyfin* on
  2026-12-07, and deleted.) A category that is not pinned is not on the home page. *All
  categories* (`/help/categories`) is always in alphabetical order.
  *General* is not pinned.
- **Articles:** in a category, the article with the highest *weight*
  comes first. Weights go in steps of 10 (the first article has the
  highest number), so you can put a new article between two others
  without changing the rest. Give every new article a weight, or it
  goes to the end (weight 0).

Set both in Git: the order of `categories.yaml` is the pinned order, and
each article's front matter has its `weight`. Every category in
`categories.yaml` is pinned.

The default category *General* holds only Frappe's sample draft
*Introduction*. Users cannot see drafts. Frappe does not let you delete
the *General* category or its last article, so leave the draft there.

## Upgrades

Renovate updates the image tag in `argocd/dev/values/helpdesk-values.yaml`
and in `argocd/dev/manifests/helpdesk/migrate-hook.yaml` in one PR.
After the sync, the `helpdesk-migrate` hook Job compares the app versions
in the image with the versions in the site. If they are different, it
puts the site in maintenance mode, runs `bench migrate`, and turns
maintenance mode off.

To check the versions by hand:

```bash
kubectl -n helpdesk exec deploy/helpdesk-gunicorn -- bench version --format plain
kubectl -n helpdesk exec deploy/helpdesk-gunicorn -- bench --site helpdesk.lab.pcenicni.dev list-apps
```

The two lists must be the same. To see the result of the last migration:
`kubectl -n helpdesk logs job/helpdesk-migrate`.

Make a backup before a manual migration:
`bench --site helpdesk.lab.pcenicni.dev backup --with-files`. The files go to
`sites/helpdesk.lab.pcenicni.dev/private/backups/` on the `sites` volume.

!!! note "socketio needs webserver_host and webserver_port"
    Since v16.4.0, the socketio container stops at start if
    `common_site_config.json` has no `webserver_host` and
    `webserver_port` for the gunicorn backend. The configure Job sets
    them to `helpdesk-gunicorn` and `8000` on a new install. On
    2026-12-23 they were set by hand on the existing site.

## Related pages

- [Help Desk requests](help-desk-requests.md): the self-service request
  forms, approvals, and n8n.
- [Notifications](notifications.md): ticket updates on users' phones.
- [Public cluster apps on nikflix.ca](../reference/networking.md#public-cluster-apps-on-nikflixca):
  how `help.nikflix.ca` is published.
