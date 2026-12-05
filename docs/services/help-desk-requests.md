# Help desk request templates

<p class="lead">Forms in Nikflix Help Desk for account requests (invite
someone, change a family group), the account and group pickers on them,
and the n8n workflows that carry a request out after an admin approves
it.</p>

Requesters use the normal new-ticket form,
[`help.nikflix.ca/help/my-tickets/new`](https://help.nikflix.ca/help/my-tickets/new),
and pick the request in **Account request**. The form then shows only the
fields for that request.

| Account request | Use it to |
|---|---|
| **Invite a new user** | Ask for an account for someone new |
| **Family group change** | Add or remove people, start a family group, or change who we contact |
| (empty) | Everything else |

The customer portal (`/help`) has one new-ticket page, and it always uses
the **Default** template. So the Default template holds the picker and the
fields of both requests, and the ticket keeps template *Default* with
`nf_request_type` set. The named templates *Invite a new user* and
*Family group change* are still there for agents, at
`/helpdesk/tickets/new/<template>`. Do not give those links to
requesters: the agent desk sends customers back to the portal home.
The webhooks and n8n accept a ticket when its template **or** its
`nf_request_type` is the request.

Any signed-in user can open these forms. Nothing changes until an admin
approves the request: see [Approvals](#approvals).

## Family groups

A family group is an authentik group named `Family - <name>`, for
example `Family - Smith`. It is for organization only. It records the
accounts of one family and the **family contact**: the person to talk
to about those accounts when something goes wrong. It gives no access
and takes none away. Access comes from other groups. For example,
**Jellyfin Users** decides who can watch.

| What | Where |
|---|---|
| Members | The group's users in authentik, added by hand in the UI |
| Family contact | The group's attributes in authentik: `contact: <username>` |

Do not put family groups, their members or contacts in the authentik
blueprint. A blueprint sets a group's member list on every apply. It
would remove the people you added by hand.

## Pickers

The forms let requesters pick accounts and family groups from lists,
instead of typing them.

```mermaid
flowchart LR
  AK["authentik<br/>users and Family - groups"] -->|"read-only token<br/>every 15 min"| JOB["helpdesk-directory-sync<br/>CronJob"]
  JOB --> ACC["NF Account"]
  JOB --> FAM["NF Family Group"]
  ACC --> FORM["Request forms<br/>(pickers)"]
  FAM --> FORM
```

| List | One row per | Everyone sees | Agents also see |
|---|---|---|---|
| NF Account | Internal, active account that is not a superuser | Display name | Username, email, family groups |
| NF Family Group | `Family - ` group | Group name | Family contact, members |

- **Requesters see names only.** Email, username, contact and members
  are on permission level 1, which only agents can read. Helpdesk
  enforces this on the server, not only in the form.
- **authentik is the source of truth.** The sync replaces the lists
  every 15 minutes. It deletes rows for accounts and groups that no
  longer exist. A ticket keeps the name it was submitted with. Do not
  edit the lists in Helpdesk: the next sync overwrites the changes.
- **Two people with the same display name** show as `Jane Smith` and
  `Jane Smith (2)`.
- **A new account or group** shows in the pickers within 15 minutes. To
  sync now, see [Run the sync now](#run-the-sync-now).

## Fields

The templates use custom fields on *HD Ticket*. All their names start
with `nf_`, and they show in the ticket's *Request details* section.

| Field | Label | Type | Invite a new user | Family group change |
|---|---|---|---|---|
| `nf_request_type` | Account request | Invite a new user / Family group change / empty | — (Default form only) | — (Default form only) |
| `nf_person_name` | Their full name | Text | Required | — |
| `nf_person_email` | Their email address | Text | Required | — |
| `nf_group_change` | Change | Add people / Remove people / New group / Change contact | — | Required |
| `nf_family_group` | Family group | Picker (NF Family Group) | Optional | Optional (empty for a new group) |
| `nf_new_family_group` | New family group name | Text | — | Optional |
| `nf_family_contact` | Family contact | Picker (NF Account) | — | Optional |
| `nf_member_1` … `nf_member_5` | Person 1 … 5 | Picker (NF Account) | — | Optional |
| `nf_members` | Anyone else | Text, one per line | — | Optional |
| `nf_authentik_username` | authentik username | Text | Agents only | Agents only |

Helpdesk forms cannot pick more than one value in a field, so the family
form has five person pickers and an *Anyone else* box.

## Approvals

n8n (`n8n.lab.pcenicni.dev`) carries out both requests. You only approve
or deny.

```mermaid
sequenceDiagram
  actor R as Requester
  participant HD as Helpdesk
  participant N as n8n
  participant P as Gotify (Approvals)
  actor A as Admin
  participant AK as authentik
  R->>HD: submits the form
  HD->>N: webhook (ticket number)
  N->>HD: reads the ticket
  N->>AK: checks names, emails, groups
  N->>P: "Approve: …?" with a Review link
  N->>HD: internal comment: sent for approval
  P->>A: push notification
  A->>N: approval form: Approve / Deny
  N->>AK: makes the change
  N->>HD: reply to the requester, ticket Resolved
  N->>P: "Done: …"
```

1. **A request comes in.** n8n reads the ticket and checks it: does the
   email already have an account, does the family group exist, are the
   picked accounts real. Problems show with ⚠ in the notification and
   on the form. They do not stop the request: you decide.
2. **You get a push** in your Gotify *Lab alerts* application, titled
   `[Approvals] Approve: …?`. Set it up once at `notify.nikflix.ca/setup` (see
   [Notifications](notifications.md)). Tapping it opens
   the approval form: tap the notification, or its **Review** link
   (**Ticket** opens the ticket). The form is on `n8n.lab.pcenicni.dev`
   but not behind authentik: the link is signed for this one request,
   and n8n refuses the form without the signature. Do not forward the
   link. The rest of n8n stays behind authentik
   (`argocd/dev/manifests/n8n/ingress-forms.yaml` says why).
3. **You approve or deny.** For an invite you can change the suggested
   username. *Message to requester* is added to the reply on the ticket.
4. **n8n does the work and answers the ticket.** The requester gets the
   reply by email.

| Request | Approve does | Deny does |
|---|---|---|
| Invite a new user | Creates the account (type *Internal*), adds it to **Jellyfin Users** and to the family group, emails a set-password link (valid 7 days), writes the username on the ticket, replies, sets the ticket to *Resolved* | Replies "not approved" with your message, sets the ticket to *Closed* |
| Family group change | Creates the group if it does not exist yet (except to remove people), adds or removes the picked people, sets the family contact, replies, sets *Resolved* | Same as above |

**A family group that does not exist yet** is created on approval, for
every change except *Remove people*. Its name is, in this order: the
*Family group name* you type in the approval form, the group picked on
the ticket, *New family group name* on the ticket, or a suggestion from
the family contact's surname (or the first person's), for example
`Family - Smith`. A suggested name shows with ⚠ in the push and the form.
If the name you type is a group that exists, n8n uses that group.

- **No answer in 7 days:** the form expires. n8n comments on the ticket,
  sends an "Expired" push, and leaves the ticket open for you.
- **Part of a request failed**, or *Anyone else* has names: n8n does the
  rest, lists what is left in an internal comment and a "Partly done"
  push, and leaves the ticket *Open*. Finish it by hand (below).
- **A workflow failed:** you get an `[Approvals] n8n failed` push with a link to the
  execution. The ticket has a comment with what was already done.

### What n8n may do in authentik

n8n uses the `n8n-automation` service account. Its role,
*n8n automation*, allows only what the two workflows need:

| May | May not |
|---|---|
| See users and groups | Change or delete existing users |
| Create users and groups | Add anyone to a superuser group (authentik refuses) |
| Add members to **Jellyfin Users** | Change groups it did not create, except adding to Jellyfin Users |
| Change, and add or remove members of, the groups it created | Send set-password emails to users it did not create |
| Send a set-password email to the users it created | |

So n8n can change only the family groups it created itself. For a
family group made by hand, it reports "authentik refused (403)" and you
do the change by hand. To avoid this, start new family groups with the
*Family group change* form.

The last two rows of *May* come from an authentik *InitialPermissions*
object, which the blueprint cannot declare. Set it with
[`scripts/authentik/n8n_initial_permissions.py`](https://github.com/nikpcenicni/Nikflix/blob/main/scripts/authentik/n8n_initial_permissions.py)
(safe to run again; run it after restoring authentik's database):

```sh
kubectl -n authentik exec -i deploy/authentik-worker -- ak shell \
  < scripts/authentik/n8n_initial_permissions.py
```

### The workflows

| Workflow | Webhook (in the cluster) |
|---|---|
| Helpdesk: Invite a new user | `http://n8n.n8n.svc.cluster.local:5678/webhook/helpdesk-invite-user` |
| Helpdesk: Family group change | `…/webhook/helpdesk-family-group` |
| Alert: workflow failed | n8n's error workflow for both |

They are built by
[`scripts/n8n/build_workflows.py`](https://github.com/nikpcenicni/Nikflix/blob/main/scripts/n8n/build_workflows.py)
into `argocd/dev/manifests/n8n/workflows/`. n8n imports them at every
start, so **change the script, not the n8n editor**: edits in the editor
are lost at the next restart. After a change, run the script, commit
both, and ArgoCD restarts n8n with the new workflows.

Helpdesk calls the webhooks from Frappe *Webhook* records named
`n8n: <template>`, with a shared secret in the `X-Nikflix-Secret` header.
n8n works on tickets as the Helpdesk agent `n8n@example.com` (API
key only, no mailbox). The helpdesk-directory-sync CronJob keeps both in
place, so they come back by themselves after a site rebuild.

**Signing in to the n8n editor:** after the authentik login
(forward-auth), n8n asks for its own login. The owner is the authentik
admin, `akadmin@lab.pcenicni.dev`, set from environment variables on
every start. Its password is `N8N_OWNER_PASSWORD` in the n8n SopsSecret:

```sh
SOPS_AGE_KEY_FILE=~/.config/sops/age/keys.txt \
  sops -d argocd/dev/manifests/secrets/n8n.yaml | grep N8N_OWNER_PASSWORD
```

To change it, change both `N8N_OWNER_PASSWORD` and its bcrypt hash
`N8N_INSTANCE_OWNER_PASSWORD_HASH` (`sops argocd/dev/manifests/secrets/n8n.yaml`).
A password changed in the n8n editor is reset at the next restart.
n8n's own OIDC login (single sign-on with authentik) needs an n8n
Enterprise licence, which this instance does not have. Approvals do not
need the n8n login at all.

## Carry out a request by hand

Use this when n8n left part of a request open, or when n8n is down. Do
the steps in authentik (`auth.lab.pcenicni.dev`, *Directory*), then write
the username in **authentik username** and close the ticket.

### Invite a new user

1. Check the request: does the requester know the person, and is the
   email address theirs?
2. *Users* > *Create*. Set the username, the name and the email from the
   ticket. Type: *Internal*.
3. Add the user to **Jellyfin Users**, so they can watch. Requests and
   Help Desk are open to every user.
4. If the ticket names a family group, add the user to that group too.
5. On the user's page, click **Send recovery link**. The user gets an
   email from the recovery flow and sets their own password. Do not
   send a password through the ticket.
6. Reply on the ticket: the account exists, and they should look for the
   email.

### Family group change

| Change | Do this in authentik |
|---|---|
| Add people to a family group | Open the group > *Users* > *Add existing user*. |
| Remove people from a family group | Open the group > *Users*, select them, *Remove*. This does not stop them from watching. |
| Create a new family group | *Groups* > *Create*, name `Family - <name>`. Add the people, then set the contact as in the next row. |
| Change the family contact | Open the group > *Edit* > *Attributes*: `contact: <username>`. The contact must be one of the group's members or another account. |

Somebody under *Anyone else* who has no account yet needs an
[invite](#invite-a-new-user) first. Ask the requester to open one.

## Run the sync now

```sh
export KUBECONFIG=development/talos/kubeconfig
kubectl -n helpdesk create job --from=cronjob/helpdesk-directory-sync helpdesk-directory-sync-now
kubectl -n helpdesk logs -f job/helpdesk-directory-sync-now   # HDDIRECTORY:{"accounts": ..., ...}
kubectl -n helpdesk delete job helpdesk-directory-sync-now
```

The sync is in
[`argocd/dev/manifests/helpdesk-directory-sync/`](https://github.com/nikpcenicni/Nikflix/tree/main/argocd/dev/manifests/helpdesk-directory-sync).
It runs the Helpdesk image against the site's `sites` volume, and reads
authentik through Traefik with the token of the `helpdesk-directory`
service account. That account's only role, *Helpdesk directory
reader*, may view users and groups and nothing else. The account, role
and token are in the authentik blueprint. The token value is in the
`helpdesk-directory` SopsSecret, in both the `authentik` and `helpdesk`
namespaces.

## After a site rebuild

The templates, fields and both lists are site data in Helpdesk's
database, not in git. The script
[`scripts/helpdesk/request_templates.py`](https://github.com/nikpcenicni/Nikflix/blob/main/scripts/helpdesk/request_templates.py)
creates them again. Then the next sync fills the lists. You can run the
script more than once: it updates everything in place, and it also
overwrites the Default template's intro text.

```sh
export KUBECONFIG=development/talos/kubeconfig
kubectl -n helpdesk exec -i deploy/helpdesk-gunicorn -- bash -lc \
  'cd /home/frappe/frappe-bench && bench --site helpdesk.lab.pcenicni.dev console' \
  < scripts/helpdesk/request_templates.py | grep HDTEMPLATES
```

The output is one `HDTEMPLATES:` line. It lists each template's fields,
the row count of each list, and the `nf_` custom fields.

To add another form: add its fields to `CUSTOM_FIELDS` and the template
to `TEMPLATES` in the script, run it, then add a link to `DEFAULT_ABOUT`
and to the table at the top of this page. Frappe cannot change the type
of an existing field: give a field a new name instead, or delete the old
custom field first (the script does this once for `nf_family_group`).
