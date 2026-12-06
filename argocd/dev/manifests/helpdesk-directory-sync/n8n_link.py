"""Connect Helpdesk to n8n (self-service approvals).

Runs after sync.py in the helpdesk-directory-sync CronJob, every 15
minutes, and keeps these Helpdesk records as described here (site data,
so they come back by themselves after a site rebuild):

  User  n8n@example.com  System User, role Agent, an active HD
        Agent, with the API key and secret from the helpdesk-n8n Secret.
        n8n uses it to read tickets, comment, reply and close them.
        The address is not a mailbox (example.com is reserved): nothing can be delivered to it.
  Webhook  "n8n: ..."  (WEBHOOKS below), all with the shared secret in
        the X-Nikflix-Secret header:
          - one per request template: a new ticket with that template,
            or with nf_request_type set to it, POSTs {"ticket", "template"};
            n8n reads the ticket itself;
          - "Ticket reply" and "Ticket status": an agent reply, or a ticket
            set to Resolved / Closed, so n8n can notify the requester on
            their Gotify application "Nikflix" (via gotify-bridge).

If the helpdesk-n8n Secret is not there yet, it does nothing.
See docs/services/help-desk-requests.md.
"""

import json
import os

BENCH = "/home/frappe/frappe-bench"
SITE = os.environ["FRAPPE_SITE"]
N8N_URL = "http://n8n.n8n.svc.cluster.local:5678/webhook/"
USER = "n8n@example.com"
TICKET_JSON = '{"ticket": {{ doc.name | tojson }}, "template": {{ doc.template | tojson }}}'


def request(template):
    """A request ticket: made with that template (agent desk), or on the
    portal's Default form with nf_request_type set to it
    (scripts/helpdesk/request_templates.py)."""
    return f"doc.template == {template!r} or doc.get('nf_request_type') == {template!r}"


# name -> (doctype, event, condition, n8n webhook path, JSON body)
WEBHOOKS = {
    "n8n: Invite a new user": ("HD Ticket", "after_insert", request("Invite a new user"),
                               "helpdesk-invite-user", TICKET_JSON),
    "n8n: Family group change": ("HD Ticket", "after_insert", request("Family group change"),
                                 "helpdesk-family-group", TICKET_JSON),
    "n8n: Access to an app": ("HD Ticket", "after_insert", request("Access to an app"),
                              "helpdesk-app-access", TICKET_JSON),
    "n8n: Sign-in help": ("HD Ticket", "after_insert", request("Sign-in help"),
                          "helpdesk-sign-in-help", TICKET_JSON),
    "n8n: Change or close an account": ("HD Ticket", "after_insert", request("Change or close an account"),
                                        "helpdesk-account-change", TICKET_JSON),
    # Personal notifications (Gotify, via gotify-bridge): agent replies, and
    # tickets set to Resolved or Closed.
    "n8n: Ticket reply": ("Communication", "after_insert",
                          'doc.reference_doctype == "HD Ticket" and doc.sent_or_received == "Sent"',
                          "helpdesk-ticket-update",
                          '{"ticket": {{ doc.reference_name | tojson }}, "kind": "reply", '
                          '"text": {{ (doc.content or "") | striptags | truncate(400) | tojson }}}'),
    "n8n: Ticket status": ("HD Ticket", "on_update",
                           'doc.has_value_changed("status") and doc.status in ("Resolved", "Closed")',
                           "helpdesk-ticket-update",
                           '{"ticket": {{ doc.name | tojson }}, "kind": "status", "status": {{ doc.status | tojson }}}'),
}


def main():
    secret = os.environ.get("N8N_WEBHOOK_SECRET")
    key = os.environ.get("FRAPPE_API_KEY")
    api_secret = os.environ.get("FRAPPE_API_SECRET")
    if not (secret and key and api_secret):
        print("N8NLINK:" + json.dumps({"skipped": "no helpdesk-n8n Secret"}))
        return

    os.chdir(f"{BENCH}/sites")
    import frappe
    from frappe.utils.password import get_decrypted_password

    frappe.init(site=SITE, sites_path=".")
    frappe.connect()
    changed = []
    try:
        # API user
        if not frappe.db.exists("User", USER):
            frappe.get_doc({
                "doctype": "User", "email": USER, "first_name": "n8n",
                "last_name": "automation", "user_type": "System User",
                "send_welcome_email": 0, "enabled": 1,
            }).insert(ignore_permissions=True)
            changed.append("user")
        user = frappe.get_doc("User", USER)
        if "Agent" not in [r.role for r in user.roles]:
            user.append("roles", {"role": "Agent"})
            changed.append("role")
        current = get_decrypted_password("User", USER, "api_secret", raise_exception=False)
        if user.api_key != key or current != api_secret:
            user.api_key = key
            user.api_secret = api_secret
            changed.append("api key")
        if not user.enabled:
            user.enabled = 1
            changed.append("enabled")
        user.flags.ignore_password_policy = True
        user.save(ignore_permissions=True)

        if not frappe.db.exists("HD Agent", USER):
            frappe.get_doc({"doctype": "HD Agent", "user": USER, "agent_name": "n8n automation",
                            "is_active": 1}).insert(ignore_permissions=True)
            changed.append("agent")
        elif not frappe.db.get_value("HD Agent", USER, "is_active"):
            frappe.db.set_value("HD Agent", USER, "is_active", 1)
            changed.append("agent active")

        # Webhooks
        for name, (doctype, event, condition, path, body) in WEBHOOKS.items():
            values = {
                "webhook_doctype": doctype,
                "webhook_docevent": event,
                "condition": condition,
                "request_url": N8N_URL + path,
                "request_method": "POST",
                "request_structure": "JSON",
                "webhook_json": body,
                "enabled": 1,
                "timeout": 10,
            }
            headers = [
                {"key": "Content-Type", "value": "application/json"},
                {"key": "X-Nikflix-Secret", "value": secret},
            ]
            if frappe.db.exists("Webhook", name):
                doc = frappe.get_doc("Webhook", name)
                same = all(doc.get(k) == v for k, v in values.items()) and \
                    [(h.key, h.value) for h in doc.webhook_headers] == [(h["key"], h["value"]) for h in headers]
                if same:
                    continue
                doc.update(values)
            else:
                doc = frappe.new_doc("Webhook")
                doc.update(values)
                doc.name = name
            doc.set("webhook_headers", headers)
            doc.set("webhook_data", [])
            doc.save(ignore_permissions=True)
            changed.append(name)
        frappe.db.commit()
    finally:
        frappe.destroy()
    print("N8NLINK:" + json.dumps({"changed": changed}))


if __name__ == "__main__":
    main()
