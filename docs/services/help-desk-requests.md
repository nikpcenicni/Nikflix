# Help desk request templates

<p class="lead">Self-service requests in Nikflix Help Desk (app access,
sign-in help, account changes, invites, family groups), the pickers on
their forms, and the n8n workflows that carry a request out after an
admin approves it.</p>

Requesters use the normal new-ticket form,
[`help.nikflix.ca/help/my-tickets/new`](https://help.nikflix.ca/help/my-tickets/new),
and pick the request in **What do you need?**. The form then shows only
the fields for that request.

| What do you need? | Use it to | n8n does, after approval |
|---|---|---|
| **A question or a problem** | Everything else | Nothing: an agent answers |
| **Access to an app** | Use an app, for example Jellyfin or the Switch shop | Adds the account to the app's group (for the Switch shop, also creates the shop account) |
| **Sign-in help** | Send an invitation email again, or remove two-factor sign-in (lost phone or key) | Sends the set-password email, or deletes the two-factor devices |
| **Change or close an account** | A new name or email address, or close an account | Changes the user, or makes it inactive |
| **Invite a new user** | Ask for an account for someone new, and if wanted a new family group with them as its contact | Creates the account (and the family group) |
| **Family group change** | Add or remove people, start a family group, or change who we contact | Changes the family group |

A forgotten password does not need a ticket: users click *Forgot
password* on the authentik sign-in page.

**Access to an app**, **Sign-in help** and **Change or close an account**
have a **Which account?** picker. Empty means the requester's own
account. A user can also ask for somebody else, for example a family
member who cannot sign in. The approval push shows how the requester is
related to the account, and shows ⚠ when it is not their own account and
not someone in their family group.

For these three requests, that case is not allowed: unless the requester
is an admin (a superuser, or in a group named `... Admins`), n8n turns
the request down at once. It replies, closes the ticket and does not send
an approval push. A requester may ask for their own account, or for
someone who shares a family group with them.

**Subject and Description are optional.** The form hides them until the
requester picks a value in *What do you need?*. If they stay empty, the
form fills them in: the subject from the request (for example
`Access to an app: Jellyfin`), the description with *No description
given.* (n8n ignores that text). Helpdesk cannot make these two fields
optional by itself, so the form script *Nikflix: new ticket form* does
this on the page. See [How the form works](#how-the-form-works).

The customer portal (`/help`) has one new-ticket page, and it always uses
the **Default** template. So the Default template holds the picker and the
fields of every request, and the ticket keeps template *Default* with
`nf_request_type` set. A named template for each request is still there
for agents, at `/helpdesk/tickets/new/<template>`. Do not give those links to
requesters: the agent desk sends customers back to the portal home.
The webhooks and n8n accept a ticket when its template **or** its
`nf_request_type` is the request.

Any signed-in user can open these forms. Nothing changes until an admin
approves the request: see [Approvals](#approvals).

## How the form works

Helpdesk builds Subject and Description into the new-ticket page, outside
the template's fields, and it refuses to create a ticket while they are
empty. A template cannot change that. So the HD Form Script *Nikflix: new
ticket form* (in
[`request_templates.py`](https://github.com/nikpcenicni/Nikflix/blob/main/scripts/helpdesk/request_templates.py),
`NEW_TICKET_JS`) changes the page in the browser:

1. Until *What do you need?* has a value, it hides Subject, Description
   and Attachments. *Create ticket* then only shows "Choose what you need
   first."
2. After that, it shows them with *(optional)*.
3. When the user clicks *Create ticket*, it fills an empty Subject and an
   empty Description before Helpdesk checks them.

The script runs on the portal and on the agent desk, only on forms that
have the *What do you need?* picker. It finds Subject (the input with
`maxlength="140"`) and Description (the Tiptap editor) by their markup.
**After a Helpdesk upgrade, open the form and check it.** If the markup
changed, the script does nothing and the form asks for Subject and
Description again, as before.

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
  AK["authentik<br/>users, Family - groups,<br/>app groups"] -->|"read-only token<br/>every 15 min"| JOB["helpdesk-directory-sync<br/>CronJob"]
  JOB --> ACC["NF Account"]
  JOB --> FAM["NF Family Group"]
  JOB --> APPS["NF App"]
  ACC --> FORM["Request forms<br/>(pickers)"]
  FAM --> FORM
  APPS --> FORM
```

| List | One row per | Everyone sees | Agents also see |
|---|---|---|---|
| NF Account | Internal, active account that is not a superuser | Display name | Username, email, family groups |
| NF Family Group | `Family - ` group | Group name | Family contact, members |
| NF App | authentik group with the attribute `self_service_app` | App name, description | The group |

- **Requesters see names only.** Email, username, contact and members
  are on permission level 1, which only agents can read. Helpdesk
  enforces this on the server, not only in the form.
- **authentik is the source of truth.** The sync replaces the lists
  every 15 minutes. It deletes rows for accounts and groups that no
  longer exist. A ticket keeps the name it was submitted with. Do not
  edit the lists in Helpdesk: the next sync overwrites the changes.
- **Two people with the same display name** show as `Jane Smith` and
  `Jane Smith (2)`.
- **A new account or group** shows in the pickers within 15 minutes.
  When n8n makes the change (an approved invite, family group change or
  account change), it runs the sync at once, so the change shows within
  about a minute. To sync now by hand, see
  [Run the sync now](#run-the-sync-now).

## Offer another app

*Access to an app* lists every authentik group that has the attribute
`self_service_app`. To offer a new app (for example Mastodon or Open
WebUI):

1. Make sure the app lets in only the members of one authentik group (a
   policy binding on the application, or the app's own group claim).
2. In the authentik blueprint
   ([`authentik-values.yaml`](https://github.com/nikpcenicni/Nikflix/blob/main/argocd/dev/values/authentik-values.yaml)),
   give that group the attributes and the permission, as **Jellyfin
   Users** has them:

    ```yaml
    attrs:
      name: Mastodon Users
      attributes:
        self_service_app: Mastodon          # the name in the picker
        self_service_description: Social network
    permissions:
      - permission: authentik_core.add_user_to_group
        role: !Find [authentik_rbac.role, [name, n8n automation]]
    ```

3. Merge. The app is in the picker after the next blueprint apply and
   sync (at most about 1 hour and 15 minutes).

Without the permission, n8n reports "authentik refused (403)" and you add
the person by hand. Do not mark a group that gives admin rights.

### Switch shop accounts

The Switch shop (Aerofoil, [Aerofoil](aerofoil.md)) does not use
authentik sign-in: Tinfoil and CyberFoil send a user name and a password
of the shop's own. Its group **Switch Shop Users** has a third
attribute, `self_service_provision: aerofoil`. For such a group,
*Helpdesk: Access to an app* also:

- **When it checks the request:** signs in to Aerofoil and looks for a
  shop account with the same user name as the authentik account (not
  case-sensitive). If there is one, the push says so with ⚠.
- **After approval:** creates the shop account: the authentik user name,
  a random password of 16 letters and digits (no look-alikes), shop and
  cheats access, no save backups, not admin. An existing account is not
  changed.
- **The reply to the requester** has the user name, the password, the
  steps to change it (*Profile* on `shop.nikflix.ca`), and the CyberFoil
  article. The password is **only** in that reply (and its email): not
  in the internal comment, the admin push, or n8n's ticket fields.
- **If it fails** (Aerofoil down, login refused), the ticket stays
  *Open* with ⚠: make the account by hand in Aerofoil (*Users*).

n8n signs in to Aerofoil as the Aerofoil admin account `n8n-automation`
(Aerofoil has no API keys; n8n posts to `/login` and uses the session
cookie). Its password is in the SopsSecret `n8n-aerofoil`
(`argocd/dev/manifests/secrets/n8n-aerofoil.yaml`). Code nodes may
`require('crypto')` (`NODE_FUNCTION_ALLOW_BUILTIN=crypto` in the n8n
Deployment) for the password.

Closing an authentik account or removing someone from **Switch Shop
Users** does not change the shop account. Freeze or delete it by hand in
Aerofoil (*Users*).

## Fields

The templates use custom fields on *HD Ticket*. All their names start
with `nf_`, and they show in the ticket's *Request details* section.

Fields of **Access to an app**, **Sign-in help** and **Change or close an
account**:

| Field | Label | Type | Used by |
|---|---|---|---|
| `nf_request_type` | What do you need? | The six requests in the first table | Default form only |
| `nf_account` | Which account? | Picker (NF Account), empty = the requester | All three |
| `nf_app` | App | Picker (NF App) | Access to an app (required) |
| `nf_signin_help` | Help with | Send my invitation email again / Remove my two-factor sign-in | Sign-in help (required) |
| `nf_account_change` | Change | Change the name / Change the email address / Close the account | Change or close an account (required) |
| `nf_new_name` | New name | Text | Change the name (required) |
| `nf_new_email` | New email address | Text | Change the email address (required) |

Fields of **Invite a new user** and **Family group change**:

| Field | Label | Type | Invite a new user | Family group change |
|---|---|---|---|---|
| `nf_person_name` | Their full name | Text | Required | — |
| `nf_person_email` | Their email address | Text | Required | — |
| `nf_group_change` | Change | Add people / Remove people / New group / Change contact | — | Required |
| `nf_invite_new_family` | Start a new family group for them | Check | Optional | — |
| `nf_family_group` | Family group | Picker (NF Family Group) | Optional (hidden when the box is ticked) | Optional (empty for a new group) |
| `nf_new_family_group` | New family group name | Text | Optional, only when the box is ticked | Optional |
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
| Invite a new user | Creates the account (type *Internal*), adds it to **Jellyfin Users** and to the family group. With *Start a new family group for them*, it creates `Family - <name>` with the new account as its only member and family contact. Then it emails a set-password link (valid 7 days), writes the username on the ticket, replies, sets the ticket to *Resolved* | Replies "not approved" with your message, sets the ticket to *Closed* |
| Family group change | Creates the group if it does not exist yet (except to remove people), adds or removes the picked people, sets the family contact, replies, sets *Resolved* | Same as above |
| Access to an app | Adds the account to the app's group. For the **Switch shop** it also creates the Aerofoil account (see [Switch shop accounts](#switch-shop-accounts)) | Same as above |
| Sign-in help: invitation | Emails a set-password link (valid 7 days). The push shows ⚠ if the account signed in before | Same as above |
| Sign-in help: two-factor | Deletes every two-factor device of the account (TOTP apps, passkeys and security keys, recovery codes, email, SMS, Duo). The push lists them. The MFA stage skips users with no device, so the user then signs in with the password only, until they set up two-factor again | Same as above |
| Change or close an account | Changes the name or the email, or makes the account inactive (nothing is deleted) | Same as above |

For the last three, every result also writes the username on the ticket.
**n8n never changes an admin account** (a superuser, or a member of a
superuser group or of a group named `... Admins`): it says so with ⚠
and leaves the ticket open for you.

A new email address changes the sign-in for every app. Apps that match
people by email (Help Desk, Seerr) can see the new address as a new user.

**A new family group on an invite:** its name is, in this order, the
*Family group name* you type in the approval form, *New family group
name* on the ticket, or a suggestion from the invitee's surname (shown
with ⚠). If a group with that name exists already, n8n only adds the
new account to it. It does not make them its family contact, and it
leaves the ticket open for you.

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
| See users and groups | Delete users |
| Create users and groups | Add anyone to a superuser group (authentik refuses) |
| Change users: name, email, active (any user) | Change groups it did not create, except adding to the app groups |
| Send a set-password email (any user) | Change authentik's settings, flows or apps |
| See and delete two-factor devices (any user) | |
| Add members to the app groups (**Jellyfin Users** and the others with `self_service_app`) | |
| Change, and add or remove members of, the groups it created | |

The rights on users and devices apply to every user, admins too. Only the
workflows keep n8n away from admin accounts, and an admin approves every
request. So keep the `n8n-automation` token secret, as an admin password:
with it, someone could change an admin's email address and take over the
account, or put a user in any group that is not a superuser group (for
example **Lab Admins**: `change_user` can also set a user's groups). If it
leaks, rotate it at once (authentik, *Directory* >
*Tokens and App passwords*, then the n8n SopsSecret).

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
| Helpdesk: Access to an app | `…/webhook/helpdesk-app-access` |
| Helpdesk: Sign-in help | `…/webhook/helpdesk-sign-in-help` |
| Helpdesk: Change or close an account | `…/webhook/helpdesk-account-change` |
| Alert: workflow failed | n8n's error workflow for all of them |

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

!!! warning "Do not send set-password emails from the authentik admin"
    authentik puts the address of the page you work on into the links of
    its emails. The admin is on `auth.lab.pcenicni.dev`, so **Send
    recovery link**, **Create recovery link** and invitations made there
    link to that internal address, which does not open outside the home
    network. Send these emails one of these ways:

    - **n8n is up:** open a Sign-in help ticket, *Send my invitation
      email again*, for the user and approve it. n8n asks authentik as
      `auth.nikflix.ca`, so the link is `https://auth.nikflix.ca/...`.
    - **n8n is down:** tell the user to open `https://auth.nikflix.ca`,
      click *Forgot username or password?* and type their email address.
      The reset starts on the public address, so its link does too.

### Invite a new user

1. Check the request: does the requester know the person, and is the
   email address theirs?
2. *Users* > *Create*. Set the username, the name and the email from the
   ticket. Type: *Internal*.
3. Add the user to **Jellyfin Users**, so they can watch. Requests and
   Help Desk are open to every user.
4. If the ticket names a family group, add the user to that group too.
5. Get the set-password email to the user as the warning above says. Do
   not use **Send recovery link** on the user's page: its link goes to
   the internal address. Do not send a password through the ticket.
6. Reply on the ticket: the account exists, and they should look for the
   email (or, if n8n is down, use *Forgot username or password?* on
   `https://auth.nikflix.ca`).

### Family group change

| Change | Do this in authentik |
|---|---|
| Add people to a family group | Open the group > *Users* > *Add existing user*. |
| Remove people from a family group | Open the group > *Users*, select them, *Remove*. This does not stop them from watching. |
| Create a new family group | *Groups* > *Create*, name `Family - <name>`. Add the people, then set the contact as in the next row. |
| Change the family contact | Open the group > *Edit* > *Attributes*: `contact: <username>`. The contact must be one of the group's members or another account. |

Somebody under *Anyone else* who has no account yet needs an
[invite](#invite-a-new-user) first. Ask the requester to open one.

### Access to an app, sign-in help, account changes

| Request | Do this in authentik |
|---|---|
| Access to an app | Open the app's group (*NF App* in Helpdesk shows which) > *Users* > *Add existing user*. |
| Send the invitation again | Not from the authentik admin (internal link). Open a Sign-in help ticket for them, or tell them to use *Forgot username or password?* on `https://auth.nikflix.ca` (see the warning above). |
| Remove two-factor | Open the user > *MFA authenticators*, delete each device. |
| Change the name or email | Open the user > *Edit*. |
| Close the account | Open the user > *Deactivate*. To open it again: *Activate*. |

Check first that the requester may ask for this account: their own, or
someone in their family group.

## Run the sync now

n8n starts this sync itself after it creates or changes an account or
family group. It creates a Job from the CronJob, as the command below
does, with the token of the `n8n-helpdesk-sync` service account
(`argocd/dev/manifests/n8n/helpdesk-sync-access.yaml`). That account may
only read this CronJob and create Jobs in the `helpdesk` namespace. If
the Job cannot start, the workflow continues and the 15-minute run
catches up.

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
the row count of each list, the `nf_` custom fields and the form script.

To add another request: add its name to `REQUESTS`, its fields to
`CUSTOM_FIELDS`, `DEFAULT` and `TEMPLATES`, and a line to `DEFAULT_ABOUT`
and `NEW_TICKET_JS` (its subject) in the script, and run it. Add its
workflow to `scripts/n8n/build_workflows.py`, its webhook to
`n8n_link.py`, and a row to the table at the top of this page. Frappe cannot change the type
of an existing field: give a field a new name instead, or delete the old
custom field first (the script does this once for `nf_family_group`).
