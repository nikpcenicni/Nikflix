# Request templates for Nikflix Help Desk (Frappe Helpdesk).
#
# Creates or updates, every time it runs:
#   - two lookup lists for the pickers, filled from authentik every 15
#     minutes by the helpdesk-directory-sync CronJob
#     (argocd/dev/manifests/helpdesk-directory-sync/):
#       NF Account       people, by display name
#       NF Family Group  authentik groups named "Family - <name>"
#     Requesters can read only the names. Username, email, family groups,
#     contact and members are permission level 1: agents only.
#   - the custom HD Ticket fields the templates use (all named nf_*),
#   - the "Invite a new user" and "Family group change" ticket templates,
#   - the Default template: an "Account request" picker and, under it, the
#     fields of both requests, shown only for the request picked.
#
# Why the Default template carries the request fields: the customer portal
# (/help) has one new-ticket page, /help/my-tickets/new, and it always
# uses the Default template. /helpdesk/tickets/new/<template> is the agent
# desk only: it sends customers to the portal home. So customers ask for
# an account change on the Default form, and the ticket keeps template
# "Default" with nf_request_type set. The n8n webhooks and workflows match
# either nf_request_type or template. The two named templates stay for
# agents and for the tickets made with them before.
#
# Helpdesk keeps these in its database, not in git, so run this again after
# a site rebuild. It is safe to run more than once. Pipe it into the bench
# console of the gunicorn pod (see docs/services/help-desk-requests.md):
#
#   kubectl -n helpdesk exec -i deploy/helpdesk-gunicorn -- bash -lc \
#     'cd /home/frappe/frappe-bench && bench --site helpdesk.lab.pcenicni.dev console' \
#     < scripts/helpdesk/request_templates.py
#
# The script ends by printing one HDTEMPLATES:<json> summary line.
# Family and group names are not in this file on purpose: they come from
# authentik, so the repository does not list people.

import json

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

INVITE = "Invite a new user"
FAMILY = "Family group change"

AGENTS_ONLY = 1  # permlevel that only agents (and System Managers) can read


def shown_for(*types):
    """depends_on (JavaScript, in the browser): show a request field
    - on the Default form, when the Account request picker has that type,
    - on a ticket, when nf_request_type or its template is that type,
    - on a named template's form: it has no picker, so the value is
      undefined there (the Default form sets '').
    """
    names = json.dumps(list(types))
    return ("eval:doc.nf_request_type===undefined"
            f" || {names}.includes(doc.nf_request_type)"
            f" || {names}.includes(doc.template)")


def required_for(request):
    """mandatory_depends_on: also checked on the server, in Python, so keep
    it an expression that is valid in both languages."""
    return f"eval:doc.nf_request_type=={request!r}"


def nf_perms():
    return [
        dict(role="HD Customer", permlevel=0, read=1),
        dict(role="Agent", permlevel=0, read=1),
        dict(role="Agent", permlevel=AGENTS_ONLY, read=1),
        dict(role="System Manager", permlevel=0, read=1, write=1, create=1, delete=1),
        dict(role="System Manager", permlevel=AGENTS_ONLY, read=1, write=1),
    ]


DOCTYPES = {
    "NF Account": dict(
        autoname="field:full_name",
        title_field="full_name",
        sort_field="full_name",
        fields=[
            dict(fieldname="full_name", fieldtype="Data", label="Name",
                 reqd=1, in_list_view=1),
            dict(fieldname="ak_uid", fieldtype="Data", label="authentik uid",
                 permlevel=AGENTS_ONLY, unique=1),
            dict(fieldname="username", fieldtype="Data", label="Username",
                 permlevel=AGENTS_ONLY, in_list_view=1),
            dict(fieldname="email", fieldtype="Data", options="Email", label="Email",
                 permlevel=AGENTS_ONLY, in_list_view=1),
            dict(fieldname="family_groups", fieldtype="Small Text", label="Family groups",
                 permlevel=AGENTS_ONLY),
        ],
    ),
    "NF Family Group": dict(
        autoname="field:group_name",
        title_field="group_name",
        sort_field="group_name",
        fields=[
            dict(fieldname="group_name", fieldtype="Data", label="Family group",
                 reqd=1, in_list_view=1),
            dict(fieldname="contact", fieldtype="Link", options="NF Account",
                 label="Family contact", permlevel=AGENTS_ONLY, in_list_view=1,
                 description="From the authentik group attribute `contact` (a username)."),
            dict(fieldname="members", fieldtype="Small Text", label="Members",
                 permlevel=AGENTS_ONLY),
        ],
    ),
}

CUSTOM_FIELDS = [
    dict(fieldname="nf_request_section", fieldtype="Section Break",
         label="Request details", insert_after="template", collapsible=1),
    dict(fieldname="nf_request_type", fieldtype="Select", label="Account request",
         options=f"\n{INVITE}\n{FAMILY}", insert_after="nf_request_section",
         description="Leave empty for anything else."),
    dict(fieldname="nf_person_name", fieldtype="Data", label="Their full name",
         insert_after="nf_request_type",
         depends_on=shown_for(INVITE), mandatory_depends_on=required_for(INVITE)),
    dict(fieldname="nf_person_email", fieldtype="Data", options="Email",
         label="Their email address", insert_after="nf_person_name",
         description="The invitation is sent here. It becomes their sign-in.",
         depends_on=shown_for(INVITE), mandatory_depends_on=required_for(INVITE)),
    dict(fieldname="nf_group_change", fieldtype="Select", label="Change",
         options="\nAdd people to a family group"
                 "\nRemove people from a family group"
                 "\nCreate a new family group"
                 "\nChange the family contact",
         insert_after="nf_person_email",
         depends_on=shown_for(FAMILY), mandatory_depends_on=required_for(FAMILY)),
    dict(fieldname="nf_family_group", fieldtype="Link", options="NF Family Group",
         label="Family group", insert_after="nf_group_change",
         description="Pick their family, if it has a group already. "
                     "Leave empty for a new group.",
         depends_on=shown_for(INVITE, FAMILY)),
    dict(fieldname="nf_new_family_group", fieldtype="Data", label="New family group name",
         insert_after="nf_family_group",
         description="If the family has no group yet. For example: Smith. "
                     "Leave empty and we name it after the family contact.",
         depends_on=shown_for(FAMILY)),
    dict(fieldname="nf_family_contact", fieldtype="Link", options="NF Account",
         label="Family contact", insert_after="nf_new_family_group",
         description="Who we contact about this family's accounts.",
         depends_on=shown_for(FAMILY)),
] + [
    dict(fieldname=f"nf_member_{i}", fieldtype="Link", options="NF Account",
         label=f"Person {i}", insert_after=f"nf_member_{i - 1}" if i > 1 else "nf_family_contact",
         depends_on=shown_for(FAMILY))
    for i in range(1, 6)
] + [
    dict(fieldname="nf_members", fieldtype="Small Text", label="Anyone else",
         insert_after="nf_member_5",
         description="People not in the list: one per line, name and email.",
         depends_on=shown_for(FAMILY)),
    dict(fieldname="nf_authentik_username", fieldtype="Data",
         label="authentik username", insert_after="nf_members",
         description="Filled in by the agent who creates or changes the account.",
         depends_on=shown_for(INVITE, FAMILY)),
]

ABOUT_STYLE = "margin:0 0 .5rem"

TEMPLATES = {
    INVITE: dict(
        about=(
            f'<p style="{ABOUT_STYLE}"><strong>Invite someone to Nikflix.</strong> '
            "Tell us who they are. When we approve the request, they get an email "
            "to set up their account. With it they can watch on Jellyfin, make "
            "requests and open tickets here.</p>"
            "<p>Invite only people you know. Each person needs their own email "
            "address. If they belong to a family that already has a group, pick "
            "it, so we know who to contact about their account.</p>"
        ),
        description_template=(
            "<p><strong>How do you know them?</strong></p><p></p>"
            "<p><strong>Anything else we should know?</strong> "
            "(for example, the devices they will watch on)</p><p></p>"
        ),
        fields=[
            dict(fieldname="nf_person_name", required=1, placeholder="Jane Smith"),
            dict(fieldname="nf_person_email", required=1, placeholder="jane@example.com"),
            dict(fieldname="nf_family_group"),
            dict(fieldname="nf_authentik_username", visible_to="Agents",
                 editable_after_creation=1),
        ],
    ),
    FAMILY: dict(
        about=(
            f'<p style="{ABOUT_STYLE}"><strong>Change a family group.</strong> '
            "A family group lists the accounts of one family, and who we "
            "contact about them if something goes wrong. It does not change "
            "what anyone can watch.</p>"
            "<p>Pick the group and the people from the lists. Somebody who is "
            "not in the list needs an account first: invite them (a new ticket, "
            f"<em>Account request</em>: {INVITE}), or write them under "
            "<em>Anyone else</em>.</p>"
        ),
        description_template=(
            "<p><strong>Anything else we should know?</strong></p><p></p>"
        ),
        fields=[
            dict(fieldname="nf_group_change", required=1),
            dict(fieldname="nf_family_group",
                 placeholder="Pick the group (empty for a new group)"),
            dict(fieldname="nf_new_family_group", placeholder="Smith"),
            dict(fieldname="nf_family_contact"),
        ] + [dict(fieldname=f"nf_member_{i}") for i in range(1, 6)] + [
            dict(fieldname="nf_members",
                 placeholder="Jane Smith, jane@example.com"),
            dict(fieldname="nf_authentik_username", visible_to="Agents",
                 editable_after_creation=1),
        ],
    ),
}

DEFAULT_ABOUT = (
    f'<p style="{ABOUT_STYLE}"><strong>Need an account change?</strong> '
    "Pick it under <em>Account request</em> below:</p><ul>"
    f"<li><strong>{INVITE}</strong>: ask for an account for someone you know. "
    "When we approve it, they get an email to set up their account.</li>"
    f"<li><strong>{FAMILY}</strong>: add or remove people, start a family "
    "group, or change who we contact about a family's accounts. It does not "
    "change what anyone can watch.</li></ul>"
    "<p>Otherwise, leave it empty and tell us what you need.</p>"
)

# The Default form (the only one the customer portal shows): the picker,
# then the fields of both requests. shown_for() hides those that do not
# belong to the request picked.
DEFAULT = dict(
    about=DEFAULT_ABOUT,
    fields=[
        dict(fieldname="nf_request_type", placeholder="Something else"),
        dict(fieldname="nf_person_name", placeholder="Jane Smith"),
        dict(fieldname="nf_person_email", placeholder="jane@example.com"),
        dict(fieldname="nf_group_change"),
        dict(fieldname="nf_family_group"),
        dict(fieldname="nf_new_family_group", placeholder="Smith"),
        dict(fieldname="nf_family_contact"),
    ] + [dict(fieldname=f"nf_member_{i}") for i in range(1, 6)] + [
        dict(fieldname="nf_members", placeholder="Jane Smith, jane@example.com"),
        dict(fieldname="nf_authentik_username", visible_to="Agents",
             editable_after_creation=1),
    ],
)


def nf_upsert_template(name, spec):
    if frappe.db.exists("HD Ticket Template", name):
        doc = frappe.get_doc("HD Ticket Template", name)
    else:
        doc = frappe.new_doc("HD Ticket Template")
        doc.template_name = name
    doc.about = spec["about"]
    if "description_template" in spec:
        doc.description_template = spec["description_template"]
    doc.set("fields", [])
    for row in spec["fields"]:
        doc.append("fields", dict(
            fieldname=row["fieldname"],
            required=row.get("required", 0),
            visible_to=row.get("visible_to", "Everyone"),
            editable_after_creation=row.get("editable_after_creation", 0),
            placeholder=row.get("placeholder"),
        ))
    doc.save(ignore_permissions=True)
    return [r.fieldname for r in doc.fields]


def nf_upsert_doctype(name, spec):
    exists = frappe.db.exists("DocType", name)
    doc = frappe.get_doc("DocType", name) if exists else frappe.new_doc("DocType")
    doc.update(dict(
        name=name, module="Custom", custom=1, track_changes=0, sort_order="ASC",
        autoname=spec["autoname"], title_field=spec["title_field"],
        sort_field=spec["sort_field"], search_fields="",
    ))
    doc.set("fields", spec["fields"])
    doc.set("permissions", nf_perms())
    if exists:
        doc.save(ignore_permissions=True)
    else:
        doc.insert(ignore_permissions=True)


def nf_main():
    for name, spec in DOCTYPES.items():
        nf_upsert_doctype(name, spec)
    # One-time migration: the first version had nf_family_group as free
    # text. Frappe cannot change a field's type, so drop the old field; it
    # comes back as a picker below.
    old = "HD Ticket-nf_family_group"
    if frappe.db.get_value("Custom Field", old, "fieldtype") == "Data":
        frappe.delete_doc("Custom Field", old, ignore_permissions=True)
    create_custom_fields({"HD Ticket": CUSTOM_FIELDS}, update=True)
    summary = {n: nf_upsert_template(n, s) for n, s in TEMPLATES.items()}
    summary["Default"] = nf_upsert_template("Default", DEFAULT)
    frappe.db.commit()
    summary["doctypes"] = {n: frappe.db.count(n) for n in DOCTYPES}
    summary["custom_fields"] = frappe.get_all(
        "Custom Field", filters={"dt": "HD Ticket", "fieldname": ["like", "nf_%"]},
        pluck="fieldname")
    print("HDTEMPLATES:" + json.dumps(summary))


nf_main()
