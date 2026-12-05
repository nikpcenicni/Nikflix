#!/usr/bin/env python3
"""Build the n8n workflow files for self-service approvals.

Writes argocd/dev/manifests/n8n/workflows/*.json, which the n8n init
container imports on every start (argocd/dev/manifests/n8n/). Edit the
JavaScript here, run this script, and commit both:

    python3 scripts/n8n/build_workflows.py

Each request workflow has the same shape:

    Ticket created (webhook from Helpdesk)
      -> Check the request   read the ticket, look things up in authentik
      -> Ask an admin        Gotify push (lab application Approvals) with the form link
      -> Wait for approval   form: Approve / Deny (7 days at most)
      -> Carry out           change authentik, answer and close the ticket

Two notification workflows send each user's own updates to their Gotify
application "Nikflix", through gotify-bridge (see notifyUser):

    Notify: Help Desk ticket updates   agent replies; Resolved / Closed
    Notify: Seerr request updates      request and issue updates

A thrown error runs "Alert: workflow failed", which sends a Gotify push.
See docs/services/help-desk-requests.md.
"""

import json
from pathlib import Path

OUT = Path(__file__).resolve().parents[2] / "argocd/dev/manifests/n8n/workflows"
ERROR_WORKFLOW = "nfErrorAlert0001"

# Shared helpers at the top of every Code node. Code nodes read the
# configuration from $env (see argocd/dev/manifests/n8n/deployment.yaml).
PRELUDE = r"""
// --- helpers (scripts/n8n/build_workflows.py) ---
const AK = $env.AUTHENTIK_URL;
const HD = $env.HELPDESK_URL;
const ak = (method, path, body) => this.helpers.httpRequest({
  method, url: `${AK}/api/v3/${path}`, body, json: true,
  headers: { Authorization: `Bearer ${$env.AUTHENTIK_TOKEN}` },
});
const hd = (method, path, body) => this.helpers.httpRequest({
  method, url: `${HD}${path}`, body, json: true,
  headers: { Authorization: `token ${$env.FRAPPE_API_KEY}:${$env.FRAPPE_API_SECRET}` },
});
const ticketMethod = (ticket, method, args) => hd('POST', '/api/method/run_doc_method',
  { dt: 'HD Ticket', dn: ticket, method, args: JSON.stringify(args) });
const comment = (ticket, html) => ticketMethod(ticket, 'new_comment', { content: html });
const reply = (ticket, html) => ticketMethod(ticket, 'reply_via_agent', { message: html });
const setTicket = (ticket, values) => hd('PUT', `/api/resource/HD Ticket/${encodeURIComponent(ticket)}`, values);
const getTicket = async (name) => (await hd('GET', `/api/resource/HD Ticket/${encodeURIComponent(name)}`)).data;
// Admin notification: Gotify lab application "Approvals" (gotify-bridge
// forwards it to every admin). Priorities on ntfy's 1-5 scale become
// Gotify's 0-10. Gotify has no action buttons, and only some clients open
// the click URL on tap (not iGotify, not the web UI). So msg.links
// ([{ label, url }]) are also written into the text as Markdown links.
// The rest of the text is escaped, so names in it are not read as Markdown.
const md = (s) => String(s ?? '').replace(/([\\`*_{}\[\]()<>#+!|~-])/g, '\\$1');
const notifyAdmins = (msg) => {
  const links = msg.links || (msg.click ? [{ label: 'Open', url: msg.click }] : []);
  const text = [
    String(msg.message || '').split('\n').map(md).join('  \n'),
    links.map((l) => `[**${l.label}**](${l.url})`).join(' · '),
  ].filter(Boolean).join('\n\n');
  const click = msg.click || (links[0] || {}).url;
  return this.helpers.httpRequest({
    method: 'POST', url: `${$env.GOTIFY_URL}/message`, json: true,
    headers: { Authorization: `Bearer ${$env.GOTIFY_APPROVALS_TOKEN}` },
    body: {
      title: msg.title, message: text,
      priority: ({ 1: 1, 2: 3, 3: 5, 4: 8, 5: 10 })[msg.priority || 3],
      extras: {
        'client::display': { contentType: 'text/markdown' },
        ...(click ? { 'client::notification': { click: { url: click } } } : {}),
      },
    },
  });
};
// Personal notification for an authentik user, through gotify-bridge
// (argocd/dev/manifests/gotify/bridge.py): it goes to the user's Gotify
// application "Nikflix". Users who have not set up notifications yet are
// skipped (the bridge answers 404).
const notifyUser = async (username, msg) => {
  try {
    await this.helpers.httpRequest({
      method: 'POST', url: `${$env.GOTIFY_BRIDGE_URL}/api/notify`, json: true,
      headers: { Authorization: `Bearer ${$env.GOTIFY_BRIDGE_TOKEN}` },
      body: { username, title: msg.title, message: msg.message, priority: msg.priority || 5, click: msg.click },
    });
    return true;
  } catch (e) {
    if ((e.httpCode || e.statusCode) == 404) return false;
    throw e;
  }
};
const esc = (s) => String(s ?? '').replace(/[&<>"']/g,
  (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const ticketUrl = (t) => `${$env.HELPDESK_PUBLIC_URL}/helpdesk/tickets/${t}`;
const plain = (html) => String(html || '').replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 500);
const akGroup = async (name) => name
  ? (await ak('GET', `core/groups/?name=${encodeURIComponent(name)}&include_users=false`)).results[0] || null
  : null;
const akUser = async (username) =>
  (await ak('GET', `core/users/?username=${encodeURIComponent(username)}`)).results[0] || null;
// Checks the shared secret, then reads the ticket. Returns null when the
// ticket is not for this workflow.
const ticketFromWebhook = async (template) => {
  const req = $input.first().json;
  if ((req.headers || {})['x-nikflix-secret'] !== $env.N8N_WEBHOOK_SECRET) {
    throw new Error('Webhook secret does not match: request ignored');
  }
  const t = await getTicket(String((req.body || {}).ticket || ''));
  // Portal tickets keep template "Default" and name the request in nf_request_type.
  return t.template === template || t.nf_request_type === template ? t : null;
};
// Ends a request that timed out or was denied. Returns true if it did.
const endIfNotApproved = async (r, what) => {
  const f = $input.first().json;
  const note = String(f['Message to requester'] || '').trim();
  if (!f['Decision']) {
    await comment(r.ticket, '<p>No admin answered within 7 days. The request is still open: carry it out or close it by hand.</p>');
    await notifyAdmins({ title: `Expired: ${what}`, message: 'No answer in 7 days. The ticket stays open.',
      tags: ['hourglass'], click: ticketUrl(r.ticket) });
    return true;
  }
  if (f['Decision'] !== 'Approve') {
    await reply(r.ticket, `<p>Your request (${esc(what)}) was not approved.</p>${note ? `<p>${esc(note)}</p>` : ''}`);
    await setTicket(r.ticket, { status: 'Closed' });
    return true;
  }
  return false;
};
const akError = (e) => {
  const code = e.httpCode || e.statusCode || (e.response && e.response.status);
  return code == 403
    ? 'authentik refused (403). n8n may only change family groups it created itself: do this by hand.'
    : e.message;
};
// --- end of helpers ---
"""


def code(name, js, x, y=0):
    return {
        "id": name.lower().replace(" ", "-"),
        "name": name,
        "type": "n8n-nodes-base.code",
        "typeVersion": 2,
        "position": [x, y],
        "parameters": {"jsCode": PRELUDE + js.strip() + "\n"},
    }


def webhook(path, webhook_id):
    return {
        "id": "ticket-created",
        "name": "Ticket created",
        "type": "n8n-nodes-base.webhook",
        "typeVersion": 2,
        "position": [0, 0],
        "webhookId": webhook_id,
        "parameters": {"httpMethod": "POST", "path": path, "responseMode": "onReceived", "options": {}},
    }


def wait_form(title, description, webhook_id, extra_fields=()):
    fields = [
        {"fieldLabel": "Decision", "fieldType": "dropdown", "requiredField": True,
         "fieldOptions": {"values": [{"option": "Approve"}, {"option": "Deny"}]}},
        *extra_fields,
        {"fieldLabel": "Message to requester", "fieldType": "textarea",
         "placeholder": "Optional. Added to the reply on the ticket."},
    ]
    return {
        "id": "wait-for-approval",
        "name": "Wait for approval",
        "type": "n8n-nodes-base.wait",
        "typeVersion": 1.1,
        "position": [660, 0],
        "webhookId": webhook_id,
        "parameters": {
            "resume": "form",
            "formTitle": title,
            "formDescription": description,
            "formFields": {"values": fields},
            "limitWaitTime": True,
            "limitType": "afterTimeInterval",
            "resumeAmount": 7,
            "resumeUnit": "days",
            "options": {},
        },
    }


def chain(*names):
    return {a: {"main": [[{"node": b, "type": "main", "index": 0}]]} for a, b in zip(names, names[1:])}


def workflow(wid, name, nodes, active=True, error_workflow=True):
    settings = {"executionOrder": "v1", "saveDataSuccessExecution": "all", "saveManualExecutions": True}
    if error_workflow:
        settings["errorWorkflow"] = ERROR_WORKFLOW
    names = [n["name"] for n in nodes]
    return {"id": wid, "name": name, "active": active, "nodes": nodes,
            "connections": chain(*names), "settings": settings, "pinData": {}, "tags": []}


# ---------------------------------------------------------------- invite
INVITE_CHECK = r"""
const t = await ticketFromWebhook('Invite a new user');
if (!t) return [];
const problems = [];
const name = String(t.nf_person_name || '').trim();
const email = String(t.nf_person_email || '').trim().toLowerCase();
if (!name) problems.push('No name given.');
if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) problems.push(`The email address looks wrong: ${email}`);
const sameEmail = email ? (await ak('GET', `core/users/?email=${encodeURIComponent(email)}`)).results : [];
if (sameEmail.length) problems.push(`An account with this email already exists: ${sameEmail.map((u) => u.username).join(', ')}`);

// Suggested username: the name in lower case, "jane.smith"; a number is
// added if it is taken.
let base = name.normalize('NFKD').replace(/[̀-ͯ]/g, '').toLowerCase()
  .replace(/[^a-z0-9]+/g, '.').replace(/^\.+|\.+$/g, '');
if (!base) base = email.split('@')[0].replace(/[^a-z0-9._-]+/g, '');
let username = base;
for (let i = 2; i < 50 && (await akUser(username)); i++) username = `${base}${i}`;

const family = t.nf_family_group || '';
const familyGroup = await akGroup(family);
if (family && !familyGroup) problems.push(`Family group not found in authentik: ${family}`);
const jellyfin = await akGroup('Jellyfin Users');
if (!jellyfin) problems.push('Group "Jellyfin Users" not found in authentik.');

return [{ json: {
  ticket: t.name, subject: t.subject, requester: t.raised_by, description: plain(t.description),
  name, email, username, family, familyPk: familyGroup ? familyGroup.pk : null,
  jellyfinPk: jellyfin ? jellyfin.pk : null, problems,
} }];
"""

INVITE_ASK = r"""
const r = $input.first().json;
const form = $execution.resumeFormUrl;
const lines = [
  `${r.name} <${r.email}>`,
  `Asked by: ${r.requester}`,
  r.family ? `Family group: ${r.family}` : null,
  `Username: ${r.username}`,
  ...r.problems.map((p) => `⚠ ${p}`),
].filter(Boolean);
await notifyAdmins({
  title: `Approve: invite ${r.name}?`, message: lines.join('\n'),
  priority: r.problems.length ? 4 : 3, tags: ['bust_in_silhouette'], click: form,
  links: [{ label: 'Review', url: form }, { label: 'Ticket', url: ticketUrl(r.ticket) }],
});
await comment(r.ticket, `<p>Sent to an admin for approval (n8n execution ${esc($execution.id)}).</p>`);
return [{ json: r }];
"""

INVITE_DESCRIPTION = (
    "={{ [`Ticket ${$json.ticket}: ${$json.subject}`, `Asked by: ${$json.requester}`, '',"
    " `Name: ${$json.name}`, `Email: ${$json.email}`,"
    " `Family group: ${$json.family || '(none)'}`, `Suggested username: ${$json.username}`, '',"
    " ...$json.problems.map(p => '⚠ ' + p), $json.description ? `Note: ${$json.description}` : '',"
    " '', 'Approve creates the account, adds it to Jellyfin Users (and the family group),"
    " and emails a set-password link that works for 7 days.'].join('\\n') }}"
)

INVITE_DO = r"""
const r = $('Check the request').first().json;
if (await endIfNotApproved(r, `invite ${r.name}`)) return [];
const f = $input.first().json;
const note = String(f['Message to requester'] || '').trim();
const username = (String(f['Username'] || '').trim() || r.username).toLowerCase();
if (!/^[a-z0-9._-]+$/.test(username)) throw new Error(`Invalid username: ${username}`);
if (await akUser(username)) throw new Error(`Username already taken: ${username}`);
if (!r.jellyfinPk) throw new Error('Group "Jellyfin Users" not found in authentik');

const done = [];
const issues = [];
try {
  const user = await ak('POST', 'core/users/',
    { username, name: r.name, email: r.email, type: 'internal', is_active: true, path: 'users' });
  done.push(`created account ${username}`);
  await ak('POST', `core/groups/${r.jellyfinPk}/add_user/`, { pk: user.pk });
  done.push('added to Jellyfin Users');
  if (r.familyPk) {
    try {
      await ak('POST', `core/groups/${r.familyPk}/add_user/`, { pk: user.pk });
      done.push(`added to ${r.family}`);
    } catch (e) { issues.push(`Not added to ${r.family}: ${akError(e)}`); }
  }
  const stage = (await ak('GET', 'stages/email/?name=nikflix-recovery-email')).results[0];
  if (!stage) throw new Error('Email stage nikflix-recovery-email not found (or no permission to see it)');
  await ak('POST', `core/users/${user.pk}/recovery_email/`, { email_stage: stage.pk, token_duration: 'days=7' });
  done.push('sent the set-password email');
} catch (e) {
  await comment(r.ticket, `<p>Approved, but n8n stopped with an error: ${esc(akError(e))}</p>`
    + (done.length ? `<p>Already done: ${esc(done.join(', '))}. Finish the rest by hand in authentik.</p>` : ''));
  throw e;
}
await setTicket(r.ticket, { nf_authentik_username: username });
await comment(r.ticket, `<p>Approved: ${esc(done.join(', '))}.</p>` + issues.map((i) => `<p>⚠ ${esc(i)}</p>`).join(''));
await reply(r.ticket, `<p>${esc(r.name)} now has a Nikflix account. We sent an email to ${esc(r.email)}`
  + ' with a link to set a password. The link works for 7 days.</p>' + (note ? `<p>${esc(note)}</p>` : ''));
await setTicket(r.ticket, { status: issues.length ? 'Open' : 'Resolved' });
await notifyAdmins({ title: `Done: ${username}`, message: [done.join(', '), ...issues.map((i) => `⚠ ${i}`)].join('\n'),
  tags: ['white_check_mark'], click: ticketUrl(r.ticket) });
return [{ json: { ticket: r.ticket, result: 'approved', username, done, issues } }];
"""

# ---------------------------------------------------------------- family
FAMILY_CHECK = r"""
const t = await ticketFromWebhook('Family group change');
if (!t) return [];
const CREATE = 'Create a new family group';
const REMOVE = 'Remove people from a family group';
const CONTACT = 'Change the family contact';
const change = t.nf_group_change || '';
const problems = [];

// Picked accounts: NF Account rows (by display name) -> authentik users.
const picked = [...new Set([1, 2, 3, 4, 5].map((i) => t[`nf_member_${i}`]).filter(Boolean))];
const wanted = [...new Set([...picked, t.nf_family_contact].filter(Boolean))];
const accounts = {};
if (wanted.length) {
  const q = `filters=${encodeURIComponent(JSON.stringify([['name', 'in', wanted]]))}`
    + `&fields=${encodeURIComponent(JSON.stringify(['name', 'username']))}&limit_page_length=0`;
  for (const row of (await hd('GET', `/api/resource/NF Account?${q}`)).data) {
    const u = await akUser(row.username);
    if (u) accounts[row.name] = { name: row.name, username: u.username, pk: u.pk };
  }
}
for (const n of wanted) if (!accounts[n]) problems.push(`Account not found: ${n}`);
const members = picked.map((n) => accounts[n]).filter(Boolean);
const contact = t.nf_family_contact ? accounts[t.nf_family_contact] || null : null;

// The group's name. A group that does not exist yet is created on approval
// for every change except Remove; the admin can change the name in the
// approval form ("Family group name").
const familyName = (raw) => {
  const n = String(raw || '').trim().replace(/^family\s*-\s*/i, '').trim();
  return n ? `Family - ${n}` : '';
};
// "Jane Smith (2)" -> "Smith"
const surname = (a) => (a ? String(a.name).replace(/\s*\(\d+\)$/, '').trim().split(/\s+/).pop() : '');
let groupName = '';
let suggested = false;
if (change === CREATE) {
  groupName = familyName(t.nf_new_family_group || t.nf_family_group);
  if (!groupName) problems.push('No name for the new family group.');
} else {
  groupName = t.nf_family_group || familyName(t.nf_new_family_group);
  if (!groupName && change !== REMOVE) {
    groupName = familyName(surname(contact || members[0]));
    suggested = !!groupName;
  }
  if (!groupName) problems.push('No family group picked, and no name to suggest.');
}
const group = await akGroup(groupName);
const createGroup = !!groupName && !group && change !== REMOVE;
if (change === CREATE && group) problems.push(`${groupName} already exists: the people are added to it.`);
if (change === REMOVE && groupName && !group) problems.push(`${groupName} not found in authentik.`);
if (suggested) problems.push(`No family group picked: the name ${groupName} is a suggestion. Change it in the form if needed.`);
if (change !== CREATE && change !== CONTACT && !members.length) problems.push('No people picked.');
if (change === CONTACT && !contact) problems.push('No family contact picked.');

const others = String(t.nf_members || '').trim();
const plan = [];
if (createGroup) plan.push(`Create ${groupName}${change === CREATE ? '' : ' (it does not exist yet)'}`);
for (const m of members) plan.push(`${change === REMOVE ? 'Remove' : 'Add'} ${m.name} (${m.username})`);
if (contact) plan.push(`Family contact: ${contact.name} (${contact.username})`);
if (others) plan.push(`By hand, not in the list: ${others.replace(/\n+/g, '; ')}`);

return [{ json: {
  ticket: t.name, subject: t.subject, requester: t.raised_by, description: plain(t.description),
  change, groupName, groupPk: group ? group.pk : null, createGroup, members, contact, others, plan, problems,
} }];
"""

FAMILY_ASK = r"""
const r = $input.first().json;
const form = $execution.resumeFormUrl;
const lines = [`${r.change}: ${r.groupName || '?'}`, `Asked by: ${r.requester}`,
  ...r.plan, ...r.problems.map((p) => `⚠ ${p}`)];
await notifyAdmins({
  title: `Approve: family group change?`, message: lines.join('\n'),
  priority: r.problems.length ? 4 : 3, tags: ['family'], click: form,
  links: [{ label: 'Review', url: form }, { label: 'Ticket', url: ticketUrl(r.ticket) }],
});
await comment(r.ticket, `<p>Sent to an admin for approval (n8n execution ${esc($execution.id)}).</p>`);
return [{ json: r }];
"""

FAMILY_DESCRIPTION = (
    "={{ [`Ticket ${$json.ticket}: ${$json.subject}`, `Asked by: ${$json.requester}`, '',"
    " `${$json.change}: ${$json.groupName || '?'}`, ...$json.plan.map(p => '• ' + p), '',"
    " ...$json.problems.map(p => '⚠ ' + p), $json.description ? `Note: ${$json.description}` : '',"
    " '', 'Family groups are for organization only: they do not change what anyone can watch.'].join('\\n') }}"
)

FAMILY_DO = r"""
const r = $('Check the request').first().json;
if (await endIfNotApproved(r, `${r.change}: ${r.groupName}`)) return [];
const f = $input.first().json;
const note = String(f['Message to requester'] || '').trim();
const REMOVE = r.change === 'Remove people from a family group';
const done = [];
const issues = [];
// The admin may rename the group in the form: "Smith" or "Family - Smith".
const typed = String(f['Family group name'] || '').trim().replace(/^family\s*-\s*/i, '').trim();
const groupName = typed ? `Family - ${typed}` : r.groupName;
let pk = groupName === r.groupName ? r.groupPk : ((await akGroup(groupName)) || {}).pk || null;
let created = false;
try {
  if (!pk) {
    // Missing group: create it, except to remove people from it.
    if (REMOVE || !groupName) throw new Error(`${groupName || 'The family group'} not found`);
    const g = await ak('POST', 'core/groups/',
      { name: groupName, attributes: r.contact ? { contact: r.contact.username } : {} });
    pk = g.pk;
    created = true;
    done.push(`Created ${groupName}`);
    if (r.contact) done.push(`Family contact: ${r.contact.name}`);
  }
  for (const m of r.members) {
    try {
      await ak('POST', `core/groups/${pk}/${REMOVE ? 'remove_user' : 'add_user'}/`, { pk: m.pk });
      done.push(`${REMOVE ? 'Removed' : 'Added'} ${m.name}`);
    } catch (e) { issues.push(`${m.name}: ${akError(e)}`); }
  }
  if (r.contact && !created) {
    try {
      const g = await ak('GET', `core/groups/${pk}/?include_users=false`);
      await ak('PATCH', `core/groups/${pk}/`, { attributes: { ...(g.attributes || {}), contact: r.contact.username } });
      done.push(`Family contact: ${r.contact.name}`);
    } catch (e) { issues.push(`Family contact: ${akError(e)}`); }
  }
} catch (e) { issues.push(akError(e)); }
if (r.others) issues.push(`Not in the list, do by hand: ${r.others.replace(/\n+/g, '; ')}`);

await comment(r.ticket, `<p>Approved.</p><ul>${done.map((d) => `<li>${esc(d)}</li>`).join('')}</ul>`
  + issues.map((i) => `<p>⚠ ${esc(i)}</p>`).join(''));
await reply(r.ticket, `<p>Your family group change was approved${issues.length ? '. Part of it needs an admin, who will finish it' : ' and is done'}.</p>`
  + (done.length ? `<ul>${done.map((d) => `<li>${esc(d)}</li>`).join('')}</ul>` : '')
  + (note ? `<p>${esc(note)}</p>` : ''));
await setTicket(r.ticket, { status: issues.length ? 'Open' : 'Resolved' });
await notifyAdmins({ title: issues.length ? `Partly done: ${groupName}` : `Done: ${groupName}`,
  message: [...done, ...issues.map((i) => `⚠ ${i}`)].join('\n') || 'Nothing to do',
  priority: issues.length ? 4 : 3, tags: [issues.length ? 'warning' : 'white_check_mark'], click: ticketUrl(r.ticket) });
return [{ json: { ticket: r.ticket, result: 'approved', done, issues } }];
"""

# ---------------------------------------------------------------- personal notifications
TICKET_NOTIFY = r"""
const req = $input.first().json;
if ((req.headers || {})['x-nikflix-secret'] !== $env.N8N_WEBHOOK_SECRET) {
  throw new Error('Webhook secret does not match: request ignored');
}
const b = req.body || {};
if (b.kind === 'status' && !['Resolved', 'Closed'].includes(b.status)) return [];
const t = await getTicket(String(b.ticket || ''));
const email = String(t.raised_by || '').trim().toLowerCase();
if (!email.includes('@')) return [];
const u = (await ak('GET', `core/users/?email=${encodeURIComponent(email)}&is_active=true&type=internal`)).results[0];
if (!u) return [{ json: { ticket: t.name, skipped: 'the requester has no authentik account' } }];
const isReply = b.kind === 'reply';
await notifyUser(u.username, {
  title: isReply ? `Reply on ticket #${t.name}` : `Ticket #${t.name} ${String(b.status).toLowerCase()}`,
  message: (isReply ? `${t.subject}\n\n${String(b.text || '').trim()}` : t.subject).slice(0, 1000),
  tags: [isReply ? 'speech_balloon' : 'white_check_mark'],
  click: `${$env.HELPDESK_PUBLIC_URL}/helpdesk/my-tickets/${t.name}`,
});
return [{ json: { ticket: t.name, user: u.username, kind: b.kind } }];
"""

SEERR_NOTIFY = r"""
const req = $input.first().json;
if ((req.headers || {})['x-nikflix-secret'] !== $env.SEERR_WEBHOOK_SECRET) {
  throw new Error('Webhook secret does not match: request ignored');
}
const b = req.body || {};
const type = String(b.notification_type || '');
if (type === 'TEST_NOTIFICATION') return [{ json: { test: true } }];
const seerr = (path) => this.helpers.httpRequest({
  url: `${$env.SEERR_URL}/api/v1/${path}`, json: true, headers: { 'X-Api-Key': $env.SEERR_API_KEY },
});
// Who asked: the requester of a request, or the reporter of an issue.
let who = null;
if (b.request_id) who = (await seerr(`request/${b.request_id}`)).requestedBy;
else if (b.issue_id) who = (await seerr(`issue/${b.issue_id}`)).createdBy;
if (!who) return [{ json: { type, skipped: 'no requester' } }];
// Do not tell people about their own comments.
if (type === 'ISSUE_COMMENT' && b.commentedBy_username && b.commentedBy_username === (who.displayName || who.username)) {
  return [{ json: { type, skipped: 'own comment' } }];
}
// Jellyfin signs in through authentik (LDAP): its username is the authentik one.
let u = who.jellyfinUsername ? await akUser(who.jellyfinUsername) : null;
if (!u && who.email) u = (await ak('GET', `core/users/?email=${encodeURIComponent(String(who.email).toLowerCase())}&type=internal`)).results[0] || null;
if (!u || !u.is_active) return [{ json: { type, skipped: 'no active authentik account' } }];
const titles = {
  MEDIA_PENDING: 'Request received', MEDIA_AUTO_REQUESTED: 'Request received',
  MEDIA_APPROVED: 'Request approved', MEDIA_AUTO_APPROVED: 'Request approved',
  MEDIA_AVAILABLE: 'Now available', MEDIA_DECLINED: 'Request declined', MEDIA_FAILED: 'Request failed',
  ISSUE_COMMENT: 'New comment on your issue', ISSUE_RESOLVED: 'Issue resolved', ISSUE_REOPENED: 'Issue reopened',
};
const link = b.media_type && b.media_tmdbid ? `${$env.SEERR_PUBLIC_URL}/${b.media_type}/${b.media_tmdbid}` : $env.SEERR_PUBLIC_URL;
await notifyUser(u.username, {
  title: `${titles[type] || type}: ${b.subject || ''}`.slice(0, 250),
  message: String(b.message || b.comment_message || '').slice(0, 1000) || ' ',
  tags: [type === 'MEDIA_AVAILABLE' ? 'tada' : type.startsWith('ISSUE') ? 'wrench' : 'movie_camera'],
  click: link,
});
return [{ json: { type, user: u.username } }];
"""

# ---------------------------------------------------------------- error alert
ERROR_JS = r"""
const e = $input.first().json;
const wf = (e.workflow || {}).name || 'unknown workflow';
const ex = e.execution || {};
// Markdown, with the execution link in the text: not every Gotify client
// opens the click URL (see notifyAdmins).
const md = (s) => String(s ?? '').replace(/([\\`*_{}\[\]()<>#+!|~-])/g, '\\$1');
const text = [
  `${md((ex.error || {}).message || 'Unknown error')}  \nNode: ${md(ex.lastNodeExecuted || '?')}`,
  ex.url ? `[**Open the execution**](${ex.url})` : null,
].filter(Boolean).join('\n\n');
await this.helpers.httpRequest({
  method: 'POST', url: `${$env.GOTIFY_URL}/message`, json: true,
  headers: { Authorization: `Bearer ${$env.GOTIFY_APPROVALS_TOKEN}` },
  body: {
    title: `n8n failed: ${wf}`, priority: 8, message: text,
    extras: {
      'client::display': { contentType: 'text/markdown' },
      ...(ex.url ? { 'client::notification': { click: { url: ex.url } } } : {}),
    },
  },
});
return [];
"""


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    username_field = {"fieldLabel": "Username",
                      "placeholder": "Leave empty to use the suggested username"}
    invite = workflow("nfInviteUser0001", "Helpdesk: Invite a new user", [
        webhook("helpdesk-invite-user", "7c1d3a52-0e8b-4d4f-9a61-5b2f0c9e1a01"),
        code("Check the request", INVITE_CHECK, 220),
        code("Ask an admin", INVITE_ASK, 440),
        wait_form("=Invite {{ $json.name }}?", INVITE_DESCRIPTION,
                  "7c1d3a52-0e8b-4d4f-9a61-5b2f0c9e1a02", [username_field]),
        code("Carry out", INVITE_DO, 880),
    ])
    group_field = {"fieldLabel": "Family group name",
                   "placeholder": "Leave empty to use the name above. For example: Smith"}
    family = workflow("nfFamilyGroup001", "Helpdesk: Family group change", [
        webhook("helpdesk-family-group", "7c1d3a52-0e8b-4d4f-9a61-5b2f0c9e1a03"),
        code("Check the request", FAMILY_CHECK, 220),
        code("Ask an admin", FAMILY_ASK, 440),
        wait_form("={{ $json.change }}: {{ $json.groupName }}?", FAMILY_DESCRIPTION,
                  "7c1d3a52-0e8b-4d4f-9a61-5b2f0c9e1a04", [group_field]),
        code("Carry out", FAMILY_DO, 880),
    ])
    alert = workflow(ERROR_WORKFLOW, "Alert: workflow failed", [
        {"id": "error-trigger", "name": "Error", "type": "n8n-nodes-base.errorTrigger",
         "typeVersion": 1, "position": [0, 0], "parameters": {}},
        {**code("Notify", ERROR_JS, 220), "parameters": {"jsCode": ERROR_JS.strip() + "\n"}},
    ], active=False, error_workflow=False)
    tickets = workflow("nfNotifyTicket01", "Notify: Help Desk ticket updates", [
        webhook("helpdesk-ticket-update", "7c1d3a52-0e8b-4d4f-9a61-5b2f0c9e1a05"),
        code("Notify the requester", TICKET_NOTIFY, 220),
    ])
    requests = workflow("nfNotifySeerr001", "Notify: Seerr request updates", [
        webhook("seerr-request-update", "7c1d3a52-0e8b-4d4f-9a61-5b2f0c9e1a06"),
        code("Notify the requester", SEERR_NOTIFY, 220),
    ])
    for fname, wf in [("notify-ticket-updates.json", tickets),
                      ("notify-seerr-requests.json", requests),
                      ("helpdesk-invite-user.json", invite),
                      ("helpdesk-family-group.json", family),
                      ("alert-workflow-failed.json", alert)]:
        (OUT / fname).write_text(json.dumps(wf, indent=2, ensure_ascii=False) + "\n")
        print("wrote", OUT / fname)


if __name__ == "__main__":
    main()
