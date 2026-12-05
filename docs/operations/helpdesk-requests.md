# Help desk request templates

<p class="lead">Forms in Nikflix Help Desk for account requests (invite
someone, change a family group), and how an agent carries them out in
authentik.</p>

| Template | Use it to | Link (`help.nikflix.ca`) |
|---|---|---|
| **Invite a new user** | Ask for an account for someone new | [`/helpdesk/tickets/new/Invite a new user`](https://help.nikflix.ca/helpdesk/tickets/new/Invite%20a%20new%20user) |
| **Family group change** | Add people to a family group, start a new group, or remove people | [`/helpdesk/tickets/new/Family group change`](https://help.nikflix.ca/helpdesk/tickets/new/Family%20group%20change) |
| Default | Everything else. Its intro text links to the two forms above | [`/helpdesk/tickets/new`](https://help.nikflix.ca/helpdesk/tickets/new) |

Any signed-in user can open these forms. An agent approves each request
before anything changes.

## Fields

The templates use custom fields on *HD Ticket*. All their names start
with `nf_`, and they show in the ticket's *Request details* section.

| Field | Label | Invite a new user | Family group change |
|---|---|---|---|
| `nf_person_name` | Their full name | Required | — |
| `nf_person_email` | Their email address | Required | — |
| `nf_family_group` | Family group | Optional | Required |
| `nf_group_change` | Change (add / create / remove) | — | Required |
| `nf_members` | People (one per line: name, email) | — | Required |
| `nf_authentik_username` | authentik username | Agents only | Agents only |

A family or household name is something the requester types. The
repository does not list families or people.

## Carry out a request

Do the steps in authentik (`auth.lab.pcenicni.dev`, *Directory*), then
write the username in **authentik username** and close the ticket.

### Invite a new user

1. Check the request: does the requester know the person, and is the
   email address theirs?
2. *Users* > *Create*. Set the username, the name and the email from the
   ticket. Type: *Internal*.
3. Add the user to **Jellyfin Users**. This group gives access to
   Jellyfin (the LDAP outpost lets only its members sign in). Requests
   and Help Desk are open to every user.
4. If the ticket names a family group, add the user to that group too
   (see below).
5. On the user's page, click **Send recovery link**. The user gets an
   email from the recovery flow and sets their own password. Do not
   send a password through the ticket.
6. Reply on the ticket: the account exists, and they should look for the
   email.

### Family group change

A family group is an authentik group that links the accounts of one
household. It gives no access by itself. Access still comes from
**Jellyfin Users**, so a person must be a direct member of that group to
watch.

- **Name:** `Family - <name>`, for example `Family - Smith`.
- **Members:** add them by hand in the UI. Do not put family groups or
  their members in the authentik blueprint: a blueprint sets a group's
  member list on every apply and would remove the people you add by
  hand.

| Change | Do this |
|---|---|
| Create a new family group | *Groups* > *Create*, name `Family - <name>`. Then add the people as below. |
| Add people | Open the group > *Users* > *Add existing user*. Make sure each person is also in **Jellyfin Users**. |
| Remove people | Open the group > *Users*, select them, *Remove*. To stop someone from watching, also remove them from **Jellyfin Users**. |

Somebody in the list who has no account yet needs an
[invite](#invite-a-new-user) first. Ask the requester to open one.

## After a site rebuild

The templates and fields are site data in Helpdesk's database, not in
git. The script
[`scripts/helpdesk/request_templates.py`](https://github.com/nikpcenicni/Nikflix/blob/main/scripts/helpdesk/request_templates.py)
creates them again. You can run it more than once: it updates the
templates in place, and it also overwrites the Default template's intro
text.

```sh
export KUBECONFIG=development/talos/kubeconfig
kubectl -n helpdesk exec -i deploy/helpdesk-gunicorn -- bash -lc \
  'cd /home/frappe/frappe-bench && bench --site helpdesk.lab.pcenicni.dev console' \
  < scripts/helpdesk/request_templates.py | grep HDTEMPLATES
```

The output is one `HDTEMPLATES:` line that lists each template's fields
and the seven `nf_` custom fields.

To add another form: add its fields to `CUSTOM_FIELDS` and the template
to `TEMPLATES` in the script, run it, then add a link to `DEFAULT_ABOUT`
and to the table at the top of this page.
