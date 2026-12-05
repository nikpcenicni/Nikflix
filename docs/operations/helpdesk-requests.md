# Help desk request templates

<p class="lead">Forms in Nikflix Help Desk for account requests (invite
someone, change a family group), the account and group pickers on them,
and how an agent carries the requests out in authentik.</p>

| Template | Use it to | Link (`help.nikflix.ca`) |
|---|---|---|
| **Invite a new user** | Ask for an account for someone new | [`/helpdesk/tickets/new/Invite a new user`](https://help.nikflix.ca/helpdesk/tickets/new/Invite%20a%20new%20user) |
| **Family group change** | Add or remove people, start a family group, or change who we contact | [`/helpdesk/tickets/new/Family group change`](https://help.nikflix.ca/helpdesk/tickets/new/Family%20group%20change) |
| Default | Everything else. Its intro text links to the two forms above | [`/helpdesk/tickets/new`](https://help.nikflix.ca/helpdesk/tickets/new) |

Any signed-in user can open these forms. An agent approves each request
before anything changes.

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

## Carry out a request

Do the steps in authentik (`auth.lab.pcenicni.dev`, *Directory*), then
write the username in **authentik username** and close the ticket.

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
