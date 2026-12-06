# Newsletter (listmonk)

<p class="lead">How admins send email announcements to Nikflix users, for
example about upcoming changes: listmonk, the authentik sync that fills
its lists, and the settings that git owns. For admins.</p>

## Architecture

```mermaid
flowchart LR
  AK["authentik: accounts and 'Family - name' groups"] -->|"every 15 min, read-only token"| S["listmonk-sync CronJob"]
  S -->|"API"| L["listmonk"]
  L --> DB[("PostgreSQL")]
  L -->|"SMTP 587"| FM["Fastmail (noreply@nikflix.ca)"]
  FM --> U["users' mailboxes"]
  U -->|"unsubscribe / preferences links"| PUB["news.nikflix.ca"]
  PUB --> L
```

- **listmonk** runs in the `listmonk` namespace with its own PostgreSQL
  (`argocd/dev/manifests/listmonk/`).
- **Address:** `news.nikflix.ca`, public, through Nginx Proxy Manager.
  The address must be public, because every email has unsubscribe and
  preference links to it. The admin UI is at `news.nikflix.ca/admin`.
- **Sign-in:** *Login with Nikflix* (authentik, application *Newsletter*,
  slug `listmonk`). Only **Lab Admins** can sign in. listmonk creates the
  account at the first sign-in, with the Super Admin role. The bootstrap
  user `admin` is for emergencies only. Its password is
  `LISTMONK_ADMIN_PASSWORD` in `argocd/dev/manifests/secrets/listmonk.yaml`.
- **Look:** the campaign template **Nikflix** (default for new campaigns) uses the same layout as the Nikflix account emails: black header with the NIKFLIX wordmark, white card, blue buttons. In the editor, `class="button"` on a link makes a blue button, and `class="notice"` on a paragraph makes a yellow notice box. The public pages (unsubscribe, preferences) use the Nikflix logo and colours. The files are in `argocd/dev/manifests/listmonk/templates/`.
- **Sending:** Fastmail SMTP, with the same account and app password as
  authentik's email, from `Nikflix <noreply@nikflix.ca>`.

## Lists

The `listmonk-sync` CronJob (`sync.py`) runs every 15 minutes. It reads
authentik with the read-only `listmonk-directory` service account and
keeps these lists in step:

| List | Members |
|---|---|
| **Everyone** | Every authentik account that is internal, active and not a superuser, and that has an email address |
| **Family - *name*** | The members of the authentik group with the same name |

The sync manages only lists with the tag `authentik`, and only the
subscribers that have the attribute `authentik_uid`. It does not change
lists or subscribers that you make by hand.

The user's own choice always comes first:

- If a user unsubscribes from a list, the sync does not add them again.
- If a user selects *unsubscribe from all*, listmonk blocklists them, and
  the sync does not change a blocklisted subscriber.
- *Wipe my data* is off. If it were on, the next sync would add the user
  again.

When an account is removed or disabled in authentik, the sync deletes its
subscriber. When a user leaves a family group, the sync removes them from
that family's list.

## Send an announcement

1. Open `news.nikflix.ca/admin` and select **Login with Nikflix**.
2. Go to **Campaigns → New**.
3. Select the list: **Everyone**, or one or more family lists.
4. Write the message. Use **Send test** to send it to yourself first.
5. Select **Start campaign** (now), or set a time and select **Schedule**.

The send rate is low on purpose: 2 workers × 2 messages each second, and
at most 300 messages in each hour (Fastmail limits how much an account can
send). At these rates, a few hundred users takes approximately one hour.

## Settings that git owns

`argocd/dev/manifests/listmonk/settings.sql` sets these settings each time
listmonk starts. A change to one of them in the listmonk UI is lost at the
next restart. Change the file instead.

- root URL, site name and From address
- the SMTP server and login
- the OIDC sign-in
- send rates
- privacy: tracking off, unsubscribe header on, blocklist on, wipe off
- no public subscription page and no public archive
- the API user `authentik-sync`, which the sync uses
- the **Nikflix** campaign template (made the default) and the public-page logo, favicon and CSS

All other settings stay as you set them in the UI, for example other templates,
appearance and bounce handling.

## Secrets

`argocd/dev/manifests/secrets/listmonk.yaml` has two SopsSecrets:

- `authentik/authentik-listmonk`: the OAuth2 client and the
  `listmonk-directory` token. The authentik blueprint reads them.
- `listmonk/listmonk`: the same client and token, the PostgreSQL password,
  the bootstrap admin password, the sync's API token and the SMTP login.

After you change a value, restart the listmonk Deployment:

```sh
kubectl -n listmonk rollout restart deploy/listmonk
```

The settings init container then copies the new values into listmonk.
`POSTGRES_PASSWORD` is used only when the database volume is empty.

## Set up by hand

These steps are outside the repository. Do them one time:

- **Nginx Proxy Manager:** add a proxy host for `news.nikflix.ca` to
  `http://192.168.10.240:80`, with Force SSL, HSTS and a Let's Encrypt
  certificate.
- **Pi-hole:** add a local DNS record for `news.nikflix.ca` to
  `192.168.60.20`.

DNS: a Cloudflare `CNAME` record to `nikflix.ca` (DNS only). `nikflix.ca` has no wildcard since 2026-12-06.

## Troubleshooting

- **Sync:** `kubectl -n listmonk logs job/<latest listmonk-sync job>`. A
  good run prints `LISTMONKSYNC:{...}` with counts. An error prints
  `LISTMONKSYNC-ERROR`.
- **Settings did not apply:** `kubectl -n listmonk logs deploy/listmonk -c settings`.
- **Login with Nikflix fails:** check that the user is in **Lab Admins**,
  and that the authentik blueprint applied the *listmonk* provider.

## Campaigns for the move

Two draft campaigns to **Everyone** announce the move of 2026-12-31 to
2027-01-02:

- *Server move and new sign-in (Dec 31 - Jan 2)*: the downtime, old and
  new addresses (Watch, Requests, Books, Rewind, the new dashboard and
  status page, sign-in), the new sign-in, and that Books has already
  moved (accounts and reading progress kept).
- *Nikflix is back (Jan 2)*: the new addresses (dashboard first), getting
  back in (Jellyfin apps, passwords, passkeys, Books and e-readers), and
  "check the status page, then open a ticket".

Both link to the Help Desk articles for details. Update them when an
address or a service changes before they are sent.
