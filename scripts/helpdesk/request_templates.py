# Request templates for Nikflix Help Desk (Frappe Helpdesk).
#
# Creates or updates, every time it runs:
#   - three lookup lists for the pickers, filled from authentik every 15
#     minutes by the helpdesk-directory-sync CronJob
#     (argocd/dev/manifests/helpdesk-directory-sync/):
#       NF Account       people, by display name
#       NF Family Group  authentik groups named "Family - <name>"
#       NF App           apps people can ask access to: authentik groups
#                        with the attribute `self_service_app`
#     Requesters can read only the names (and an app's description).
#     Username, email, family groups, contact, members and an app's group
#     are permission level 1: agents only.
#   - the custom HD Ticket fields the templates use (all named nf_*),
#   - one ticket template per request (REQUESTS below), for agents,
#   - the Default template: a "What do you need?" picker and, under it, the
#     fields of every request, shown only for the request picked,
#   - the form script "Nikflix: new ticket form" (NEW_TICKET_JS): on the
#     Default form it hides Subject and Description until a request is
#     picked, and makes both optional (it fills them in on submit).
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

# The "What do you need?" choices. The names are also the ticket template
# names, and n8n and the Helpdesk webhooks match them: keep them in step
# with scripts/n8n/build_workflows.py and
# argocd/dev/manifests/helpdesk-directory-sync/n8n_link.py.
GENERAL = "A question or a problem"
APP = "Access to an app"
SIGNIN = "Sign-in help"
ACCOUNT = "Change or close an account"
INVITE = "Invite a new user"
FAMILY = "Family group change"
REQUESTS = [APP, SIGNIN, ACCOUNT, INVITE, FAMILY]  # each has an n8n workflow
FOR_SOMEONE = [APP, SIGNIN, ACCOUNT]  # these ask "Which account?"

SIGNIN_RESEND = "Send my invitation email again"
SIGNIN_2FA = "Remove my two-factor sign-in (lost phone or key)"
ACCOUNT_NAME = "Change the name"
ACCOUNT_EMAIL = "Change the email address"
ACCOUNT_CLOSE = "Close the account"

AGENTS_ONLY = 1  # permlevel that only agents (and System Managers) can read


def shown_for(*types):
    """depends_on (JavaScript, in the browser): show a request field
    - on the Default form, when the "What do you need?" picker has that type,
    - on a ticket, when nf_request_type or its template is that type,
    - on a named template's form: it has no picker, so the value is
      undefined there (the Default form sets '').
    """
    names = json.dumps(list(types))
    return ("eval:doc.nf_request_type===undefined"
            f" || {names}.includes(doc.nf_request_type)"
            f" || {names}.includes(doc.template)")


def shown_unless_new_family(*types):
    """shown_for(), but hidden on an invite that starts a new family group."""
    return f"eval:({shown_for(*types)[5:]}) && !doc.nf_invite_new_family"


def shown_for_new_family_name():
    """New family group name: on Family group change, and on an invite that
    starts a new family group."""
    # A named template's form has no picker (nf_request_type undefined):
    # only the Invite form has the checkbox, so its absence means Family.
    family = json.dumps([FAMILY])
    return ("eval:(doc.nf_request_type===undefined ? doc.nf_invite_new_family===undefined"
            f" : ({family}.includes(doc.nf_request_type) || {family}.includes(doc.template)))"
            f" || (({shown_for(INVITE)[5:]}) && !!doc.nf_invite_new_family)")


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
    "NF App": dict(
        autoname="field:app_name",
        title_field="app_name",
        sort_field="app_name",
        fields=[
            dict(fieldname="app_name", fieldtype="Data", label="App",
                 reqd=1, in_list_view=1),
            dict(fieldname="description", fieldtype="Small Text", label="Description",
                 description="From the authentik group attribute `self_service_description`."),
            dict(fieldname="group_name", fieldtype="Data", label="authentik group",
                 permlevel=AGENTS_ONLY, in_list_view=1,
                 description="Members of this group may use the app."),
        ],
    ),
}

CUSTOM_FIELDS = [
    dict(fieldname="nf_request_section", fieldtype="Section Break",
         label="Request details", insert_after="template", collapsible=1),
    dict(fieldname="nf_request_type", fieldtype="Select", label="What do you need?",
         options="\n" + "\n".join([GENERAL, *REQUESTS]), insert_after="nf_request_section"),
    dict(fieldname="nf_account", fieldtype="Link", options="NF Account",
         label="Which account?", insert_after="nf_request_type",
         description="Leave empty for your own account. Or pick someone in your family group.",
         depends_on=shown_for(*FOR_SOMEONE)),
    dict(fieldname="nf_app", fieldtype="Link", options="NF App", label="App",
         insert_after="nf_account",
         depends_on=shown_for(APP), mandatory_depends_on=required_for(APP)),
    dict(fieldname="nf_signin_help", fieldtype="Select", label="Help with",
         options="\n" + "\n".join([SIGNIN_RESEND, SIGNIN_2FA]), insert_after="nf_app",
         depends_on=shown_for(SIGNIN), mandatory_depends_on=required_for(SIGNIN)),
    dict(fieldname="nf_account_change", fieldtype="Select", label="Change",
         options="\n" + "\n".join([ACCOUNT_NAME, ACCOUNT_EMAIL, ACCOUNT_CLOSE]),
         insert_after="nf_signin_help",
         depends_on=shown_for(ACCOUNT), mandatory_depends_on=required_for(ACCOUNT)),
    dict(fieldname="nf_new_name", fieldtype="Data", label="New name",
         insert_after="nf_account_change",
         depends_on=f"eval:doc.nf_account_change=={ACCOUNT_NAME!r}",
         mandatory_depends_on=f"eval:doc.nf_account_change=={ACCOUNT_NAME!r}"),
    dict(fieldname="nf_new_email", fieldtype="Data", options="Email",
         label="New email address", insert_after="nf_new_name",
         description="Their sign-in changes to this address.",
         depends_on=f"eval:doc.nf_account_change=={ACCOUNT_EMAIL!r}",
         mandatory_depends_on=f"eval:doc.nf_account_change=={ACCOUNT_EMAIL!r}"),
    dict(fieldname="nf_person_name", fieldtype="Data", label="Their full name",
         insert_after="nf_new_email",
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
    dict(fieldname="nf_invite_new_family", fieldtype="Check",
         label="Start a new family group for them", insert_after="nf_group_change",
         description="They become its family contact: the person we talk to "
                     "about the family's accounts.",
         depends_on=shown_for(INVITE)),
    dict(fieldname="nf_family_group", fieldtype="Link", options="NF Family Group",
         label="Family group", insert_after="nf_invite_new_family",
         description="Pick their family, if it has a group already. "
                     "Leave empty for a new group.",
         depends_on=shown_unless_new_family(INVITE, FAMILY)),
    dict(fieldname="nf_new_family_group", fieldtype="Data", label="New family group name",
         insert_after="nf_family_group",
         description="If the family has no group yet. For example: Smith. "
                     "Leave empty and we name it after the family contact.",
         depends_on=shown_for_new_family_name()),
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
         depends_on=shown_for(*REQUESTS)),
]

ABOUT_STYLE = "margin:0 0 .5rem"

SHARED_NOTE = (
    "<p>Leave <em>Which account?</em> empty for your own account. You can "
    "also ask for someone in your family group. Requests for anyone else "
    "are turned down. An admin checks every request before anything "
    "changes.</p>"
)

TEMPLATES = {
    APP: dict(
        about=(
            f'<p style="{ABOUT_STYLE}"><strong>Get access to an app.</strong> '
            "Pick the app. When we approve the request, the account can sign "
            "in to it with the usual Nikflix sign-in.</p>"
            "<p>Leave <em>Which account?</em> empty for your own account. You "
            "can also ask for someone in your family group. Requests for "
            "anyone else are turned down.</p>"
        ),
        fields=[
            dict(fieldname="nf_app", required=1),
            dict(fieldname="nf_account", placeholder="Me"),
            dict(fieldname="nf_authentik_username", visible_to="Agents",
                 editable_after_creation=1),
        ],
    ),
    SIGNIN: dict(
        about=(
            f'<p style="{ABOUT_STYLE}"><strong>Help to sign in.</strong> '
            "A forgotten password does not need a ticket: click "
            "<em>Forgot password</em> on the sign-in page.</p><ul>"
            f"<li><strong>{SIGNIN_RESEND}</strong>: for an account that was "
            "never used. We send a new link to set the password. It works for "
            "7 days.</li>"
            f"<li><strong>{SIGNIN_2FA}</strong>: we remove every sign-in app, "
            "passkey and security key from the account. Then it signs in with "
            "the password only, until you set up two-factor again in your "
            "account settings.</li></ul>"
            "<p>If you cannot sign in, ask someone in your family to open this "
            "request for you and pick your account under <em>Which account?</em>.</p>"
        ),
        fields=[
            dict(fieldname="nf_signin_help", required=1),
            dict(fieldname="nf_account", placeholder="Me"),
            dict(fieldname="nf_authentik_username", visible_to="Agents",
                 editable_after_creation=1),
        ],
    ),
    ACCOUNT: dict(
        about=(
            f'<p style="{ABOUT_STYLE}"><strong>Change or close an account.</strong> '
            "Change the name or the email address of an account, or close an "
            "account that nobody uses any more. A closed account cannot sign "
            "in to anything. We can open it again if you ask.</p>" + SHARED_NOTE
        ),
        fields=[
            dict(fieldname="nf_account_change", required=1),
            dict(fieldname="nf_account", placeholder="Me"),
            dict(fieldname="nf_new_name", placeholder="Jane Smith"),
            dict(fieldname="nf_new_email", placeholder="jane@example.com"),
            dict(fieldname="nf_authentik_username", visible_to="Agents",
                 editable_after_creation=1),
        ],
    ),
    INVITE: dict(
        about=(
            f'<p style="{ABOUT_STYLE}"><strong>Invite someone to Nikflix.</strong> '
            "Tell us who they are. When we approve the request, they get an email "
            "to set up their account. With it they can watch on Jellyfin, make "
            "requests and open tickets here.</p>"
            "<p>Invite only people you know. Each person needs their own email "
            "address. If they belong to a family that already has a group, pick "
            "it, so we know who to contact about their account. If their family "
            "has no group yet, you can start one for them: they become its "
            "family contact.</p>"
        ),
        description_template=(
            "<p><strong>How do you know them?</strong></p><p></p>"
            "<p><strong>Anything else we should know?</strong> "
            "(for example, the devices they will watch on)</p><p></p>"
        ),
        fields=[
            dict(fieldname="nf_person_name", required=1, placeholder="Jane Smith"),
            dict(fieldname="nf_person_email", required=1, placeholder="jane@example.com"),
            dict(fieldname="nf_invite_new_family"),
            dict(fieldname="nf_family_group"),
            dict(fieldname="nf_new_family_group", placeholder="Smith"),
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
            f"<em>What do you need?</em>: {INVITE}), or write them under "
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
    f'<p style="{ABOUT_STYLE}"><strong>What do you need?</strong> '
    "Pick it from the list below:</p><ul>"
    f"<li><strong>{GENERAL}</strong>: anything else. Tell us what happened.</li>"
    f"<li><strong>{APP}</strong>: use another Nikflix app, for example Jellyfin.</li>"
    f"<li><strong>{SIGNIN}</strong>: send an invitation email again, or remove "
    "two-factor sign-in after you lost your phone or key. A forgotten password "
    "does not need a ticket: click <em>Forgot password</em> on the sign-in page.</li>"
    f"<li><strong>{ACCOUNT}</strong>: a new name or email address, or close an "
    "account.</li>"
    f"<li><strong>{INVITE}</strong>: an account for someone you know, and if "
    "you want, a new family group with them as its family contact.</li>"
    f"<li><strong>{FAMILY}</strong>: add or remove people, start a family group, "
    "or change who we contact about a family's accounts.</li></ul>"
    "<p>Subject and description are optional for these requests.</p>"
)

# The Default form (the only one the customer portal shows): the picker,
# then the fields of every request. shown_for() hides those that do not
# belong to the request picked.
DEFAULT = dict(
    about=DEFAULT_ABOUT,
    fields=[
        dict(fieldname="nf_request_type", placeholder="Choose one"),
        dict(fieldname="nf_app"),
        dict(fieldname="nf_signin_help"),
        dict(fieldname="nf_account_change"),
        dict(fieldname="nf_account", placeholder="Me"),
        dict(fieldname="nf_new_name", placeholder="Jane Smith"),
        dict(fieldname="nf_new_email", placeholder="jane@example.com"),
        dict(fieldname="nf_person_name", placeholder="Jane Smith"),
        dict(fieldname="nf_person_email", placeholder="jane@example.com"),
        dict(fieldname="nf_group_change"),
        dict(fieldname="nf_invite_new_family"),
        dict(fieldname="nf_family_group"),
        dict(fieldname="nf_new_family_group", placeholder="Smith"),
        dict(fieldname="nf_family_contact"),
    ] + [dict(fieldname=f"nf_member_{i}") for i in range(1, 6)] + [
        dict(fieldname="nf_members", placeholder="Jane Smith, jane@example.com"),
        dict(fieldname="nf_authentik_username", visible_to="Agents",
             editable_after_creation=1),
    ],
)

# Form script for the new-ticket form (portal /help/my-tickets/new and the
# agent desk). Helpdesk's form always asks for Subject and Description, and
# a template cannot change that: both are built into the page, outside the
# template's fields. So this script works on the page itself:
#   - until "What do you need?" has a value, it hides Subject, Description
#     and Attachments, and blocks Create ticket with a message;
#   - after that, it shows them marked "(optional)", and on Create ticket
#     fills an empty Subject from the request and an empty Description
#     with NO_DESCRIPTION, before the form checks them.
# It finds the fields by their markup: Subject is the input with
# maxlength 140, Description the Tiptap editor (.ProseMirror, whose DOM
# node holds the editor as .editor). Check it after a Helpdesk upgrade.
# Named templates (agent desk) have no picker: the script does nothing.
NO_DESCRIPTION = "No description given."
FORM_SCRIPT_NAME = "Nikflix: new ticket form"
NEW_TICKET_JS = r"""// Built by scripts/helpdesk/request_templates.py: change it there.
function setupForm({ doc, toast }) {
  if (!("nf_request_type" in doc)) return {};
  const C = __CONSTANTS__;
  if (!document.getElementById("nf-new-ticket-style")) {
    const style = document.createElement("style");
    style.id = "nf-new-ticket-style";
    style.textContent =
      "[data-nf-optional] label [aria-hidden=true], [data-nf-optional] label .sr-only { display: none }" +
      " [data-nf-optional] label::after, [data-nf-optional] > span:first-child::after" +
      " { content: ' (optional)'; opacity: .7 }";
    document.head.appendChild(style);
  }
  const join = (parts, sep) => parts.filter(Boolean).join(sep);
  const subjectFor = (type, editor) => {
    const forWhom = doc.nf_account ? ` for ${doc.nf_account}` : "";
    const detail = {
      [C.APP]: () => join([doc.nf_app], "") + forWhom,
      [C.SIGNIN]: () => join([doc.nf_signin_help], "") + forWhom,
      [C.ACCOUNT]: () => join([doc.nf_account_change], "") + forWhom,
      [C.INVITE]: () => doc.nf_person_name,
      [C.FAMILY]: () => join([doc.nf_group_change, doc.nf_family_group || doc.nf_new_family_group], ": "),
    }[type];
    if (detail) return join([type, detail()], ": ");
    const text = editor ? editor.getText().trim().replace(/\s+/g, " ") : "";
    return text ? (text.length > 80 ? text.slice(0, 79) + "…" : text) : type;
  };
  const bind = (root, pm) => {
    root.dataset.nfBound = "1";
    const grid = root.firstElementChild;
    const subject = root.querySelector('input[maxlength="140"]');
    const blocks = [...grid.children];
    const subjectBlock = blocks.find((b) => subject && b.contains(subject));
    const descBlock = blocks.find((b) => b.contains(pm));
    if (!subjectBlock || !descBlock) return;
    const attachBlock = blocks.find((b) => b !== descBlock && b.querySelector('input[type="file"]'));
    subjectBlock.dataset.nfOptional = "";
    descBlock.dataset.nfOptional = "";
    subject.removeAttribute("required");
    const show = () => {
      if (!root.isConnected) return clearInterval(timer);
      const on = !!doc.nf_request_type;
      for (const b of [subjectBlock, descBlock, attachBlock]) if (b) b.style.display = on ? "" : "none";
    };
    const timer = setInterval(show, 150);
    show();
    // Capture phase: runs before the button's own click handler.
    root.addEventListener("click", (e) => {
      const button = e.target.closest("button");
      if (!button || grid.contains(button)) return;
      const type = doc.nf_request_type;
      if (!type) {
        e.stopPropagation();
        e.preventDefault();
        toast.error(C.CHOOSE_FIRST);
        return;
      }
      const editor = pm.editor;
      if (!subject.value.trim()) {
        subject.value = subjectFor(type, editor).slice(0, 140);
        subject.dispatchEvent(new Event("input", { bubbles: true }));
      }
      if (editor && editor.isEmpty) {
        editor.commands.setContent(`<p><em>${C.NO_DESCRIPTION}</em></p>`, { emitUpdate: true });
      }
    }, true);
  };
  let tries = 0;
  const find = () => {
    const pm = [...document.querySelectorAll(".portal-reveal .ProseMirror")]
      .find((el) => !el.closest("[data-nf-bound]"));
    if (pm) bind(pm.closest(".portal-reveal"), pm);
    else if (tries++ < 100) setTimeout(find, 100);
  };
  find();
  return {};
}
""".replace("__CONSTANTS__", json.dumps(dict(
    APP=APP, SIGNIN=SIGNIN, ACCOUNT=ACCOUNT, INVITE=INVITE, FAMILY=FAMILY,
    NO_DESCRIPTION=NO_DESCRIPTION, CHOOSE_FIRST="Choose what you need first.",
)))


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


def nf_upsert_form_script():
    """The new-ticket form script (NEW_TICKET_JS). apply_on_new_page with
    apply_to_customer_portal 0: Helpdesk loads those scripts for the
    new-ticket form on both the portal and the agent desk."""
    name = FORM_SCRIPT_NAME
    exists = frappe.db.exists("HD Form Script", name)
    doc = frappe.get_doc("HD Form Script", name) if exists else frappe.new_doc("HD Form Script")
    doc.update(dict(dt="HD Ticket", apply_to="Form", enabled=1, apply_on_new_page=1,
                    apply_to_customer_portal=0, apply_to_knowledge_base=0,
                    script=NEW_TICKET_JS))
    if exists:
        doc.save(ignore_permissions=True)
    else:
        doc.name = name
        doc.insert(ignore_permissions=True, set_name=name)
    return doc.name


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
    summary["form_script"] = nf_upsert_form_script()
    frappe.db.commit()
    summary["doctypes"] = {n: frappe.db.count(n) for n in DOCTYPES}
    summary["custom_fields"] = frappe.get_all(
        "Custom Field", filters={"dt": "HD Ticket", "fieldname": ["like", "nf_%"]},
        pluck="fieldname")
    print("HDTEMPLATES:" + json.dumps(summary))


nf_main()
