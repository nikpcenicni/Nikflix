# Request templates for Nikflix Help Desk (Frappe Helpdesk).
#
# Creates or updates, every time it runs:
#   - the custom HD Ticket fields the templates use (all named nf_*),
#   - the "Invite a new user" and "Family group change" ticket templates,
#   - the "about" text of the Default template, which links to both.
#
# Helpdesk keeps these in its database, not in git, so run this again after
# a site rebuild. It is safe to run more than once. Pipe it into the bench
# console of the gunicorn pod (see docs/operations/helpdesk-requests.md):
#
#   kubectl -n helpdesk exec -i deploy/helpdesk-gunicorn -- bash -lc \
#     'cd /home/frappe/frappe-bench && bench --site helpdesk.lab.pcenicni.dev console' \
#     < scripts/helpdesk/request_templates.py
#
# The script ends by printing one HDTEMPLATES:<json> summary line.
# Family and group names are not in this file on purpose: the requester
# types them, so the repository does not list people.

import json

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

NEW_TICKET = "/helpdesk/tickets/new/"
INVITE = "Invite a new user"
FAMILY = "Family group change"

CUSTOM_FIELDS = [
    dict(fieldname="nf_request_section", fieldtype="Section Break",
         label="Request details", insert_after="template", collapsible=1),
    dict(fieldname="nf_person_name", fieldtype="Data", label="Their full name",
         insert_after="nf_request_section"),
    dict(fieldname="nf_person_email", fieldtype="Data", options="Email",
         label="Their email address", insert_after="nf_person_name",
         description="The invitation is sent here. It becomes their sign-in."),
    dict(fieldname="nf_family_group", fieldtype="Data", label="Family group",
         insert_after="nf_person_email",
         description="The family or household the people belong to, for example Smith family."),
    dict(fieldname="nf_group_change", fieldtype="Select", label="Change",
         options="\nAdd people to an existing family group"
                 "\nCreate a new family group"
                 "\nRemove people from a family group",
         insert_after="nf_family_group"),
    dict(fieldname="nf_members", fieldtype="Small Text", label="People",
         insert_after="nf_group_change",
         description="One per line: name and the email address they sign in with."),
    dict(fieldname="nf_authentik_username", fieldtype="Data",
         label="authentik username", insert_after="nf_members",
         description="Filled in by the agent who creates or changes the account."),
]

ABOUT_STYLE = "margin:0 0 .5rem"

TEMPLATES = {
    INVITE: dict(
        about=(
            f'<p style="{ABOUT_STYLE}"><strong>Invite someone to Nikflix.</strong> '
            "Tell us who they are. When we approve the request, they get an email "
            "to set up their account. With it they can watch on Jellyfin, make "
            "requests and open tickets here.</p>"
            "<p>Invite only people you know. Each person needs their own email address.</p>"
        ),
        description_template=(
            "<p><strong>How do you know them?</strong></p><p></p>"
            "<p><strong>Anything else we should know?</strong> "
            "(for example, the devices they will watch on)</p><p></p>"
        ),
        fields=[
            dict(fieldname="nf_person_name", required=1, placeholder="Jane Smith"),
            dict(fieldname="nf_person_email", required=1, placeholder="jane@example.com"),
            dict(fieldname="nf_family_group", required=0,
                 placeholder="Leave empty if they are not part of a family group"),
            dict(fieldname="nf_authentik_username", visible_to="Agents",
                 editable_after_creation=1),
        ],
    ),
    FAMILY: dict(
        about=(
            f'<p style="{ABOUT_STYLE}"><strong>Change a family group.</strong> '
            "A family group links the accounts of one household, so they share "
            "the same access. Use this form to add people to a group, start a "
            "new group or remove people.</p>"
            "<p>Everyone you list must already have an account. To add someone "
            f'new, first <a href="{NEW_TICKET}{INVITE}">invite them</a>.</p>'
        ),
        description_template=(
            "<p><strong>Why is this change needed?</strong></p><p></p>"
        ),
        fields=[
            dict(fieldname="nf_group_change", required=1),
            dict(fieldname="nf_family_group", required=1, placeholder="Smith family"),
            dict(fieldname="nf_members", required=1,
                 placeholder="Jane Smith, jane@example.com\nJohn Smith, john@example.com"),
            dict(fieldname="nf_authentik_username", visible_to="Agents",
                 editable_after_creation=1),
        ],
    ),
}

DEFAULT_ABOUT = (
    f'<p style="{ABOUT_STYLE}"><strong>Need an account change?</strong> '
    "Use one of these forms instead:</p><ul>"
    f'<li><a href="{NEW_TICKET}{INVITE}">Invite a new user</a></li>'
    f'<li><a href="{NEW_TICKET}{FAMILY}">Family group change</a>: '
    "add people to a family group, start a new one, or remove people</li></ul>"
)


def nf_upsert_template(name, spec):
    if frappe.db.exists("HD Ticket Template", name):
        doc = frappe.get_doc("HD Ticket Template", name)
    else:
        doc = frappe.new_doc("HD Ticket Template")
        doc.template_name = name
    doc.about = spec["about"]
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


def nf_main():
    create_custom_fields({"HD Ticket": CUSTOM_FIELDS}, update=True)
    summary = {n: nf_upsert_template(n, s) for n, s in TEMPLATES.items()}
    frappe.db.set_value("HD Ticket Template", "Default", "about", DEFAULT_ABOUT)
    frappe.db.commit()
    summary["Default"] = "about updated"
    summary["custom_fields"] = frappe.get_all(
        "Custom Field", filters={"dt": "HD Ticket", "fieldname": ["like", "nf_%"]},
        pluck="fieldname")
    print("HDTEMPLATES:" + json.dumps(summary))


nf_main()
