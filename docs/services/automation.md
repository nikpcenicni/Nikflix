# Automation (n8n)

<p class="lead">The n8n workflows that carry out Help Desk requests, route
Seerr requests, fix blocked imports and send updates to users: what each
one does, where it is defined, and how to change it. For admins.</p>

## How it runs

- **App:** n8n (`docker.io/n8nio/n8n`), Argo Application `n8n`, raw
  manifests in `argocd/dev/manifests/n8n/`. Its data (SQLite database,
  execution history) is on a 5 Gi `local-path` volume.
- **Workflows are in git.** `scripts/n8n/build_workflows.py` writes
  `argocd/dev/manifests/n8n/workflows/*.json`. The init container imports
  every file at each start and activates the ones that are active in the
  JSON.
- **Address:** `n8n.lab.pcenicni.dev`, LAN only. authentik forward-auth
  (Lab Admins), then n8n's own login (the owner is `akadmin`). Only the
  approval forms (`/form-waiting/...`) have no forward-auth. Each form
  link carries a signature for one execution. See
  [Help desk requests: Approvals](help-desk-requests.md#approvals).
- **Secrets:** the `n8n` SopsSecret
  (`argocd/dev/manifests/secrets/n8n.yaml`): n8n's encryption key and
  owner password, the webhook secrets, and the API keys and tokens that
  the workflows use (authentik, Frappe, Gotify, Seerr, and the four
  Sonarr and Radarr instances).
- **Network:** the `n8n` NetworkPolicies
  (`argocd/dev/manifests/network-policies/n8n.yaml`) allow only the apps
  that the workflows call, the Kubernetes API (port 6443, see
  [Help Desk directory sync](#help-desk-directory-sync)), and
  `en.wikipedia.org` on the internet (a Cilium FQDN rule).

### authentik API and email links

n8n calls the authentik API directly on its Service
(`AUTHENTIK_URL=http://authentik-server.authentik.svc.cluster.local`),
not through Traefik. Each call also sends `Host: auth.nikflix.ca`
(`AUTHENTIK_PUBLIC_HOST`) and `X-Forwarded-Proto: https` (the `ak`
helper in `scripts/n8n/build_workflows.py`).

This is necessary because authentik builds the links in its emails from
the address of the request that sends them. With the public host, the
set-password emails of *Invite a new user* and *Sign-in help* link to
`https://auth.nikflix.ca/...`, which opens from anywhere. A call through
`auth.lab.pcenicni.dev` gave links that open only on the home network.
authentik trusts the forwarded headers because the n8n pod address is
in its default trusted proxy ranges (`10.0.0.0/8`).

The NetworkPolicies allow n8n to `authentik-server` on port 9000 only:
`allow-egress` in `n8n.yaml` and `allow-n8n-ingress` in `authentik.yaml`.

The same rule applies to people: do not send set-password emails from
the authentik admin (`auth.lab.pcenicni.dev`). See
[Help desk requests: Carry out a request by hand](help-desk-requests.md#carry-out-a-request-by-hand).

### Help Desk directory sync

After *Invite a new user*, *Family group change* or *Change or close an
account* changes authentik, the workflow starts the Help Desk directory
sync at once (`refreshDirectory` in `build_workflows.py`). The next
request's pickers then show the new account or family group within
about a minute, not after the next 15-minute run. The admin comment on
the ticket says *refreshed the Help Desk lists* (invites and family
groups).

- n8n creates a Job from the `helpdesk-directory-sync` CronJob, as
  `kubectl create job --from=cronjob` does, through the Kubernetes API
  (`https://kubernetes.default.svc`).
- **Access:** the ServiceAccount `n8n-helpdesk-sync` (namespace `n8n`)
  and its token Secret `n8n-helpdesk-sync-token`
  (`argocd/dev/manifests/n8n/helpdesk-sync-access.yaml`). Kubernetes
  writes the token into the Secret, so it is not in a SopsSecret. n8n
  reads it as `K8S_HELPDESK_SYNC_TOKEN`, and trusts the cluster CA from
  the same Secret (`NODE_EXTRA_CA_CERTS=/etc/k8s-ca/ca.crt`).
- **Rights:** the Role `n8n-run-directory-sync` in `helpdesk`
  (`argocd/dev/manifests/helpdesk-directory-sync/n8n-access.yaml`) allows
  only *get* on that one CronJob and *create* on Jobs. n8n cannot list,
  change or delete anything.
- **If it fails** (API down, no rights), the workflow continues and the
  15-minute run catches up. Nothing is shown to the requester.
- The sync's scripts ConfigMap is `helpdesk-directory-sync-scripts`. Do
  not give it the CronJob's name: kustomize then changes the name in the
  Role's `resourceNames` to the hashed ConfigMap name, and n8n gets
  *403 Forbidden*.

!!! warning "Change the script, not the n8n editor"
    n8n imports the workflows again at every start, so an edit in the
    editor is lost at the next restart. Edit
    `scripts/n8n/build_workflows.py`, run it, and commit the script and
    the JSON files together. ArgoCD then restarts n8n with the new
    workflows. The `n8n` Application syncs with server-side apply,
    because the workflows ConfigMap is larger than the 256 KB annotation
    limit.

## Workflows

| Workflow | Starts on | What it does | Details |
|---|---|---|---|
| Helpdesk: Invite a new user | Helpdesk webhook | Asks an admin, then creates the authentik account (and a new family group, if asked), sends the set-password email and refreshes the Help Desk lists | [Help desk requests](help-desk-requests.md#approvals) |
| Helpdesk: Family group change | Helpdesk webhook | Asks an admin, then adds or removes people, starts a family group, or changes its contact, and refreshes the Help Desk lists | [Help desk requests](help-desk-requests.md#approvals) |
| Helpdesk: Access to an app | Helpdesk webhook | Asks an admin, then adds the account to the app's group (for the Switch shop, also creates the shop account) | [Help desk requests](help-desk-requests.md#approvals) |
| Helpdesk: Sign-in help | Helpdesk webhook | Asks an admin, then sends the set-password email again, or deletes the two-factor devices | [Help desk requests](help-desk-requests.md#approvals) |
| Helpdesk: Change or close an account | Helpdesk webhook | Asks an admin, then changes the name or email address, or makes the account inactive, and refreshes the Help Desk lists | [Help desk requests](help-desk-requests.md#approvals) |
| Media: route and approve requests | Seerr's `MEDIA_PENDING` webhook (through *Notify: Seerr request updates*), and every 15 minutes | Puts each pending request on the main or anime Sonarr/Radarr, sets the quality profile (1080p, or 2160p Efficient for new and Criterion movies), and approves it | [Media stack settings: Request approval](media-stack.md#request-approval) |
| Media: fix blocked imports | Every 15 minutes | Imports downloads that Sonarr or Radarr matched by ID only, after it checks the file types. Removes and blocklists unsafe downloads | [Media stack settings: Blocked imports](media-stack.md#blocked-imports) |
| Media: qBittorrent queue order | Every 5 minutes | Keeps qBittorrent's queue in three groups: BookOrbit's torrents (`books`, `audiobooks`, `comics`) first, then torrents that have started downloading, then the rest, so partly downloaded torrents finish first (qBittorrent has no priority per category; SABnzbd uses category priority *High*) | [Media stack settings: Download clients](media-stack.md#download-clients) |
| Books: find audiobooks | Every 15 minutes | Files a BookOrbit audiobook request for each book that has an e-book but no audio, aimed at that book. Popular books first (Goodreads rating count); cleans the book's title first. At most 3 active, 2 new per run, 40 per day; a request that finds nothing is kept and the finder moves on | [Books: Finding audiobooks](books.md#finding-audiobooks-for-every-book) |
| Books: file held imports | Every 15 minutes | Files BookOrbit request imports that the import check held, when the title matches and the author does not contradict it; reports the others and imports stuck for more than 2 hours | [Books: Held imports](books.md#held-imports) |
| Books: audiobook chapters | Every 15 minutes | Restores an audiobook's embedded chapters when BookOrbit stored a list that does not match the files (for example read before the last file was imported). Never changes edited, looked-up or locked chapters | [Books: Audiobook chapters](books.md#audiobook-chapters) |
| Books: sort comics and manga | Every 15 minutes | Moves comic files (CBZ/CBR/CB7) out of BookOrbit's `books` library into `Comics`, and books that look like manga (genre or tag, Japanese language, manga publisher) into `Manga` | [Books: Comics and manga sorting](books.md#comics-and-manga-sorting) |
| Games: approve shop requests | Every 15 minutes | Queues a Switch release (Usenet first) in Aerofoil for each open shop request, and tries again later when nothing matches | [Switch shop: Request auto-approval](aerofoil.md#request-auto-approval) |
| Notify: Seerr request updates | Seerr webhook | Sends the requester a personal Gotify update for each request and issue event | [Notifications: Personal notifications](notifications.md#personal-notifications) |
| Notify: Help Desk ticket updates | Helpdesk webhook | Sends the requester a personal Gotify update for each reply and status change (Frappe webhooks `n8n: Ticket reply` and `n8n: Ticket status`) | [Notifications: Personal notifications](notifications.md#personal-notifications) |
| Alert: workflow failed | Any failed execution (n8n's error workflow) | Sends a Gotify push to the admins (application *Approvals*) | [Notifications: Lab senders](notifications.md#lab-senders) |

Gotify messages from n8n go to the lab application **Approvals** (admin
requests, results, failures) and **Media** (imports, comic and manga moves, chapter fixes), and to each user's
personal application.

## Change a workflow

1. Edit the JavaScript or the node layout in
   `scripts/n8n/build_workflows.py`.
2. Run the script:

    ```sh
    python3 scripts/n8n/build_workflows.py
    ```

3. A **new** workflow file: add it to the `configMapGenerator` list in
   `argocd/dev/manifests/n8n/kustomization.yaml`. n8n imports only the
   files in that list.
4. Commit the script and the changed files in
   `argocd/dev/manifests/n8n/workflows/`, and open a pull request.
5. After the merge, check that n8n started and that the workflow is
   active in the editor (**Overview**).

Code nodes in n8n 3.x run in a task runner, with these limits:

- No `URLSearchParams`. Build query strings with `encodeURIComponent`.
- `require()` works only for the modules in `NODE_FUNCTION_ALLOW_BUILTIN`
  (now `crypto`).
- A failed `this.helpers.httpRequest` has no response body in the error.
  To read an app's error message, use `returnFullResponse: true` and
  `ignoreHttpStatusErrors: true`, and check the status yourself.
- The error workflow (*Alert: workflow failed*) works only while it is
  published (active).

When a workflow needs a new API key or token, add it to the `n8n`
SopsSecret (`sops argocd/dev/manifests/secrets/n8n.yaml`) and to the
`env` list in `argocd/dev/manifests/n8n/deployment.yaml`.

## When another app is rebuilt

The workflows use other apps' API keys. When one of these apps gets a
new key, put it in the `n8n` SopsSecret:

| App | Key in the `n8n` secret |
|---|---|
| Seerr | `SEERR_API_KEY` |
| Sonarr, Radarr, Sonarr (anime), Radarr (anime) | `SONARR_API_KEY`, `RADARR_API_KEY`, `SONARR_ANIME_API_KEY`, `RADARR_ANIME_API_KEY` |
| Help Desk (the `n8n@example.com` agent) | `FRAPPE_API_KEY`, `FRAPPE_API_SECRET` |
| authentik (the n8n service account) | `AUTHENTIK_TOKEN` |
| Gotify | `GOTIFY_APPROVALS_TOKEN`, `GOTIFY_MEDIA_TOKEN`, `GOTIFY_BRIDGE_TOKEN` |
| Aerofoil (the `n8n-automation` shop admin) | `AEROFOIL_USER`, `AEROFOIL_PASSWORD`, in its own SopsSecret `n8n-aerofoil` (`argocd/dev/manifests/secrets/n8n-aerofoil.yaml`) |
| BookOrbit (key *n8n: books automations*) | `BOOKORBIT_API_KEY`, in its own SopsSecret `n8n-bookorbit` (`argocd/dev/manifests/secrets/n8n-bookorbit.yaml`) |

The Help Desk webhooks and the n8n agent come back by themselves after a
Help Desk rebuild: the `helpdesk-directory-sync` CronJob puts them back.
