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

The request workflows: Invite a new user, Family group change, Access to
an app, Sign-in help, Change or close an account.

"Media: route and approve requests" approves every pending Seerr request,
on the server for its type: anime series and anime movies go to the anime
Sonarr and Radarr.

"Media: fix blocked imports" runs every 15 minutes: it imports downloads
that Sonarr/Radarr matched by ID but would not import, after checking that
every file in the download has a safe extension.

"Books: sort comics and manga" runs every 15 minutes: it moves comic
files out of BookOrbit's e-book library into Comics, and manga into Manga
(book requests file every comic and manga as an e-book).

"Books: audiobook chapters" runs every 15 minutes: it restores an
audiobook's embedded chapters when BookOrbit stored a list that does not
match the files (for example one read before the last file was imported).

"Books: find audiobooks" runs every 15 minutes: it files a BookOrbit
audiobook request for each book that has an e-book but no audio, popular
books first and a few at a time, so the audio joins the same book. It
cleans the book's title in BookOrbit first.

"Books: file held imports" runs every 15 minutes: it files BookOrbit
request imports that the import check held when the title matches and
the author does not contradict it, and reports the others.

"Games: approve shop requests" runs every 15 minutes: it queues a
download for each open Switch shop (Aerofoil) title request, and tries
the next release when one does not end in the library.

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
// HTTP status of a failed this.helpers.httpRequest. Code nodes run in the
// task runner, and the error comes back over RPC as a plain copy: httpCode
// and statusCode are often gone. So also read status / response.status,
// and at last the "Request failed with status code 404" message.
const httpStatus = (e) => Number((e && (e.httpCode || e.statusCode || e.status
  || (e.response && (e.response.status || e.response.statusCode))))
  || (/status code (\d{3})/.exec(String((e && e.message) || '')) || [])[1] || 0);
const AK = $env.AUTHENTIK_URL;
const HD = $env.HELPDESK_URL;
// AK is the in-cluster Service. Host and X-Forwarded-Proto make authentik
// build links in its emails (set-password, invitations) with the public
// https://auth.nikflix.ca address, not an internal one.
const ak = (method, path, body) => this.helpers.httpRequest({
  method, url: `${AK}/api/v3/${path}`, body, json: true,
  headers: { Authorization: `Bearer ${$env.AUTHENTIK_TOKEN}`,
    Host: $env.AUTHENTIK_PUBLIC_HOST, 'X-Forwarded-Proto': 'https' },
});
const hd = (method, path, body) => this.helpers.httpRequest({
  method, url: `${HD}${path}`, body, json: true,
  headers: { Authorization: `token ${$env.FRAPPE_API_KEY}:${$env.FRAPPE_API_SECRET}` },
});
// Run the Help Desk directory sync now: a Job from the
// helpdesk-directory-sync CronJob, as `kubectl create job --from=cronjob`.
// The request pickers then show a new account or family group within a
// minute, not after the next 15-minute run. Never throws: the CronJob
// catches up anyway. Access: argocd/dev/manifests/n8n/helpdesk-sync-access.yaml.
const refreshDirectory = async () => {
  const K = 'https://kubernetes.default.svc/apis/batch/v1/namespaces/helpdesk';
  const headers = { Authorization: `Bearer ${$env.K8S_HELPDESK_SYNC_TOKEN}` };
  try {
    const cj = await this.helpers.httpRequest({ url: `${K}/cronjobs/helpdesk-directory-sync`, json: true, headers });
    await this.helpers.httpRequest({ method: 'POST', url: `${K}/jobs`, json: true, headers, body: {
      apiVersion: 'batch/v1', kind: 'Job',
      metadata: { generateName: 'helpdesk-directory-sync-n8n-',
        labels: (cj.spec.jobTemplate.metadata || {}).labels || {},
        ownerReferences: [{ apiVersion: 'batch/v1', kind: 'CronJob', name: cj.metadata.name, uid: cj.metadata.uid }] },
      spec: cj.spec.jobTemplate.spec,
    } });
    return true;
  } catch (e) { return false; }
};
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
// skipped (the bridge answers 404). msg.stream ("my-tickets", "my-requests",
// see argocd/dev/manifests/gotify/streams.json) applies the level the user
// chose on the setup page.
const notifyUser = async (username, msg) => {
  try {
    await this.helpers.httpRequest({
      method: 'POST', url: `${$env.GOTIFY_BRIDGE_URL}/api/notify`, json: true,
      headers: { Authorization: `Bearer ${$env.GOTIFY_BRIDGE_TOKEN}` },
      body: { username, title: msg.title, message: msg.message, priority: msg.priority || 5, click: msg.click,
              stream: msg.stream },
    });
    return true;
  } catch (e) {
    if (httpStatus(e) === 404) return false;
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
  return httpStatus(e) === 403
    ? 'authentik refused (403): n8n has no permission for this (for example a family group it did not create, or a group without a self-service permission). Do it by hand.'
    : e.message;
};
// Description of a ticket, without the text the new-ticket form puts in
// when the requester leaves it empty (scripts/helpdesk/request_templates.py).
const ticketNote = (html) => { const p = plain(html); return p === 'No description given.' ? '' : p; };
// A Helpdesk record, or null if it does not exist.
const hdDoc = async (doctype, name) => {
  if (!name) return null;
  try { return (await hd('GET', `/api/resource/${encodeURIComponent(doctype)}/${encodeURIComponent(name)}`)).data; }
  catch (e) { if (httpStatus(e) === 404) return null; throw e; }
};
// The requester's authentik account, found by the ticket's email address.
const requesterUser = async (t) => {
  const email = String(t.raised_by || '').trim().toLowerCase();
  return email ? (await ak('GET', `core/users/?email=${encodeURIComponent(email)}&type=internal`)).results[0] || null : null;
};
// The account a request is about: "Which account?" (nf_account, an NF
// Account row), or the requester when it is empty.
const targetUser = async (t, by, problems) => {
  if (!t.nf_account) {
    if (!by) problems.push(`No account picked, and the requester (${t.raised_by}) has no Nikflix account.`);
    return by;
  }
  const row = await hdDoc('NF Account', t.nf_account);
  const u = row && row.username ? await akUser(row.username) : null;
  if (!u) problems.push(`Account not found: ${t.nf_account}`);
  return u;
};
const userSummary = (u) => u ? { pk: u.pk, username: u.username, name: u.name, email: u.email,
  isActive: u.is_active, lastLogin: u.last_login || null } : null;
// Admin accounts are never changed by n8n: superusers, and members of a
// superuser group or of a group named "... Admins".
const isAdminAccount = (u) => !!u && (u.is_superuser
  || (u.groups_obj || []).some((g) => g.is_superuser || /admins?$/i.test(g.name)));
// How the requester is related to the account. warn: the admin should
// look twice (not their own account and not their family).
const relation = async (by, target) => {
  if (!target) return { text: '', warn: false };
  if (!by) return { text: 'The requester has no Nikflix account.', warn: true };
  if (by.pk === target.pk) return { text: 'Their own account.', warn: false };
  const fams = (u) => (u.groups_obj || []).filter((g) => g.name.startsWith('Family - '));
  const shared = fams(target).filter((g) => fams(by).some((h) => h.pk === g.pk));
  for (const g of shared) {
    const full = await akGroup(g.name);
    if (full && (full.attributes || {}).contact === by.username) return { text: `Asked by the family contact of ${g.name}.`, warn: false };
  }
  if (shared.length) return { text: `Asked by a member of ${shared[0].name}.`, warn: false };
  return { text: `Asked by ${by.username}, who is not in a family group with ${target.username}.`, warn: true };
};
// Only admins may make a request about an account that is not their own
// and not in one of their family groups. Anyone else is turned down at
// once: a reply, the ticket Closed, no approval push. Returns the result
// item when it turned the request down, else null.
const refuseUnlessAllowed = async (t, by, target, rel, what) => {
  if (!target || !rel.warn || isAdminAccount(by)) return null;
  await comment(t.name, `<p>Turned down by n8n: ${esc(rel.text)} Only admins may ask for ${esc(what)} for other people.</p>`);
  await reply(t.name, `<p>You can ask for ${esc(what)} only for your own account, or for someone in your family group. `
    + 'For anyone else, the person can open the request themselves, or ask their family contact.</p>');
  await setTicket(t.name, { status: 'Closed' });
  return [{ json: { ticket: t.name, result: 'refused', reason: rel.text } }];
};
// The "Ask an admin" step of the newer request workflows: r.title, r.summary
// (lines) and r.problems come from "Check the request".
const askAdmin = async (r) => {
  const form = $execution.resumeFormUrl;
  await notifyAdmins({
    title: `Approve: ${r.title}?`,
    message: [...r.summary, `Asked by: ${r.requester}`, ...r.problems.map((p) => `⚠ ${p}`)].join('\n'),
    priority: r.problems.length ? 4 : 3, click: form,
    links: [{ label: 'Review', url: form }, { label: 'Ticket', url: ticketUrl(r.ticket) }],
  });
  await comment(r.ticket, `<p>Sent to an admin for approval (n8n execution ${esc($execution.id)}).</p>`);
  return [{ json: r }];
};
// The end of the newer request workflows: an internal comment, a reply to
// the requester, the ticket status (Resolved, or Open when issues are
// left for an admin), and a "Done" push.
const finish = async (r, done, issues, replyHtml) => {
  const note = String($input.first().json['Message to requester'] || '').trim();
  const li = (xs) => `<ul>${xs.map((d) => `<li>${esc(d)}</li>`).join('')}</ul>`;
  await comment(r.ticket, `<p>Approved.</p>${done.length ? li(done) : ''}` + issues.map((i) => `<p>⚠ ${esc(i)}</p>`).join(''));
  await reply(r.ticket, (done.length ? replyHtml : '')
    + (issues.length ? '<p>Part of your request needs an admin, who will finish it.</p>' : '')
    + (note ? `<p>${esc(note)}</p>` : ''));
  if (r.target) await setTicket(r.ticket, { nf_authentik_username: r.target.username });
  await setTicket(r.ticket, { status: issues.length ? 'Open' : 'Resolved' });
  await notifyAdmins({ title: `${issues.length ? 'Partly done' : 'Done'}: ${r.title}`,
    message: [...done, ...issues.map((i) => `⚠ ${i}`)].join('\n') || 'Nothing to do',
    priority: issues.length ? 4 : 3, click: ticketUrl(r.ticket) });
  return [{ json: { ticket: r.ticket, result: 'approved', done, issues } }];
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

// "Start a new family group for them": the invitee becomes its family
// contact. The picked family group (if any) is then ignored.
const newFamily = !!Number(t.nf_invite_new_family || 0);
const asFamily = (raw) => {
  const n = String(raw || '').trim().replace(/^family\s*-\s*/i, '').trim();
  return n ? `Family - ${n}` : '';
};
let newFamilyName = '';
if (newFamily) {
  newFamilyName = asFamily(t.nf_new_family_group) || asFamily(name.split(/\s+/).pop());
  if (!newFamilyName) problems.push('No name for the new family group.');
  else if (!t.nf_new_family_group) problems.push(`No family group name given: ${newFamilyName} is a suggestion. Change it in the form if needed.`);
  if (newFamilyName && (await akGroup(newFamilyName))) {
    problems.push(`${newFamilyName} already exists: type another name in the form, or they are only added to it (not made its contact).`);
  }
}
const family = newFamily ? '' : t.nf_family_group || '';
const familyGroup = await akGroup(family);
if (family && !familyGroup) problems.push(`Family group not found in authentik: ${family}`);
const jellyfin = await akGroup('Jellyfin Users');
if (!jellyfin) problems.push('Group "Jellyfin Users" not found in authentik.');

return [{ json: {
  ticket: t.name, subject: t.subject, requester: t.raised_by, description: ticketNote(t.description),
  name, email, username, family, familyPk: familyGroup ? familyGroup.pk : null, newFamily, newFamilyName,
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
  r.newFamily ? `New family group: ${r.newFamilyName || '?'}, with them as the family contact` : null,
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
    " $json.newFamily ? `New family group: ${$json.newFamilyName || '?'}, with them as the family contact`"
    " : `Family group: ${$json.family || '(none)'}`, `Suggested username: ${$json.username}`, '',"
    " ...$json.problems.map(p => '⚠ ' + p), $json.description ? `Note: ${$json.description}` : '',"
    " '', 'Approve creates the account, adds it to Jellyfin Users (and the family group),"
    " and emails a set-password link that works for 7 days.',"
    " $json.newFamily ? 'It also creates the new family group, with the new account as its only member and family contact.' : ''].join('\\n') }}"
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
  if (r.newFamily) {
    // The admin may change the name in the form: "Smith" or "Family - Smith".
    const typed = String(f['Family group name'] || '').trim().replace(/^family\s*-\s*/i, '').trim();
    const groupName = typed ? `Family - ${typed}` : r.newFamilyName;
    try {
      if (!groupName) throw new Error('no name for the new family group');
      const existing = await akGroup(groupName);
      if (existing) {
        // Never take over somebody else's family group: only add them.
        await ak('POST', `core/groups/${existing.pk}/add_user/`, { pk: user.pk });
        done.push(`added to ${groupName}`);
        issues.push(`${groupName} already existed: ${username} was added, but not made its family contact. Change the contact by hand if needed.`);
      } else {
        const g = await ak('POST', 'core/groups/', { name: groupName, attributes: { contact: username } });
        done.push(`created ${groupName} with ${username} as its family contact`);
        await ak('POST', `core/groups/${g.pk}/add_user/`, { pk: user.pk });
        done.push(`added to ${groupName}`);
      }
    } catch (e) { issues.push(`New family group ${groupName || ''}: ${akError(e)}`); }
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
if (await refreshDirectory()) done.push('refreshed the Help Desk lists');
await setTicket(r.ticket, { nf_authentik_username: username });
await comment(r.ticket, `<p>Approved: ${esc(done.join(', '))}.</p>` + issues.map((i) => `<p>⚠ ${esc(i)}</p>`).join(''));
const startedFamily = done.find((d) => d.startsWith('created Family - '));
await reply(r.ticket, `<p>${esc(r.name)} now has a Nikflix account. We sent an email to ${esc(r.email)}`
  + ' with a link to set a password. The link works for 7 days.</p>'
  + (startedFamily ? `<p>We also started the family group ${esc(startedFamily.replace(/^created /, '').replace(/ with .*$/, ''))}, with ${esc(r.name)} as its family contact.</p>` : '')
  + (note ? `<p>${esc(note)}</p>` : ''));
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
  ticket: t.name, subject: t.subject, requester: t.raised_by, description: ticketNote(t.description),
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
// New group or members: show them in the next request's pickers at once.
const refreshed = done.length ? await refreshDirectory() : false;

await comment(r.ticket, `<p>Approved.</p><ul>${done.map((d) => `<li>${esc(d)}</li>`).join('')}</ul>`
  + (refreshed ? '<p>Refreshed the Help Desk lists.</p>' : '')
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

# ---------------------------------------------------------------- newer requests
# Access to an app, Sign-in help, Change or close an account. Each "Check
# the request" returns { ticket, subject, requester, description, title,
# summary, effect, target, problems, ... }; askAdmin and finish (in the
# helpers) do the rest. REQUEST_DESCRIPTION is the approval form's text.
REQUEST_DESCRIPTION = (
    "={{ [`Ticket ${$json.ticket}: ${$json.subject}`, `Asked by: ${$json.requester}`, '',"
    " ...$json.summary, '', ...$json.problems.map(p => '⚠ ' + p),"
    " $json.description ? `Note: ${$json.description}` : '', '', $json.effect].join('\\n') }}"
)

# Aerofoil (Switch shop) helpers. Aerofoil has no API keys: sign in at
# /login as n8n-automation (../secrets/n8n-aerofoil.yaml) and use the
# session cookie. Used by "Games: approve shop requests". The app-access
# workflow no longer creates shop accounts: Aerofoil signs people in with
# authentik and creates the account at the first sign-in (group "Switch
# Shop Users", attribute self_service_provision: aerofoil, changes only the
# reply).
AEROFOIL_JS = r"""
const AF = $env.AEROFOIL_URL;
const afLogin = async () => {
  const res = await this.helpers.httpRequest({
    method: 'POST', url: `${AF}/login`,
    body: `user=${encodeURIComponent($env.AEROFOIL_USER)}&password=${encodeURIComponent($env.AEROFOIL_PASSWORD)}`,
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    returnFullResponse: true, disableFollowRedirect: true, ignoreHttpStatusErrors: true,
  });
  const loc = String((res.headers || {}).location || '');
  const cookies = [].concat((res.headers || {})['set-cookie'] || []);
  const session = cookies.map((c) => String(c).split(';')[0]).find((c) => c.startsWith('session='));
  if (!session || /\/login/.test(loc)) throw new Error(`Aerofoil refused the n8n-automation login (status ${res.statusCode}, to ${loc || '-'})`);
  return session;
};
const af = (cookie, method, path, body) => this.helpers.httpRequest({
  method, url: `${AF}${path}`, body, json: true, headers: { Cookie: cookie },
});
const afUsers = async (cookie) => {
  const list = await af(cookie, 'GET', '/api/users');
  if (!Array.isArray(list)) throw new Error('Aerofoil /api/users did not return a list (session refused?)');
  return list;
};
const afFind = (list, username) => list.find((u) => String(u.user).toLowerCase() === String(username).toLowerCase()) || null;
// 16 characters without look-alikes (no 0/O, 1/l/I).
const newPassword = () => {
  const abc = 'abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789';
  let bytes;
  try { bytes = Array.from(require('crypto').randomBytes(16)); }
  catch (e) { bytes = Array.from(globalThis.crypto.getRandomValues(new Uint8Array(16))); }
  return bytes.map((b) => abc[b % abc.length]).join('');
};
"""

# "Games: approve shop requests": every 15 minutes, queue a download for
# each open Switch shop (Aerofoil) title request. See GAMES_APPROVE_JS.
GAMES_APPROVE_JS = r"""
// --- Games: approve shop requests (scripts/n8n/build_workflows.py) ---
// Aerofoil title requests ("Requests" page on shop.nikflix.ca) have no
// approve step: an admin searched Prowlarr and queued a release by hand.
// Every 15 minutes this workflow, signed in as n8n-automation:
//   1. lists all requests (GET /api/requests?all=1; this also closes the
//      requests whose title is now in the library);
//   2. for each open request, searches through Aerofoil
//      (/api/requests/search: Prowlarr with Aerofoil's indexers,
//      blacklist and seeder rules) and picks a release (pick() below):
//      a Switch release (NSW, NSP, NSZ, XCI, XCZ or a title id; no PC,
//      emulator or repack builds) whose title has every word of the game's
//      name (or its title id), not an update-only or DLC-only pack; Usenet first,
//      then the most seeders;
//   3. queues it (POST /api/downloads/queue), like the Queue button. The
//      download is imported by Aerofoil's own download job.
// A request still open TRY_AGAIN_HOURS after its download was queued gets
// the next release, MAX_TRIES at most; then one Gotify push (Media) asks a
// person to look. Denied requests are left alone. When a queued request
// closes, the requester gets a push (Gotify "Nikflix", My requests) if
// their shop user name is their Nikflix user name.
const TRY_AGAIN_HOURS = 24;
const MAX_TRIES = 3;
const MAX_PER_RUN = 5;

const notifyMedia = (title, lines, priority) => this.helpers.httpRequest({
  method: 'POST', url: `${$env.GOTIFY_URL}/message`, json: true,
  headers: { Authorization: `Bearer ${$env.GOTIFY_MEDIA_TOKEN}` },
  body: { title, message: lines.join('\n'), priority },
});
const norm = (s) => String(s || '').toLowerCase().normalize('NFKD').replace(/[̀-ͯ]/g, '')
  .replace(/[™®©]/g, '').replace(/&/g, ' and ').replace(/[^a-z0-9]+/g, ' ').trim();
const STOP = new Set(['the', 'of', 'and', 'a', 'an']);
const words = (name) => norm(name).split(' ').filter((w) => w && !STOP.has(w));
// "Switch" alone is not enough: PC repacks name "Switch Emulators".
const SWITCH = /\b(nsw|nsp|nsz|xci|xcz)\b|0100[0-9a-f]{12}/i;
const NOT_SWITCH = /\b(emulators?|yuzu|ryujinx|repack|fitgirl|dodi|elamigos|jc141|gog|steam|windows|win64|linux|macos|pc|x64|epub|pdf|cbz|cbr|1080p|720p|2160p|s\d\de\d\d)\b/i;
const PARTIAL = /\b(update|updates|dlc|dlcs|patch|cheats?|mods?|trainer|save|saves|ost|soundtrack)\b/i;
const pick = (req, results, tried) => {
  const name = words(req.title_name);
  const tid = String(req.title_id || '').toLowerCase();
  const ok = results.filter((r) => {
    const t = String(r.title || '');
    const n = ` ${norm(t)} `;
    if (tried.includes(t)) return false;
    if (!SWITCH.test(t)) return false;
    if (NOT_SWITCH.test(t)) return false;
    // "Game (NSP + Update + DLCs)" has the base game; "Game Update v1.2" does not.
    if (PARTIAL.test(t) && !/\+/.test(t)) return false;
    if ((r.size || 0) < 20 * 1024 * 1024) return false;
    const byId = tid && t.toLowerCase().includes(tid);
    const byName = name.length > 0 && name.every((w) => n.includes(` ${w} `));
    return byId || byName;
  });
  ok.sort((a, b) => (a.protocol === 'usenet' ? 0 : 1) - (b.protocol === 'usenet' ? 0 : 1)
    || (b.seeders || 0) - (a.seeders || 0) || (a.age_minutes || 0) - (b.age_minutes || 0));
  return ok[0] || null;
};
const gb = (n) => `${((n || 0) / 1e9).toFixed(1)} GB`;

const state = $getWorkflowStaticData('global');
state.req = state.req || {};   // request id -> { tried: [release titles], at, gaveUp }
const cookie = await afLogin();
const all = ((await af(cookie, 'GET', '/api/requests?all=1')) || {}).requests || [];
const now = Date.now();
const queued = [], skipped = [], done = [];
let budget = MAX_PER_RUN;

for (const req of all) {
  const key = String(req.id);
  const st = state.req[key];
  const who = (req.requesters || []).map((u) => u.user).filter(Boolean);
  if (req.status !== 'open') {
    if (st && req.status === 'closed' && !st.gaveUp) {
      done.push(`${req.title_name || req.title_id} (for ${who.join(', ') || '?'})`);
      for (const u of who) {
        await notifyUser(u, { title: 'Your game is in the Switch shop',
          message: `${req.title_name || req.title_id} is now in the shop. Install it with CyberFoil.`,
          click: $env.AEROFOIL_PUBLIC_URL, stream: 'my-requests' });
      }
    }
    delete state.req[key];
    continue;
  }
  if (st && st.gaveUp) continue;
  if (st && st.at && now - st.at < TRY_AGAIN_HOURS * 3600e3) continue;
  const tried = st ? st.tried : [];
  if (tried.length >= MAX_TRIES) {
    state.req[key] = { ...st, gaveUp: true };
    await notifyMedia(`Switch shop: request needs a look`, [
      `${req.title_name || req.title_id} (${req.title_id}), asked by ${who.join(', ') || '?'}`,
      `Still not in the library after ${MAX_TRIES} downloads:`, ...tried.map((t) => `- ${t}`),
      `Queue a release by hand on the Requests page: ${$env.AEROFOIL_PUBLIC_URL}/requests`], 6);
    continue;
  }
  // Nothing matched last time: search again only every 6 hours.
  if (st && st.noneAt && now - st.noneAt < 6 * 3600e3) continue;
  if (budget <= 0) break;
  // No URLSearchParams in n8n's Code node sandbox.
  const q = `title_id=${encodeURIComponent(req.title_id || '')}&title_name=${encodeURIComponent(req.title_name || '')}`;
  const res = await this.helpers.httpRequest({ method: 'GET', url: `${AF}/api/requests/search?${q}`,
    json: true, headers: { Cookie: cookie }, timeout: 120000 });
  if (!res || res.success === false) {
    skipped.push(`${req.title_name || req.title_id}: search failed (${(res && res.message) || '?'})`);
    continue;
  }
  const best = pick(req, res.results || [], tried);
  if (!best) {
    if (!st || !st.noneAt || now - st.noneAt > TRY_AGAIN_HOURS * 3600e3) {
      state.req[key] = { tried, at: 0, noneAt: now };
      skipped.push(`${req.title_name || req.title_id}: no matching release (${(res.results || []).length} results)`);
    }
    continue;
  }
  budget--;
  const qr = await af(cookie, 'POST', '/api/downloads/queue', {
    download_url: best.download_url, title: best.title, title_id: req.title_id,
    protocol: best.protocol, update_only: false,
  });
  state.req[key] = { tried: [...tried, best.title], at: now };
  if (qr && qr.success) queued.push(`${req.title_name || req.title_id}: ${best.title} (${best.protocol}, ${gb(best.size)}${best.protocol === 'torrent' ? `, ${best.seeders} seeders` : ''}) for ${who.join(', ') || '?'}`);
  else skipped.push(`${req.title_name || req.title_id}: queue failed for ${best.title} (${(qr && qr.message) || '?'})`);
}
if (queued.length || skipped.length || done.length) {
  await notifyMedia('Switch shop requests', [
    ...queued.map((x) => `Queued: ${x}`), ...done.map((x) => `In the shop: ${x}`), ...skipped.map((x) => `⚠ ${x}`)],
    skipped.length ? 5 : 3);
}
return [{ json: { queued, done, skipped } }];
"""

APP_CHECK = r"""
const t = await ticketFromWebhook('Access to an app');
if (!t) return [];
const problems = [];
const by = await requesterUser(t);
const target = await targetUser(t, by, problems);
const app = await hdDoc('NF App', t.nf_app);
if (!app) problems.push(`App not found: ${t.nf_app || '(none picked)'}`);
const group = app ? await akGroup(app.group_name) : null;
if (app && !group) problems.push(`Group not found in authentik: ${app.group_name}`);
const provision = group ? ((group.attributes || {}).self_service_provision || null) : null;
const already = !!(target && group && (target.groups_obj || []).some((g) => g.pk === group.pk));
if (already) problems.push(`${target.username} can already use ${t.nf_app}.`);
if (target && !target.is_active) problems.push(`${target.username} is closed (inactive).`);
const rel = await relation(by, target);
const refused = await refuseUnlessAllowed(t, by, target, rel, 'app access');
if (refused) return refused;
if (rel.warn) problems.push(rel.text);
const who = target ? `${target.name} (${target.username})` : t.nf_account || '?';
const effect = provision === 'aerofoil'
  ? `Approve adds the account to the authentik group ${group.name}. The person signs in to the Switch shop with their Nikflix account; the first sign-in creates the shop account.`
  : `Approve adds the account to the authentik group ${app ? app.group_name : '?'}.`;
return [{ json: {
  ticket: t.name, subject: t.subject, requester: t.raised_by, description: ticketNote(t.description),
  title: `${t.nf_app || 'app'} for ${target ? target.username : '?'}`,
  summary: [`App: ${t.nf_app || '?'} (group ${app ? app.group_name : '?'})`, `Account: ${who}`, rel.warn ? null : rel.text].filter(Boolean),
  effect,
  app: t.nf_app, groupName: app ? app.group_name : null, groupPk: group ? group.pk : null,
  provision, target: userSummary(target), already, problems,
} }];
"""

APP_DO = r"""
const r = $('Check the request').first().json;
if (await endIfNotApproved(r, `access to ${r.app}`)) return [];
const done = [];
const issues = [];
let replyHtml = `<p>${esc(r.target ? r.target.name : 'The account')} can now use ${esc(r.app)}. Sign in with the usual Nikflix account.</p>`;
if (!r.target) issues.push('No account: give access by hand.');
else if (!r.groupPk) issues.push(`Group ${r.groupName || '?'} not found: give access by hand.`);
else if (r.already) done.push(`${r.target.username} could already use ${r.app}`);
else {
  try {
    await ak('POST', `core/groups/${r.groupPk}/add_user/`, { pk: r.target.pk });
    done.push(`Added ${r.target.username} to ${r.groupName}`);
  } catch (e) { issues.push(akError(e)); }
}
if (r.provision === 'aerofoil' && r.target) {
  // Aerofoil signs in with authentik (OIDC): the first sign-in creates the
  // shop account. Tinfoil and CyberFoil cannot use SSO, so each person makes
  // an app password on the Profile page.
  const guide = `${$env.HELPDESK_PUBLIC_URL}/help/articles/switchshop`;
  const shop = $env.AEROFOIL_PUBLIC_URL;
  const host = esc(shop.replace(/^https?:\/\//, ''));
  replyHtml = `<p>${esc(r.target.name)} can now use the Switch shop at <a href="${shop}">${host}</a>. `
    + 'Click <b>Sign in with Nikflix</b> and use your usual Nikflix account. Your first sign-in creates your shop account.</p>'
    + '<p>The Switch cannot use that sign-in. On the shop website, open <b>Profile</b> and create an <b>app password</b> for your Switch, '
    + 'then enter its user name and password in CyberFoil.</p>'
    + `<p>To set up your Switch, see <a href="${guide}">Installing Switch games from the shop with CyberFoil</a>.</p>`;
}
return await finish(r, done, issues, replyHtml);
"""

SIGNIN_CHECK = r"""
const t = await ticketFromWebhook('Sign-in help');
if (!t) return [];
const RESEND = 'Send my invitation email again';
const MFA = 'Remove my two-factor sign-in (lost phone or key)';
const help = t.nf_signin_help || '';
const problems = [];
const by = await requesterUser(t);
const target = await targetUser(t, by, problems);
if (help !== RESEND && help !== MFA) problems.push(`Unknown request: ${help || '(none)'}`);
if (isAdminAccount(target)) problems.push(`${target.username} is an admin account: n8n does not change it. Do it by hand.`);
if (target && !target.is_active) problems.push(`${target.username} is closed (inactive).`);
let devices = [];
if (target && help === MFA) {
  devices = (await ak('GET', `authenticators/admin/all/?user=${target.pk}`))
    .map((d) => `${d.name || d.type} (${String(d.type).split('.').pop()})`);
  if (!devices.length) problems.push(`${target.username} has no two-factor devices.`);
}
if (target && help === RESEND && target.last_login) {
  problems.push(`${target.username} signed in before (${String(target.last_login).slice(0, 10)}): they can use "Forgot password" instead.`);
}
const rel = await relation(by, target);
const refused = await refuseUnlessAllowed(t, by, target, rel, 'sign-in help');
if (refused) return refused;
if (rel.warn) problems.push(rel.text);
const who = target ? `${target.name} (${target.username})` : t.nf_account || '?';
return [{ json: {
  ticket: t.name, subject: t.subject, requester: t.raised_by, description: ticketNote(t.description),
  title: `${help === MFA ? 'remove two-factor' : 'resend invitation'} for ${target ? target.username : '?'}`,
  summary: [`${help}`, `Account: ${who}`, target ? `Email: ${target.email}` : null,
    ...devices.map((d) => `Device: ${d}`), rel.warn ? null : rel.text].filter(Boolean),
  effect: help === MFA
    ? 'Approve deletes every two-factor device of the account (sign-in apps, passkeys, security keys, recovery codes). It then signs in with the password only.'
    : 'Approve emails a set-password link to the address above. It works for 7 days.',
  help, mfa: help === MFA, blocked: isAdminAccount(target), target: userSummary(target), problems,
} }];
"""

SIGNIN_DO = r"""
const r = $('Check the request').first().json;
if (await endIfNotApproved(r, r.help)) return [];
const done = [];
const issues = [];
if (!r.target) issues.push('No account: do it by hand.');
else if (r.blocked) issues.push(`${r.target.username} is an admin account: do it by hand.`);
else if (r.mfa) {
  // Device types are "authentik_stages_authenticator_<kind>.<Model>".
  const kinds = { totp: 'totp', webauthn: 'webauthn', static: 'static', email: 'email', sms: 'sms', duo: 'duo' };
  for (const d of await ak('GET', `authenticators/admin/all/?user=${r.target.pk}`)) {
    const kind = kinds[String(d.type).split('.')[0].replace('authentik_stages_authenticator_', '')];
    const label = `${d.name || d.type}`;
    if (!kind) { issues.push(`Not removed (unknown type ${d.type}): ${label}`); continue; }
    try {
      await ak('DELETE', `authenticators/admin/${kind}/${d.pk}/`);
      done.push(`Removed ${label} (${kind})`);
    } catch (e) { issues.push(`${label}: ${akError(e)}`); }
  }
  if (!done.length && !issues.length) done.push('No two-factor devices to remove');
} else {
  try {
    const stage = (await ak('GET', 'stages/email/?name=nikflix-recovery-email')).results[0];
    if (!stage) throw new Error('Email stage nikflix-recovery-email not found (or no permission to see it)');
    await ak('POST', `core/users/${r.target.pk}/recovery_email/`, { email_stage: stage.pk, token_duration: 'days=7' });
    done.push(`Sent a set-password email to ${r.target.email}`);
  } catch (e) { issues.push(akError(e)); }
}
return await finish(r, done, issues, r.mfa
  ? '<p>We removed the two-factor sign-in from the account. Sign in with the password only, then set up two-factor again in your account settings.</p>'
  : `<p>We sent a new email to ${esc(r.target ? r.target.email : '')} with a link to set a password. The link works for 7 days.</p>`);
"""

ACCOUNT_CHECK = r"""
const t = await ticketFromWebhook('Change or close an account');
if (!t) return [];
const NAME = 'Change the name';
const EMAIL = 'Change the email address';
const CLOSE = 'Close the account';
const change = t.nf_account_change || '';
const problems = [];
const by = await requesterUser(t);
const target = await targetUser(t, by, problems);
if (![NAME, EMAIL, CLOSE].includes(change)) problems.push(`Unknown change: ${change || '(none)'}`);
if (isAdminAccount(target)) problems.push(`${target.username} is an admin account: n8n does not change it. Do it by hand.`);
const newName = String(t.nf_new_name || '').trim();
const newEmail = String(t.nf_new_email || '').trim().toLowerCase();
if (change === NAME && !newName) problems.push('No new name given.');
if (change === EMAIL) {
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(newEmail)) problems.push(`The email address looks wrong: ${newEmail}`);
  const same = newEmail ? (await ak('GET', `core/users/?email=${encodeURIComponent(newEmail)}`)).results : [];
  if (same.length) problems.push(`Another account already has this email: ${same.map((u) => u.username).join(', ')}`);
}
if (change === CLOSE && target && !target.is_active) problems.push(`${target.username} is already closed.`);
const rel = await relation(by, target);
const refused = await refuseUnlessAllowed(t, by, target, rel, 'account changes');
if (refused) return refused;
if (rel.warn) problems.push(rel.text);
const who = target ? `${target.name} (${target.username})` : t.nf_account || '?';
const what = { [NAME]: `New name: ${newName}`, [EMAIL]: `New email: ${newEmail} (now ${target ? target.email : '?'})`,
  [CLOSE]: 'Close the account' }[change] || change;
return [{ json: {
  ticket: t.name, subject: t.subject, requester: t.raised_by, description: ticketNote(t.description),
  title: `${change.toLowerCase() || 'account change'} for ${target ? target.username : '?'}`,
  summary: [`Account: ${who}`, what, rel.warn ? null : rel.text].filter(Boolean),
  effect: {
    [NAME]: 'Approve changes the name in authentik. The apps take it at the next sign-in.',
    [EMAIL]: 'Approve changes the email address in authentik. Apps that match people by email (Help Desk, Seerr) may see a new user.',
    [CLOSE]: 'Approve turns the account off (inactive): it cannot sign in anywhere. Nothing is deleted; turn it on again in authentik.',
  }[change] || '',
  change, newName, newEmail, blocked: isAdminAccount(target), target: userSummary(target), problems,
} }];
"""

ACCOUNT_DO = r"""
const r = $('Check the request').first().json;
if (await endIfNotApproved(r, r.change)) return [];
const done = [];
const issues = [];
const values = { 'Change the name': r.newName ? { name: r.newName } : null,
  'Change the email address': r.newEmail ? { email: r.newEmail } : null,
  'Close the account': { is_active: false } }[r.change];
if (!r.target) issues.push('No account: do it by hand.');
else if (r.blocked) issues.push(`${r.target.username} is an admin account: do it by hand.`);
else if (!values) issues.push(`Nothing to change (${r.change}): do it by hand.`);
else {
  try {
    await ak('PATCH', `core/users/${r.target.pk}/`, values);
    done.push({ name: `Name: ${r.newName}`, email: `Email: ${r.newEmail}`, is_active: 'Account closed (inactive)' }[Object.keys(values)[0]]);
  } catch (e) { issues.push(akError(e)); }
}
// New name or email, or a closed account: update the pickers at once.
if (done.length) await refreshDirectory();
const who = esc(r.target ? r.target.name : 'the account');
return await finish(r, done, issues, {
  'Change the name': `<p>The name of ${who} is now ${esc(r.newName)}. Apps show it after the next sign-in.</p>`,
  'Change the email address': `<p>The email address of ${who} is now ${esc(r.newEmail)}. Use it to sign in.</p>`,
  'Close the account': `<p>We closed the account of ${who}. It cannot sign in any more. Open a ticket if you want it back.</p>`,
}[r.change] || '<p>Done.</p>');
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
  stream: 'my-tickets',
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
// Pending requests: start "Media: route and approve requests" at once.
if (type === 'MEDIA_PENDING' && b.request_id) {
  await this.helpers.httpRequest({
    method: 'POST', url: `http://localhost:${$env.N8N_PORT || 5678}/webhook/seerr-request-pending`, json: true,
    headers: { 'x-nikflix-secret': $env.SEERR_WEBHOOK_SECRET }, body: { request_id: b.request_id },
  });
}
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
  stream: 'my-requests',
  title: `${titles[type] || type}: ${b.subject || ''}`.slice(0, 250),
  message: String(b.message || b.comment_message || '').slice(0, 1000) || ' ',
  tags: [type === 'MEDIA_AVAILABLE' ? 'tada' : type.startsWith('ISSUE') ? 'wrench' : 'movie_camera'],
  click: link,
});
return [{ json: { type, user: u.username } }];
"""

# ---------------------------------------------------------------- request approval
# Seerr sends a request to its default server. Its override rules can change
# the profile, root folder and tags, but not the server. This workflow routes
# and approves every pending request:
#   1. Find the first rule in ROUTES that matches the title on TMDB (read
#      through Seerr); no match means the default server for the media type.
#   2. Put the request on that server, with the server's root folder and a
#      quality profile: series always get the server's 1080p profile. Movies
#      released in the last 10 years (or not released yet), and Criterion
#      Collection films (Wikipedia's list, see criterionKeys), get MOVIE_4K_PROFILE (4K preferred, 1080p accepted when
#      there is no 4K release); older movies get the server's 1080p profile.
#   3. Approve it. Seerr then sends it to Sonarr/Radarr.
# Triggers: "Notify: Seerr request updates" forwards each MEDIA_PENDING
# webhook (one request), and a sweep every 15 minutes handles every pending
# request that is left (for example after n8n was down).
# Not done here: 4K requests (no 4K servers) and requests that Seerr
# approved at once (admins): those go to the server the requester chose.
REQUEST_APPROVE_JS = r"""
// --- Media: route and approve requests (scripts/n8n/build_workflows.py) ---
// A rule matches when any one of its "any" entries matches. An entry matches
// when all of its keys match: keywords (TMDB keyword ids), genres (TMDB
// genre ids), originalLanguage (ISO 639-1 codes); any id in a list is enough.
const ANIME = [
  { keywords: [210024] },                         // TMDB keyword "anime"
  { genres: [16], originalLanguage: ['ja'] },     // Animation, Japanese
];
const ROUTES = [
  { name: 'Anime series', mediaType: 'tv', server: 'Sonarr (anime)', any: ANIME },
  { name: 'Anime movies', mediaType: 'movie', server: 'Radarr (anime)', any: ANIME },
];
// Movies get this Radarr profile when they are new or Criterion films. It
// prefers 2160p (smaller x265 releases) and accepts 1080p (one quality
// group, ranked by custom format scores). Most of the library already uses
// it. Everything else gets the server's default profile in Seerr (1080p).
const MOVIE_4K_PROFILE = '2160p Efficient';
const NEW_MOVIE_YEARS = 10;
// Criterion Collection films get MOVIE_4K_PROFILE even when they are older.
// TMDB has no reliable Criterion marker, so the list comes from Wikipedia's
// "List of films in the Criterion Collection": one request a day at most,
// cached in the workflow's static data. A film matches on its title or
// original title plus the release year (+/- 1). CRITERION adds TMDB movie
// ids by hand, for films that the title match misses.
const CRITERION = new Set([]);
const CRITERION_URL = 'https://en.wikipedia.org/w/api.php?action=parse'
  + '&page=List_of_films_in_the_Criterion_Collection&prop=wikitext&format=json&formatversion=2';
const normTitle = (t) => String(t || '').normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
  .replace(/\s*\([^)]*\bfilm\)\s*$/, '').replace(/&/g, ' and ').replace(/[^a-z0-9]+/g, ' ').trim()
  .replace(/^(the|a|an) /, '');
// One key per title and year ("seven samurai|1954"). Some rows have no spine
// cell (rowspan), so the film is the first italic cell followed by a year.
const parseCriterion = (wikitext) => {
  const keys = new Set();
  for (const block of wikitext.split('\n|-').slice(1)) {
    const cells = block.split('\n')
      .filter((l) => l.startsWith('|') && !l.startsWith('|-') && !l.startsWith('|}'))
      .map((l) => l.slice(1).replace(/^\s*(?:rowspan|colspan|style)="[^"]*"\s*\|/, '').trim());
    const i = cells.findIndex((c, j) => c.includes("''") && /^\d{4}/.test(cells[j + 1] || ''));
    if (i < 0) continue;
    const year = cells[i + 1].slice(0, 4);
    const film = cells[i];
    const names = [];
    const link = film.match(/\[\[([^\]|]+)(?:\|([^\]]+))?\]\]/);
    if (link) names.push(link[1], link[2] || link[1]);
    const sort = film.match(/\{\{sortname\|([^|}]*)\|([^|}]*)(?:\|([^|}]*))?/i);
    if (sort) names.push(`${sort[1]} ${sort[2]}`, sort[3] || '');
    if (!names.length) names.push(film.replace(/\{\{[^}]*\}\}|''|<[^>]*>/g, ''));
    for (const n of names) { const k = normTitle(n); if (k) keys.add(`${k}|${year}`); }
  }
  return keys;
};
const cache = $getWorkflowStaticData('global');
const DAY = 24 * 3600 * 1000;
const criterionKeys = async () => {
  if (!cache.criterion || Date.now() - (cache.criterionAt || 0) > DAY) {
    try {
      const r = await this.helpers.httpRequest({ url: CRITERION_URL, json: true,
        headers: { 'User-Agent': 'criterion-list-sync/1.0 (personal media server; one request a day)' } });
      const keys = [...parseCriterion(r.parse.wikitext)];
      if (keys.length < 1000) throw new Error(`only ${keys.length} films parsed`);
      cache.criterion = keys;
      cache.criterionAt = Date.now();
    } catch (e) {
      // Keep the old list (if any) and try again in an hour.
      cache.criterionAt = Date.now() - DAY + 3600 * 1000;
      if (!cache.criterionWarned) {
        cache.criterionWarned = true;
        await notifyAdmins({ title: 'Criterion list not updated', priority: 2,
          message: `Wikipedia: ${e.message}. Older movies are matched with the last list (${(cache.criterion || []).length} entries).` });
      }
      return new Set(cache.criterion || []);
    }
    cache.criterionWarned = false;
  }
  return new Set(cache.criterion);
};
const isCriterion = async (d) => {
  if (CRITERION.has(Number(d.id))) return true;
  const y = Number(String(d.releaseDate || '').slice(0, 4));
  if (!y) return false;
  const keys = await criterionKeys();
  return [d.title, d.originalTitle].some((t) => [y - 1, y, y + 1].some((yy) => keys.has(`${normTitle(t)}|${yy}`)));
};
const seerr = (method, path, body) => this.helpers.httpRequest({
  method, url: `${$env.SEERR_URL}/api/v1/${path}`, body, json: true,
  headers: { 'X-Api-Key': $env.SEERR_API_KEY },
});
const entryMatches = (e, d) => {
  if (e.keywords && !(d.keywords || []).some((k) => e.keywords.includes(k.id))) return false;
  if (e.genres && !(d.genres || []).some((g) => e.genres.includes(g.id))) return false;
  if (e.originalLanguage && !e.originalLanguage.includes(d.originalLanguage)) return false;
  return true;
};

const first = $input.first().json;
let ids;
if (first.headers) {   // webhook from "Notify: Seerr request updates"
  if (first.headers['x-nikflix-secret'] !== $env.SEERR_WEBHOOK_SECRET) {
    throw new Error('Webhook secret does not match: request ignored');
  }
  ids = [Number((first.body || {}).request_id)].filter(Boolean);
} else {               // sweep
  ids = [];
  for (let skip = 0; ; skip += 100) {
    const page = await seerr('GET', `request?take=100&skip=${skip}&filter=pending`);
    ids.push(...page.results.map((r) => r.id));
    if (skip + 100 >= page.pageInfo.results) break;
  }
}
if (!ids.length) return [{ json: { pending: 0 } }];

const servers = { tv: await seerr('GET', 'settings/sonarr'), movie: await seerr('GET', 'settings/radarr') };
const out = [];
for (const id of ids) {
  const req = await seerr('GET', `request/${id}`);
  const kind = req.type;
  const label = `request ${id}`;
  if (req.status !== 1) { out.push({ id, skipped: 'not pending' }); continue; }
  if (req.is4k) { out.push({ id, skipped: '4K: no 4K server' }); continue; }
  const details = await seerr('GET', `${kind}/${req.media.tmdbId}`);
  const title = details.title || details.name || label;
  const route = ROUTES.find((r) => r.mediaType === kind && r.any.some((e) => entryMatches(e, details)));
  const server = route
    ? servers[kind].find((s) => s.name === route.server && !s.is4k)
    : servers[kind].find((s) => s.isDefault && !s.is4k);
  if (!server) {
    await notifyAdmins({ title: `Request not approved: ${title}`, priority: 4,
      message: `No Seerr server "${route ? route.server : 'default ' + kind}". The request stays pending.`,
      click: `${$env.SEERR_PUBLIC_URL}/requests` });
    out.push({ id, title, skipped: 'no server' });
    continue;
  }
  let profileId = server.activeProfileId;
  let profileName = server.activeProfileName;
  let why = kind === 'tv' ? 'series' : 'older movie';
  if (kind === 'movie') {
    const cutoff = new Date();
    cutoff.setFullYear(cutoff.getFullYear() - NEW_MOVIE_YEARS);
    const released = details.releaseDate ? new Date(details.releaseDate) : null;
    const isNew = !released || released >= cutoff;
    const criterion = !isNew && await isCriterion(details);
    if (isNew || criterion) {
      const svc = await seerr('GET', `service/radarr/${server.id}`);
      const p = (svc.profiles || []).find((x) => x.name === MOVIE_4K_PROFILE);
      if (!p) throw new Error(`${server.name} has no profile "${MOVIE_4K_PROFILE}"`);
      profileId = p.id;
      profileName = p.name;
      why = criterion ? 'Criterion' : 'new movie';
    }
  }
  if (req.serverId !== server.id || req.rootFolder !== server.activeDirectory || req.profileId !== profileId) {
    const body = {
      mediaType: kind, serverId: server.id, profileId,
      rootFolder: server.activeDirectory, tags: server.tags || [], userId: req.requestedBy.id,
    };
    if (kind === 'tv') {
      body.seasons = (req.seasons || []).map((s) => s.seasonNumber);
      if (server.activeLanguageProfileId) body.languageProfileId = server.activeLanguageProfileId;
    }
    await seerr('PUT', `request/${id}`, body);
  }
  await seerr('POST', `request/${id}/approve`);
  out.push({ id, title, route: route ? route.name : 'default', server: server.name, folder: server.activeDirectory,
            profile: profileName, why });
}
return out.map((json) => ({ json }));
"""

# ---------------------------------------------------------------- error alert
ERROR_JS = r"""
const e = $input.first().json;
const wf = (e.workflow || {}).name || 'unknown workflow';
const ex = e.execution || {};
const msg = (ex.error || {}).message || 'Unknown error';
// One push per incident, not one per run: a scheduled workflow that fails
// every 5 minutes for hours sent a push every 5 minutes (qBittorrent
// unreachable, 2026-12-10). An incident is the same workflow failing with
// the same message. A gap of more than NEW_AFTER_MIN since the last
// failure means it recovered in between, so the next failure is a new
// incident. During one incident a reminder goes out every REMIND_HOURS.
// The state is the workflow's static data (saved for non-manual runs).
const NEW_AFTER_MIN = 60;
const REMIND_HOURS = 6;
const now = Date.now();
const state = $getWorkflowStaticData('global');
state.incidents = state.incidents || {};
for (const [k, v] of Object.entries(state.incidents)) {
  if (now - v.lastSeen > NEW_AFTER_MIN * 60e3) delete state.incidents[k];
}
const key = `${(e.workflow || {}).id || wf}|${ex.lastNodeExecuted || ''}|${msg.slice(0, 200)}`;
const inc = state.incidents[key];
if (inc) {
  inc.lastSeen = now;
  inc.count += 1;
  if (now - inc.lastSent < REMIND_HOURS * 3600e3) return [];
  inc.lastSent = now;
} else {
  state.incidents[key] = { firstSeen: now, lastSeen: now, lastSent: now, count: 1 };
}
const cur = state.incidents[key];
// Markdown, with the execution link in the text: not every Gotify client
// opens the click URL (see notifyAdmins).
const md = (s) => String(s ?? '').replace(/([\\`*_{}\[\]()<>#+!|~-])/g, '\\$1');
const since = new Date(cur.firstSeen).toISOString().slice(0, 16).replace('T', ' ');
const text = [
  `${md(msg)}  \nNode: ${md(ex.lastNodeExecuted || '?')}`,
  cur.count > 1
    ? `Still failing: ${cur.count} failed runs since ${since} UTC.`
    : `Repeats of this error are silenced for ${REMIND_HOURS} hours.`,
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

# ---------------------------------------------------------------- blocked imports
# Sonarr/Radarr block an automatic import when a release was found by series
# or movie ID but its name does not match the title (for example
# "Happiness.S02E01..." for the series "Happiness (2025)"). This imports
# those downloads, after checking every file in the download folder:
#   - a dangerous file type (exe, lnk, scr...) anywhere: the release is fake.
#     Remove it from the download client, blocklist it (the arr searches
#     again), notify.
#   - a file type that is not on the safe list (archives, unknown): do not
#     import, notify once.
#   - only video and safe extra files: import the videos (not samples), each
#     matched to an episode that was grabbed for this download.
# Files are listed through the arr's own file browser API, so n8n needs no
# access to the NAS.
IMPORT_FIX_JS = r"""
// --- Media: fix blocked imports (scripts/n8n/build_workflows.py) ---
const ARRS = [
  { name: 'Sonarr', kind: 'series', url: $env.SONARR_URL, key: $env.SONARR_API_KEY },
  { name: 'Sonarr (anime)', kind: 'series', url: $env.SONARR_ANIME_URL, key: $env.SONARR_ANIME_API_KEY },
  { name: 'Radarr', kind: 'movie', url: $env.RADARR_URL, key: $env.RADARR_API_KEY },
  { name: 'Radarr (anime)', kind: 'movie', url: $env.RADARR_ANIME_URL, key: $env.RADARR_ANIME_API_KEY },
];
// Only these are imported.
const VIDEO = new Set(['mkv', 'mp4', 'm4v', 'avi', 'mov', 'wmv', 'ts', 'm2ts', 'mpg', 'mpeg', 'webm']);
// Allowed next to the video, never imported by this workflow.
const SAFE_EXTRA = new Set(['srt', 'ass', 'ssa', 'sub', 'idx', 'sup', 'vtt', 'nfo', 'txt', 'jpg', 'jpeg',
  'png', 'sfv', 'md5', 'par2', 'nzb']);
// Never in a real TV or movie release: the release is fake or malware.
const DANGEROUS = new Set(['exe', 'scr', 'bat', 'cmd', 'com', 'lnk', 'pif', 'msi', 'msp', 'mst', 'msu', 'msc',
  'ps1', 'psm1', 'psd1', 'vbs', 'vbe', 'js', 'jse', 'wsf', 'wsh', 'ws', 'wsc', 'jar', 'hta', 'htc', 'reg', 'dll',
  'cpl', 'inf', 'chm', 'hlp', 'gadget', 'application', 'appref-ms', 'scf', 'sct', 'shb', 'shs', 'url', 'apk',
  'app', 'dmg', 'pkg', 'deb', 'rpm', 'sh', 'bash', 'py', 'pyw', 'pl', 'iso', 'img', 'vhd', 'vhdx', 'docm',
  'xlsm', 'pptm']);
const ID_MATCH = /matched to (series|movie) by ID/i;

const extOf = (name) => { const i = name.lastIndexOf('.'); return i > 0 ? name.slice(i + 1).toLowerCase() : ''; };
// "Show.S01E01.exe.mkv": a dangerous extension hidden before the last one.
const hiddenExt = (name) => { const p = name.toLowerCase().split('.'); return p.length > 2 && DANGEROUS.has(p[p.length - 2]); };
const base = (p) => p.slice(p.lastIndexOf('/') + 1);

// Notify each held download once (7 days); errors at most every 6 hours.
const state = $getWorkflowStaticData('global');
state.seen = state.seen || {};
const now = Date.now();
for (const [k, t] of Object.entries(state.seen)) if (now - t > 7 * 864e5) delete state.seen[k];
const onceWithin = (k, ms) => { if (state.seen[k] && now - state.seen[k] < ms) return false; state.seen[k] = now; return true; };

const imported = [], rejected = [], held = [], errors = [];

const client = (a) => (method, path, qs, body) => this.helpers.httpRequest({
  method, url: `${a.url}/api/v3/${path}`, qs, body, json: true, headers: { 'X-Api-Key': a.key },
});

async function listFiles(api, dir, depth = 0, out = []) {
  const r = await api('GET', 'filesystem', { path: dir.endsWith('/') ? dir : `${dir}/`, includeFiles: true });
  out.push(...(r.files || []));
  if (out.length > 1000) throw new Error(`more than 1000 files in ${dir}`);
  if (depth < 3) for (const d of r.directories || []) await listFiles(api, d.path, depth + 1, out);
  return out;
}

function hold(a, dl, title, reason) {
  if (onceWithin(`hold:${a.name}:${dl}:${reason}`, 7 * 864e5)) held.push(`${a.name}: ${title}\n  ${reason}`);
}

async function handle(a, api, dl, recs) {
  const r0 = recs[0], title = r0.title, folder = r0.outputPath;
  if (!folder) return hold(a, dl, title, 'The download client reports no output folder.');
  let files = await listFiles(api, folder);
  if (!files.length && VIDEO.has(extOf(folder))) {
    // A single-file torrent: the output path is the file itself.
    files = (await listFiles(api, folder.slice(0, folder.lastIndexOf('/') + 1), 3)).filter((f) => f.path === folder);
  }
  if (!files.length) return hold(a, dl, title, 'No files found in the download folder.');

  const bad = files.filter((f) => DANGEROUS.has(extOf(f.name)) || hiddenExt(f.name));
  if (bad.length) {
    for (const r of recs) {
      await api('DELETE', `queue/${r.id}`, { removeFromClient: true, blocklist: true });
    }
    rejected.push(`${a.name}: ${title}\n  unsafe: ${bad.slice(0, 5).map((f) => f.name).join(', ')}\n  removed, blocklisted, searching again`);
    return;
  }
  const unknown = files.filter((f) => !VIDEO.has(extOf(f.name)) && !SAFE_EXTRA.has(extOf(f.name)));
  if (unknown.length) {
    return hold(a, dl, title, `File types not on the safe list: ${unknown.slice(0, 5).map((f) => f.name).join(', ')}`);
  }
  const videos = new Set(files.filter((f) => VIDEO.has(extOf(f.name))).map((f) => f.path));
  if (!videos.size) return hold(a, dl, title, 'No video file in the download.');

  const items = (await api('GET', 'manualimport', { folder, downloadId: dl, filterExistingFiles: false }))
    .filter((i) => videos.has(i.path) && VIDEO.has(extOf(i.path)))
    .filter((i) => !(i.rejections || []).some((x) => /sample/i.test(x.reason || '')));
  if (!items.length) return hold(a, dl, title, 'The arr found no importable video (only samples?).');

  const common = (i) => ({
    path: i.path, folderName: i.folderName, quality: i.quality, downloadId: dl,
    languages: (i.languages || []).length ? i.languages : [{ id: 1, name: 'English' }],
    releaseGroup: i.releaseGroup, indexerFlags: i.indexerFlags || 0,
  });
  let files2;
  if (a.kind === 'series') {
    const seriesId = r0.seriesId;
    const allowed = new Set(recs.map((r) => r.episodeId));
    const eps = await api('GET', 'episode', { seriesId });
    const bySE = new Map(eps.map((e) => [`${e.seasonNumber}x${e.episodeNumber}`, e.id]));
    const byAbs = new Map(eps.filter((e) => e.absoluteEpisodeNumber).map((e) => [e.absoluteEpisodeNumber, e.id]));
    const best = new Map(); // episode key -> largest file
    for (const i of items) {
      const p = (await api('GET', 'parse', { title: base(i.path) })).parsedEpisodeInfo || {};
      let ids = (p.episodeNumbers || []).length
        ? p.episodeNumbers.map((n) => bySE.get(`${p.seasonNumber}x${n}`))
        : (p.absoluteEpisodeNumbers || []).map((n) => byAbs.get(n));
      if (!ids.length && items.length === 1 && allowed.size === 1) ids = [...allowed];
      if (!ids.length || ids.some((id) => !id || !allowed.has(id))) {
        return hold(a, dl, title, `${base(i.path)} does not match an episode grabbed for this download.`);
      }
      const k = ids.slice().sort().join(',');
      if (!best.has(k) || best.get(k).size < i.size) best.set(k, { ...i, ids });
    }
    files2 = [...best.values()].map((i) => ({
      ...common(i), seriesId, episodeIds: i.ids, releaseType: i.ids.length > 1 ? 'multiEpisode' : 'singleEpisode',
    }));
  } else {
    if (items.length !== 1) return hold(a, dl, title, `${items.length} video files: import by hand.`);
    files2 = [{ ...common(items[0]), movieId: r0.movieId }];
  }
  await api('POST', 'command', undefined, { name: 'ManualImport', files: files2, importMode: 'auto' });
  imported.push(`${a.name}: ${title} (${files2.length} file${files2.length > 1 ? 's' : ''})`);
}

for (const a of ARRS) {
  if (!a.url || !a.key) { errors.push(`${a.name}: URL or API key missing in n8n's environment`); continue; }
  const api = client(a);
  try {
    const q = (await api('GET', 'queue', { pageSize: 500 })).records || [];
    const groups = {};
    for (const r of q) {
      if (r.trackedDownloadState !== 'importBlocked') continue;
      const msg = (r.statusMessages || []).flatMap((s) => s.messages || []).join(' ');
      if (ID_MATCH.test(msg)) (groups[r.downloadId] = groups[r.downloadId] || []).push(r);
    }
    for (const [dl, recs] of Object.entries(groups)) {
      try { await handle(a, api, dl, recs); } catch (e) { errors.push(`${a.name}: ${recs[0].title}: ${e.message}`); }
    }
  } catch (e) { errors.push(`${a.name}: ${e.message}`); }
}

const errs = errors.filter((e) => onceWithin(`err:${e}`, 6 * 3600e3));
const notify = (title, lines, priority) => this.helpers.httpRequest({
  method: 'POST', url: `${$env.GOTIFY_URL}/message`, json: true,
  headers: { Authorization: `Bearer ${$env.GOTIFY_MEDIA_TOKEN}` },
  body: { title, message: lines.join('\n'), priority },
});
if (rejected.length) await notify('Unsafe download removed', rejected, 8);
if (held.length || errs.length) await notify('Import needs a look', [...held, ...errs], 5);
if (imported.length) await notify('Blocked import fixed', imported, 2);
return [{ json: { imported, rejected, held, errors } }];
"""


LEAVING_SOON_JS = r"""
// --- Media: Leaving Soon cleanup (scripts/n8n/build_workflows.py) ---
// Maintainerr's "Leaving Soon: ..." collections stay on "Do nothing", so the
// lists stay up to date (Maintainerr's rule handler, every 8 hours) and
// nothing is deleted. On each delete day (START, then every EVERY_DAYS
// days) this workflow refreshes the lists, switches them to "Delete",
// starts Maintainerr's collection handler, and switches them back when it
// is done. The refresh runs just before the delete, so anything played
// (even unfinished) up to then drops off its list and is kept. Only items
// that have been on a list for GRACE_DAYS or more are deleted; newer ones
// wait for the next delete day. Runs every 15 minutes; each run does one
// step.
const START = '2026-12-31';
const EVERY_DAYS = 90;
const GRACE_DAYS = 14;
const WARN_DAYS = 3;          // admin heads-up this many days before
const NOT_BEFORE_UTC = 11;    // Maintainerr's 08:00 UTC rule run is done by then
const TZ = 'America/Toronto';
const DELETE = 0, DO_NOTHING = 4;
const PREFIX = /^Leaving Soon/;
const UI = 'https://maintainerr.lab.pcenicni.dev';

const mt = (method, path, body) => this.helpers.httpRequest({
  method, url: `${$env.MAINTAINERR_URL}/api/${path}`, body, json: true });
const state = $getWorkflowStaticData('global');
const tb = (b) => `${((b || 0) / 1e12).toFixed(1)} TB`;

// Dates are days in Toronto, counted from START.
const today = new Intl.DateTimeFormat('en-CA', { timeZone: TZ, year: 'numeric', month: '2-digit', day: '2-digit' })
  .format(new Date());
const dayNo = (d) => Date.UTC(+d.slice(0, 4), +d.slice(5, 7) - 1, +d.slice(8, 10)) / 864e5;
const since = dayNo(today) - dayNo(START);
const dateAt = (n) => new Date((dayNo(START) + n) * 864e5).toISOString().slice(0, 10);
const isDeleteDay = since >= 0 && since % EVERY_DAYS === 0;
const nextDelete = dateAt(since < 0 ? 0 : Math.floor(since / EVERY_DAYS) * EVERY_DAYS + (isDeleteDay ? 0 : EVERY_DAYS));
const afterThis = dateAt((Math.max(0, Math.floor(since / EVERY_DAYS)) + 1) * EVERY_DAYS);
const daysToNext = dayNo(nextDelete) - dayNo(today);
const lateEnough = new Date().getUTCHours() >= NOT_BEFORE_UTC;

// Rule groups: PUT /api/rules replaces the whole group, so send every field
// back as it is and change only what is asked.
const COLL_KEYS = ['visibleOnRecommended', 'visibleOnHome', 'deleteAfterDays', 'manualCollection',
  'manualCollectionName', 'keepLogsForMonths', 'sortTitle', 'mediaServerSort', 'overlayEnabled',
  'overlayTemplateId', 'overlayScope'];
const FLAT_KEYS = ['arrAction', 'listExclusions', 'cleanupLeftoverFolders', 'forceSeerr', 'forceOmbi',
  'tautulliWatchedPercentOverride', 'radarrSettingsId', 'sonarrSettingsId', 'sportarrSettingsId',
  'radarrQualityProfileId', 'sonarrQualityProfileId', 'sportarrQualityProfileId', 'tagInArr',
  'keepInMaintainerrOnly'];
const groups = async () => (await mt('GET', 'rules')).filter((g) => g.collection && PREFIX.test(g.name));
const setAction = async (g, arrAction) => {
  const c = g.collection;
  const p = {
    id: g.id, name: g.name, description: g.description, libraryId: g.libraryId, isActive: g.isActive,
    useRules: g.useRules, dataType: g.dataType, notifications: g.notifications,
    ruleHandlerCronSchedule: g.ruleHandlerCronSchedule,
    rules: [...g.rules].sort((a, b) => a.id - b.id).map((r) => JSON.parse(r.ruleJson)),
    collection: Object.fromEntries(COLL_KEYS.map((k) => [k, c[k]])),
  };
  for (const k of FLAT_KEYS) p[k] = c[k];
  p.arrAction = arrAction;
  p.collection.deleteAfterDays = GRACE_DAYS;
  const r = await mt('PUT', 'rules', p);
  if (!r || r.code !== 1) throw new Error(`Maintainerr refused the update of '${g.name}': ${r && r.message}`);
};
const busy = async () => {
  const rs = await mt('GET', 'rules/execute/status');
  const ch = await mt('GET', 'tasks/Collection%20Handler/status');
  return Boolean(rs.processingQueue || rs.executingRuleGroupId != null || (rs.queue || []).length
    || (rs.pendingRuleGroupIds || []).length || ch.running);
};
const summary = async () => Object.fromEntries((await mt('GET', 'collections'))
  .filter((c) => PREFIX.test(c.title))
  .map((c) => [c.id, { title: c.title, count: c.mediaCount || 0, bytes: c.totalSizeBytes || 0,
    handled: c.handledMediaAmount || 0, handledBytes: c.handledMediaSizeBytes || 0 }]));

const gs = await groups();
if (!gs.length) throw new Error('No Maintainerr rule named "Leaving Soon ..." found');

// Step 3: a cleanup was started. When the handler is done, switch back.
if (state.running) {
  if (await busy()) return [{ json: { step: 'waiting for the collection handler', run: state.running } }];
  for (const g of gs) if (g.collection.arrAction !== DO_NOTHING) await setAction(g, DO_NOTHING);
  const after = await summary();
  const before = state.before || {};
  const lines = Object.entries(after).map(([id, a]) => {
    const b = before[id] || a;
    return `${a.title}: ${a.handled - b.handled} deleted (${tb(a.handledBytes - b.handledBytes)}), `
      + `${a.count} still listed`;
  });
  state.lastRun = state.running;
  delete state.running;
  delete state.before;
  await notifyAdmins({ title: 'Leaving Soon cleanup done', priority: 3, click: UI,
    message: `${lines.join('\n')}\nNext cleanup: ${afterThis}` });
  return [{ json: { step: 'done', lines, next: afterThis } }];
}

// Safety: outside a cleanup the collections must be on "Do nothing".
const wrong = gs.filter((g) => g.collection.arrAction !== DO_NOTHING);
if (wrong.length) {
  for (const g of wrong) await setAction(g, DO_NOTHING);
  await notifyAdmins({ title: 'Leaving Soon: action reset', priority: 4, click: UI,
    message: `Set back to "Do nothing" outside a cleanup run: ${wrong.map((g) => g.name).join(', ')}. `
      + 'Deletes only happen on the cleanup days (n8n "Media: Leaving Soon cleanup").' });
}

// Step 1: on a delete day, after the morning rule run, refresh the lists.
// Step 2: when the refresh is done, start the cleanup.
if (isDeleteDay && state.lastRun !== today) {
  if (!lateEnough || await busy()) return [{ json: { step: 'delete day, waiting for Maintainerr', today } }];
  if (state.refreshed !== today) {
    await mt('POST', 'rules/execute');
    state.refreshed = today;
    return [{ json: { step: 'refreshing the lists', today } }];
  }
  state.before = await summary();
  for (const g of gs) await setAction(g, DELETE);
  await mt('POST', 'collections/handle');
  state.running = today;
  await notifyAdmins({ title: 'Leaving Soon cleanup started', priority: 3, click: UI,
    message: `Lists refreshed. Deleting the items that have been on a Leaving Soon list for ${GRACE_DAYS} days `
      + 'or more and were not played since.' });
  return [{ json: { step: 'started', today } }];
}

// Heads-up to the admins a few days before.
if (daysToNext === WARN_DAYS && state.warned !== today && lateEnough) {
  const s = Object.values(await summary());
  state.warned = today;
  await notifyAdmins({ title: `Leaving Soon cleanup on ${nextDelete}`, priority: 3, click: UI,
    message: `${s.map((c) => `${c.title}: ${c.count} listed (${tb(c.bytes)})`).join('\n')}\n`
      + `Items listed for ${GRACE_DAYS} days or more by then are deleted, unless someone plays them first. `
      + 'Exclude anything to keep in Maintainerr.' });
}
return [{ json: { step: 'idle', today, nextDelete } }];
"""


# ------------------------------------------------------- books: comics and manga
SORT_COMICS_JS = r"""
// --- Books: sort comics and manga (scripts/n8n/build_workflows.py) ---
// BookOrbit book requests have two media: e-book and audiobook. A comic or
// manga is an e-book request, so it is filed into the e-book library
// ("books") unless the requester picks another one. Every 15 minutes this
// workflow moves, with BookOrbit's own move job (files, progress, shelves):
//   1. books  -> Manga   comic-only books (CBZ/CBR/CB7) that look like manga
//   2. books  -> Comics  the other comic-only books
//   3. Comics -> Manga   books in Comics that look like manga
// A book that also has an e-book file (EPUB, PDF, ...) is not moved out of
// "books". A book looks like manga when any of these is true:
//   - a genre or tag is Manga (or a manga demographic: Shonen, Seinen, ...)
//   - its language is Japanese
//   - its publisher is a manga publisher (PUBLISHERS)
// To keep a book in Comics, remove the genre/tag or correct the publisher.
// To send one to Manga by hand, add the tag "Manga".
// API key: BookOrbit "n8n: books automations" (write,
// library_edit_metadata, libraries books, Comics and Manga only).
const BOOKS = 'books', COMICS = 'Comics', MANGA_LIB = 'Manga';
const COMIC_FORMATS = ['cbz', 'cbr', 'cb7', 'cbx'];
const EBOOK_FORMATS = ['epub', 'kepub', 'mobi', 'azw3', 'azw', 'fb2', 'pdf', 'djvu'];
const MANGA = ['Manga', 'manga', 'MANGA', 'Shonen', 'Shounen', 'Seinen', 'Shojo', 'Shoujo', 'Josei'];
const JAPANESE = ['ja', 'jpn', 'jp', 'Japanese', 'japanese'];
const PUBLISHERS = ['VIZ', 'Kodansha', 'Yen Press', 'Seven Seas', 'Square Enix', 'Vertical', 'Tokyopop',
  'Shueisha', 'Shogakukan', 'Denpa', 'Ghost Ship', 'Airship', 'Dark Horse Manga', 'SuBLime', 'Kadokawa',
  'Hakusensha', 'Futabasha', 'Akita Shoten', 'One Peace', 'Kaiten', 'Titan Manga', 'J-Novel'];

const bo = (method, path, body) => this.helpers.httpRequest({
  method, url: `${$env.BOOKORBIT_URL}/api/v1/${path}`, body, json: true,
  headers: { 'x-api-key': $env.BOOKORBIT_API_KEY } });
const notify = (title, lines, priority) => this.helpers.httpRequest({
  method: 'POST', url: `${$env.GOTIFY_URL}/message`, json: true,
  headers: { Authorization: `Bearer ${$env.GOTIFY_MEDIA_TOKEN}` },
  body: { title, message: lines.join('\n'), priority },
});
const status = (e) => Number(e.httpCode || e.statusCode || e.status || (e.response && e.response.status)
  || (/status code (\d{3})/.exec(String(e.message || '')) || [])[1] || 0);
const message = (e) => {
  const b = (e.response && e.response.body) || e.description || e.message;
  return typeof b === 'string' ? b : JSON.stringify(b);
};

// The status and body of a call, without throwing on 4xx/5xx. n8n 3.x's
// request error no longer carries the response body, so a 400 "No books
// matched the selection" (nothing to move) could not be told apart from a
// real error, and every quiet run failed.
const boRaw = async (method, path, body) => {
  const r = await this.helpers.httpRequest({
    method, url: `${$env.BOOKORBIT_URL}/api/v1/${path}`, body, json: true,
    headers: { 'x-api-key': $env.BOOKORBIT_API_KEY },
    returnFullResponse: true, ignoreHttpStatusErrors: true });
  const text = typeof r.body === 'string' ? r.body : JSON.stringify(r.body || '');
  return { code: Number(r.statusCode || 0), body: r.body, text };
};

const libs = await bo('GET', 'libraries');
const list = Array.isArray(libs) ? libs : (libs.items || libs.data || []);
const lib = (name) => {
  // Case-insensitive: a library renamed only in case ("books" -> "Books") still matches.
  const l = list.find((x) => String(x.name).toLowerCase() === name.toLowerCase());
  if (!l) throw new Error(`BookOrbit library "${name}" not found`);
  const folder = (l.folders || [])[0];
  if (!folder || !folder.id) throw new Error(`BookOrbit library "${name}" has no folder`);
  return { id: l.id, folderId: folder.id, name };
};
const books = lib(BOOKS), comics = lib(COMICS), manga = lib(MANGA_LIB);

const looksManga = { type: 'group', join: 'OR', rules: [
  { type: 'rule', field: 'genre', operator: 'includesAny', value: MANGA },
  { type: 'rule', field: 'tag', operator: 'includesAny', value: MANGA },
  { type: 'rule', field: 'language', operator: 'includesAny', value: JAPANESE },
  ...PUBLISHERS.map((p) => ({ type: 'rule', field: 'publisher', operator: 'contains', value: p })),
] };
const comicOnly = { type: 'group', join: 'AND', rules: [
  { type: 'rule', field: 'format', operator: 'includesAny', value: COMIC_FORMATS },
  { type: 'rule', field: 'format', operator: 'excludesAll', value: EBOOK_FORMATS },
] };
const STEPS = [
  { from: books, to: manga, filter: { type: 'group', join: 'AND', rules: [comicOnly, looksManga] } },
  { from: books, to: comics, filter: comicOnly },
  { from: comics, to: manga, filter: looksManga },
];

const state = $getWorkflowStaticData('global');
const moved = [], held = [], failed = [], waiting = [];
for (const step of STEPS) {
  const label = `${step.from.name} -> ${step.to.name}`;
  const target = { targetLibraryId: step.to.id, targetFolderId: step.to.folderId };
  const pv = await boRaw('POST', 'books/move/preview',
    { selection: { query: { libraryId: step.from.id, filter: step.filter } }, ...target });
  // 400 "No books matched the selection": nothing to do for this step.
  if (pv.code === 400 && /no books matched/i.test(pv.text)) continue;
  // 409: a scan or another move is running in the library. Try next time.
  if (pv.code === 409) { waiting.push(`${label}: ${pv.text.slice(0, 200)}`); continue; }
  if (pv.code < 200 || pv.code >= 300) throw new Error(`Move preview ${label}: HTTP ${pv.code} ${pv.text.slice(0, 300)}`);
  const plan = pv.body || {};
  for (const b of [...(plan.collisions || []), ...(plan.ineligible || [])]) {
    held.push(`${label}: ${b.title || `book ${b.bookId}`} (${b.reason || 'same file name already there'})`);
  }
  const ready = plan.ready || [];
  if (!ready.length) continue;
  // The move answers with server-sent events; the last one is the summary
  // ({ done: true, succeeded, failed, ... }).
  const mv = await this.helpers.httpRequest({
    method: 'POST', url: `${$env.BOOKORBIT_URL}/api/v1/books/move`, json: false,
    headers: { 'x-api-key': $env.BOOKORBIT_API_KEY, 'content-type': 'application/json' },
    body: JSON.stringify({ selection: { bookIds: ready.map((b) => b.bookId) }, ...target,
      collisionPolicy: 'skip' }),
    returnFullResponse: true, ignoreHttpStatusErrors: true,
  });
  if (Number(mv.statusCode) === 409) { waiting.push(`${label}: ${String(mv.body).slice(0, 200)}`); continue; }
  if (Number(mv.statusCode) < 200 || Number(mv.statusCode) >= 300) throw new Error(`Move ${label}: HTTP ${mv.statusCode} ${String(mv.body).slice(0, 300)}`);
  const text = mv.body;
  const events = String(text).split('\n').filter((l) => l.startsWith('data: '))
    .map((l) => { try { return JSON.parse(l.slice(6)); } catch { return {}; } });
  const done = events.reverse().find((ev) => ev.done) || {};
  const titles = ready.map((b) => b.title || `book ${b.bookId}`);
  if (done.failed) failed.push(`${label}: ${done.failed} of ${ready.length} failed (${titles.join(', ')})`);
  else moved.push(...titles.map((t) => `${t} -> ${step.to.name}`));
}

if (moved.length) await notify(`Sorted ${moved.length} comic${moved.length === 1 ? '' : 's'}`, moved, 2);
if (failed.length) await notify('Comic sort failed', [...failed, 'Look at BookOrbit Jobs.'], 8);
// Tell the admins about held books once, not every 15 minutes.
const heldKey = held.slice().sort().join('|');
if (held.length && state.held !== heldKey) {
  await notify('Comics not moved', [...held, `Move them by hand: ${$env.BOOKORBIT_PUBLIC_URL}`], 5);
}
state.held = heldKey;
return [{ json: { moved, held, failed, waiting } }];
"""


# -------------------------------------------------- books: audiobook chapters
AUDIOBOOK_CHAPTERS_JS = r"""
// --- Books: audiobook chapters (scripts/n8n/build_workflows.py) ---
// BookOrbit reads an audiobook's chapters while it imports the files. When
// a release has several files, it can read them before the last file has
// arrived, and stores a short list (Project Hail Mary: 29 of 30 chapters).
// Every 15 minutes this workflow checks each book that has audio. When the
// stored chapters come from the files (source "embedded", or none stored)
// and differ from the chapters the files carry now, it restores the files'
// chapters with BookOrbit's "Revert to the files" (source "embedded").
// Chapters a person edited ("manual"), a lookup supplied ("provider") or
// that are locked are never touched. A book is checked again only when its
// chapter revision changes (new files, a new import, an edit).
// API key: BookOrbit "n8n: books automations" (library_edit_metadata).
const AUDIO = ['m4b', 'mp3', 'm4a', 'opus', 'ogg', 'flac'];
const FROM_FILES = ['embedded', 'tracks', null, undefined];
const MAX_READS = 20;       // embedded reads per run (each reads every audio file over NFS)

const bo = (method, path, body) => this.helpers.httpRequest({
  method, url: `${$env.BOOKORBIT_URL}/api/v1/${path}`, body, json: true,
  headers: { 'x-api-key': $env.BOOKORBIT_API_KEY } });
const notify = (title, lines, priority) => this.helpers.httpRequest({
  method: 'POST', url: `${$env.GOTIFY_URL}/message`, json: true,
  headers: { Authorization: `Bearer ${$env.GOTIFY_MEDIA_TOKEN}` },
  body: { title, message: lines.join('\n'), priority },
});
const same = (a, b) => a.length === b.length
  && a.every((c, i) => c.title === b[i].title && Number(c.startMs) === Number(b[i].startMs));

const state = $getWorkflowStaticData('global');
state.checked = state.checked || {};   // bookId -> chapter revision last checked

const libs = await bo('GET', 'libraries');
const books = [];
for (const lib of (Array.isArray(libs) ? libs : (libs.items || []))) {
  for (let page = 0; ; page++) {
    const res = await bo('POST', `libraries/${lib.id}/books`, {
      filter: { type: 'group', join: 'AND', rules: [
        { type: 'rule', field: 'format', operator: 'includesAny', value: AUDIO }] },
      sort: [{ field: 'addedAt', dir: 'desc' }], pagination: { page, size: 100 } });
    books.push(...(res.items || []));
    if ((page + 1) * 100 >= (res.total || 0)) break;
  }
}

const fixed = [];
let reads = 0;
for (const book of books) {
  const cur = await bo('GET', `books/${book.id}/chapters`);
  if (state.checked[book.id] === cur.revision) continue;
  if (cur.locked || !FROM_FILES.includes(cur.source)) { state.checked[book.id] = cur.revision; continue; }
  if (reads >= MAX_READS) break;
  reads++;
  const files = ((await bo('GET', `books/${book.id}/chapters/embedded`)).chapters || [])
    .map((c) => ({ title: c.title, startMs: c.startMs }));
  const stored = (cur.chapters || []).map((c) => ({ title: c.title, startMs: c.startMs }));
  if (!files.length || (cur.source === 'embedded' && same(stored, files))) {
    state.checked[book.id] = cur.revision;
    continue;
  }
  const after = await bo('POST', `books/${book.id}/chapters/revert`, { baseRevision: cur.revision });
  state.checked[book.id] = after.revision;
  fixed.push(`${book.title}: ${stored.length} -> ${(after.chapters || []).length} chapters (${after.source})`);
}
// Forget books that no longer have audio.
const ids = new Set(books.map((b) => String(b.id)));
for (const id of Object.keys(state.checked)) if (!ids.has(id)) delete state.checked[id];

if (fixed.length) await notify(`Audiobook chapters fixed (${fixed.length})`, fixed, 2);
return [{ json: { books: books.length, read: reads, fixed } }];
"""


# ----------------------------------------------------- books: find audiobooks
FIND_AUDIOBOOKS_JS = r"""
// --- Books: find audiobooks (scripts/n8n/build_workflows.py) ---
// For each book in BookOrbit's "Books" library that has an e-book but no
// audio, files a BookOrbit audiobook request aimed at that book
// (targetBookId). BookOrbit searches Prowlarr (Usenet and torrent), grabs
// the best release (score 50 or more), downloads it to the NAS and adds
// the audio to the same book, so read, listen and read-along share one
// position. "Books: audiobook chapters" then checks the chapters.
// Order: popular books first, by Goodreads rating count (TIERS), newest
// first inside a tier. Popular books are the most likely to have a good
// audiobook release.
// Before a book is filed, its title is cleaned in BookOrbit (cleanTitle:
// no "01." numbering, "Series 03 -" prefixes, "(2020)" years, edition
// notes or "by Author ... Paperback" tails; an empty title comes from the
// folder name) and the title field is locked, so the search uses a clean
// title. Junk author values ("authors_sort", "Unknown") are left out of the
// request.
// Paced so the indexers and the download queue are not flooded:
//   - at most MAX_ACTIVE requests searching or downloading at one time
//   - at most PER_RUN new requests every 15 minutes, PER_DAY in a day
// A request that found nothing good enough goes back to "approved" with a
// reason (BookOrbit asks an admin to pick a release by hand). It is kept as
// it is, no longer counts as active, and its book is not filed again.
// API key: BookOrbit "n8n: books automations" (library_edit_metadata,
// book_request_access, book_request_auto_approve). The requests belong to
// its owner, admin.
const LIBRARY = 'books';
const AUDIO = ['m4b', 'mp3', 'm4a', 'opus', 'ogg', 'flac'];
const EBOOK = ['epub', 'kepub', 'mobi', 'azw3', 'azw', 'fb2', 'pdf', 'djvu'];
const TIERS = [1000000, 100000, 10000, 1000, null];   // Goodreads ratings; null = all the rest
const MAX_ACTIVE = 3, PER_RUN = 2, PER_DAY = 40;
const TZ = 'America/Toronto';
const ACTIVE = ['pending', 'searching', 'grabbed', 'downloading', 'importing'];
const CLOSED = ['cancelled', 'rejected', 'failed', 'available'];

const bo = (method, path, body) => this.helpers.httpRequest({
  method, url: `${$env.BOOKORBIT_URL}/api/v1/${path}`, body, json: true,
  headers: { 'x-api-key': $env.BOOKORBIT_API_KEY } });
const notify = (title, lines, priority) => this.helpers.httpRequest({
  method: 'POST', url: `${$env.GOTIFY_URL}/message`, json: true,
  headers: { Authorization: `Bearer ${$env.GOTIFY_MEDIA_TOKEN}` },
  body: { title, message: lines.join('\n'), priority },
});
const status = (e) => Number(e.httpCode || e.statusCode || e.status || (e.response && e.response.status)
  || (/status code (\d{3})/.exec(String(e.message || '')) || [])[1] || 0);
const message = (e) => {
  const b = (e.response && e.response.body) || e.description || e.message;
  return typeof b === 'string' ? b : JSON.stringify(b);
};
const esc = (x) => x.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
// A clean title for searching, or null when the title is already clean.
const cleanTitle = (title, folder, authors, series) => {
  let t = (title || '').trim();
  if (!t) t = String(folder || '').split('/').pop() || '';
  const orig = t;
  t = t.replace(/^\[[^\]]*\]\s*[•:\-–]?\s*/, '');
  // "Harry Potter 03 - Harry Potter and the ...": the series name, a number and a dash.
  if (series) t = t.replace(new RegExp(`^${esc(series)}\\s*\\d+(\\.\\d+)?\\s*[-–:]\\s+`, 'i'), '');
  t = t.replace(/^\d{1,3}(\.\d+)?[.)]\s+/, '');
  for (const a of authors || []) {
    const parts = a.split(/\s+/), last = parts[parts.length - 1], first = parts[0];
    t = t.replace(new RegExp(`\\s+by\\s+(${esc(a)}|${esc(last)},\\s*${esc(first)})\\b.*$`, 'i'), '');
  }
  t = t.replace(/\s*\((?:19|20)\d{2}\)\s*$/, '');
  t = t.replace(/\s*\((?:[^()]*\b(?:edition|library|unabridged|abridged|book \d+|a [^()]*romance|novel)\b[^()]*)\)?.*$/i, '');
  t = t.replace(/[\s,;:–-]+$/, '').trim();
  return t && (t !== orig || !title) ? t : null;
};

const today = new Intl.DateTimeFormat('en-CA', { timeZone: TZ, year: 'numeric', month: '2-digit', day: '2-digit' })
  .format(new Date());
const state = $getWorkflowStaticData('global');
if (state.day !== today) {
  if (state.day && state.counts) {
    const c = state.counts;
    await notify('Audiobook finder: yesterday', [
      `Requested: ${c.requested}`, `Added to a book: ${c.available}`,
      `Nothing good enough found (kept for a hand pick): ${c.notFound}`,
      `Titles cleaned: ${c.cleaned || 0}`], 2);
  }
  state.day = today;
  state.counts = { requested: 0, available: 0, notFound: 0, cleaned: 0 };
}
state.counts.cleaned = state.counts.cleaned || 0;
state.seen = state.seen || {};   // request id -> last status seen, for the daily counts

// Our audiobook requests (the key's owner is the requester).
const mine = [];
for (let page = 1; ; page++) {
  const res = await bo('GET', `book-requests?mediaKind=audiobook&limit=100&page=${page}&includeDismissed=true`);
  mine.push(...(res.items || []));
  if (page * 100 >= (res.total || 0)) break;
}
const handBack = (r) => r.status === 'approved' && (r.failureCode || r.statusReason);
for (const r of mine) {
  const now = handBack(r) ? 'not_found' : r.status;
  if (state.seen[r.id] !== now) {
    if (now === 'available') state.counts.available++;
    if (now === 'not_found') state.counts.notFound++;
    state.seen[r.id] = now;
  }
}

const active = mine.filter((r) => ACTIVE.includes(r.status) || (r.status === 'approved' && !handBack(r))).length;
const room = Math.min(MAX_ACTIVE - active, PER_RUN, PER_DAY - state.counts.requested);
if (room <= 0) return [{ json: { active, requested: 0, reason: 'at the limit' } }];

// A book with any request that is not closed (including one that found
// nothing) is skipped: the request stays, the finder moves on.
const busy = new Set(mine.filter((r) => !CLOSED.includes(r.status))
  .map((r) => r.targetBookId || r.matchedBookId).filter(Boolean));

const libs = await bo('GET', 'libraries');
const lib = (Array.isArray(libs) ? libs : (libs.items || []))
  .find((l) => String(l.name).toLowerCase() === LIBRARY.toLowerCase());
if (!lib) throw new Error(`BookOrbit library "${LIBRARY}" not found`);

const base = [
  { type: 'rule', field: 'format', operator: 'includesAny', value: EBOOK },
  { type: 'rule', field: 'format', operator: 'excludesAll', value: AUDIO },
  { type: 'rule', field: 'fileAvailability', operator: 'isPresent' },
];
const filed = [], refused = [];
for (let i = 0; i < TIERS.length && filed.length < room; i++) {
  const rules = [...base];
  if (TIERS[i] !== null) {
    rules.push({ type: 'rule', field: 'communityRatingCount', provider: 'goodreads', operator: 'gte', value: TIERS[i] });
  }
  if (i > 0 && TIERS[i - 1] !== null) {
    rules.push({ type: 'group', join: 'OR', rules: [
      { type: 'rule', field: 'communityRatingCount', provider: 'goodreads', operator: 'lt', value: TIERS[i - 1] },
      { type: 'rule', field: 'communityRatingCount', provider: 'goodreads', operator: 'isEmpty' },
    ] });
  }
  for (let page = 0; filed.length < room; page++) {
    const res = await bo('POST', `libraries/${lib.id}/books`, { filter: { type: 'group', join: 'AND', rules },
      sort: [{ field: 'addedAt', dir: 'desc' }], pagination: { page, size: 50 } });
    const items = res.items || [];
    for (const b of items) {
      if (filed.length >= room) break;
      if (busy.has(b.id)) continue;
      let title = b.title;
      const clean = cleanTitle(b.title, b.folderPath, b.authors, b.seriesName);
      // Junk author values left by imports ("authors_sort", "Unknown") only spoil the search.
      const authors = (b.authors || []).filter((a) => !/^(authors?[_ ]?sort|unknown( author)?)$/i.test(a.trim()));
      if (clean) {
        await bo('PATCH', `books/${b.id}/metadata`, { title: clean });
        await bo('PATCH', `books/${b.id}/metadata-locks`,
          { lockedFields: [...new Set([...(b.lockedFields || []), 'title'])] });
        title = clean;
        state.counts.cleaned++;
      }
      const body = {
        mediaKind: 'audiobook', targetBookId: b.id, title,
        ...(b.subtitle ? { subtitle: b.subtitle } : {}),
        ...(authors.length ? { authors } : {}),
        ...(b.seriesName ? { seriesName: b.seriesName } : {}),
        ...(b.isbn13 ? { isbn13: b.isbn13 } : {}),
        ...(b.publishedYear ? { publishedYear: b.publishedYear } : {}),
        ...(b.language ? { language: b.language } : {}),
        note: 'Filed by n8n "Books: find audiobooks"',
      };
      try {
        await bo('POST', 'book-requests', body);
        filed.push(title);
        busy.add(b.id);
        state.counts.requested++;
      } catch (e) {
        // Refused (the book got audio meanwhile, or a duplicate): skip it.
        if (status(e) >= 400 && status(e) < 500) { refused.push(`${title}: ${message(e).slice(0, 160)}`); busy.add(b.id); continue; }
        throw e;
      }
    }
    if ((page + 1) * 50 >= (res.total || 0) || !items.length) break;
  }
}
return [{ json: { active, requested: filed, refused } }];
"""


# ------------------------------------------------- media: qBittorrent queue order
BOOKS_FIRST_QB_JS = r"""
// --- Media: qBittorrent queue order (scripts/n8n/build_workflows.py) ---
// qBittorrent has no priority per category, and it fills free download
// slots strictly in queue order. Every 5 minutes this keeps the queue in
// three groups, in this order:
//   1. books, audiobooks, comics (BookOrbit's torrents, small)
//   2. any other torrent that has started downloading (bytes received)
//   3. torrents that have not started yet
// so partly downloaded torrents finish before new ones take their slots.
// Inside each group the existing order is kept. It changes nothing when
// the queue is already in that order. SABnzbd gives the book categories
// priority High instead. qBittorrent accepts the pod network without a
// login.
const BOOK_CATEGORIES = ['books', 'audiobooks', 'comics'];
const qb = (path, form) => this.helpers.httpRequest({
  method: form ? 'POST' : 'GET', url: `${$env.QBITTORRENT_URL}/api/v2/${path}`, json: !form,
  ...(form ? { body: form, headers: { 'content-type': 'application/x-www-form-urlencoded' } } : {}),
});
const res = await qb('torrents/info');
const all = Array.isArray(res) ? res : JSON.parse(res);
// Only unfinished torrents have a queue position (priority 1..n).
const queued = all.filter((t) => t.priority > 0 && t.progress < 1).sort((x, y) => x.priority - y.priority);
const group = (t) => BOOK_CATEGORIES.includes(t.category) ? 0 : (t.downloaded > 0 || t.progress > 0) ? 1 : 2;
const inOrder = queued.every((t, i) => i === 0 || group(queued[i - 1]) <= group(t));
const count = [0, 1, 2].map((g) => queued.filter((t) => group(t) === g).length);
if (inOrder) return [{ json: { moved: false, books: count[0], started: count[1], notStarted: count[2] } }];
// "Move to top" keeps the relative order of what it moves: started ones
// first, then the books on top of them.
const hashes = (g) => queued.filter((t) => group(t) === g).map((t) => t.hash).join('|');
if (count[1]) await qb('torrents/topPrio', `hashes=${hashes(1)}`);
if (count[0]) await qb('torrents/topPrio', `hashes=${hashes(0)}`);
return [{ json: { moved: true, books: count[0], started: count[1], notStarted: count[2] } }];
"""


# ------------------------------------------------------ books: file held imports
FILE_HELD_JS = r"""
// --- Books: file held imports (scripts/n8n/build_workflows.py) ---
// BookOrbit checks each finished request download against the request
// (title, author, ISBN, year) before it files it from the Book Dock. Below
// the import-check threshold (70) the import is held: the request waits in
// "needs review" until an admin files or discards it. Every 15 minutes
// this workflow looks at every held request and files it ("File anyway",
// POST /admin/book-requests/<id>/force-file) when all of these are true:
//   - the title matches, and the author does not contradict it
//   - the hold is not an author or edition mismatch
//   - nobody asked to review it first, and BookOrbit has a library for it
// Everything else stays held, with one Gotify push (Media) giving the
// reason. A request "importing" for more than STUCK_HOURS also gets one push.
// API key: BookOrbit "n8n: books automations" (manage_book_requests).
const STUCK_HOURS = 2;
const NO_AUTO = ['author_mismatch', 'edition_mismatch'];

const bo = (method, path, body) => this.helpers.httpRequest({
  method, url: `${$env.BOOKORBIT_URL}/api/v1/${path}`, body, json: true,
  headers: { 'x-api-key': $env.BOOKORBIT_API_KEY } });
const notify = (title, lines, priority) => this.helpers.httpRequest({
  method: 'POST', url: `${$env.GOTIFY_URL}/message`, json: true,
  headers: { Authorization: `Bearer ${$env.GOTIFY_MEDIA_TOKEN}` },
  body: { title, message: lines.join('\n'), priority },
});
const list = async (st) => {
  const out = [];
  for (let page = 1; ; page++) {
    const res = await bo('GET', `admin/book-requests?status=${st}&limit=100&page=${page}`);
    out.push(...(res.items || []));
    if (page * 100 >= (res.total || 0)) break;
  }
  return out;
};
const state = $getWorkflowStaticData('global');
state.told = state.told || {};   // request id -> what we last said about it
const tell = async (r, key, title, lines, priority) => {
  if (state.told[r.id] === key) return;
  state.told[r.id] = key;
  await notify(title, lines, priority);
};
const ui = `${$env.BOOKORBIT_PUBLIC_URL}/requests`;
const filed = [], held = [];

for (const r of await list('needs_review')) {
  const label = `${r.title} (${r.mediaKind}, #${r.id})`;
  const rv = await bo('GET', `admin/book-requests/${r.id}/review`);
  const v = rv.verification;
  const row = (f) => (v && v.rows || []).find((x) => x.field === f) || {};
  let why = null;
  if (!rv.bookDockFileId) why = 'the Book Dock entry is gone';
  else if (!rv.canFile) why = 'the request has no library to file into';
  else if (rv.heldOnRequest) why = 'someone asked to review it first';
  else if (!v) why = 'it was held for a reason other than the import check';
  else if (NO_AUTO.includes(v.reason)) why = `the import check says ${v.reason.replace('_', ' ')}`;
  else if (row('title').verdict !== 'match') why = `the title does not match ("${row('title').imported || '?'}")`;
  else if (row('authors').verdict === 'mismatch') why = `the author does not match ("${row('authors').imported || '?'}")`;
  if (why) {
    held.push(`${label}: ${why}`);
    await tell(r, `held:${why}`, 'Book import needs a look',
      [label, `Kept in "needs review": ${why}.`, `Score ${v ? v.score : '-'} of ${v ? v.threshold : '-'}.`, ui], 5);
    continue;
  }
  await bo('POST', `admin/book-requests/${r.id}/force-file`, {});
  state.told[r.id] = 'filed';
  filed.push(`${label}: score ${v.score}, title match`);
}

for (const r of await list('importing')) {
  const hours = (Date.now() - Date.parse(r.updatedAt || r.createdAt)) / 36e5;
  if (hours < STUCK_HOURS) continue;
  await tell(r, 'stuck', 'Book import stuck',
    [`${r.title} (${r.mediaKind}, #${r.id}) has been importing for ${Math.floor(hours)} hours.`,
     'Look at the Book Dock and at BookOrbit Jobs.', ui], 5);
}

if (filed.length) await notify(`Filed ${filed.length} held import${filed.length === 1 ? '' : 's'}`, filed, 2);
return [{ json: { filed, held } }];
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
                  "7c1d3a52-0e8b-4d4f-9a61-5b2f0c9e1a02",
                  [username_field, {"fieldLabel": "Family group name",
                                    "placeholder": "Only for a new family group. Leave empty to use the name above"}]),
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
    ], active=True, error_workflow=False)  # n8n 3.x runs only published error workflows
    tickets = workflow("nfNotifyTicket01", "Notify: Help Desk ticket updates", [
        webhook("helpdesk-ticket-update", "7c1d3a52-0e8b-4d4f-9a61-5b2f0c9e1a05"),
        code("Notify the requester", TICKET_NOTIFY, 220),
    ])
    requests = workflow("nfNotifySeerr001", "Notify: Seerr request updates", [
        webhook("seerr-request-update", "7c1d3a52-0e8b-4d4f-9a61-5b2f0c9e1a06"),
        code("Notify the requester", SEERR_NOTIFY, 220),
    ])
    imports = workflow("nfFixImports0001", "Media: fix blocked imports", [
        {"id": "every-15-minutes", "name": "Every 15 minutes", "type": "n8n-nodes-base.scheduleTrigger",
         "typeVersion": 1.2, "position": [0, 0],
         "parameters": {"rule": {"interval": [{"field": "minutes", "minutesInterval": 15}]}}},
        {**code("Check and import", IMPORT_FIX_JS, 220),
         "parameters": {"jsCode": IMPORT_FIX_JS.strip() + "\n"}},
    ])
    approve_trigger = {**webhook("seerr-request-pending", "7c1d3a52-0e8b-4d4f-9a61-5b2f0c9e1a20"),
                       "id": "request-pending", "name": "Request pending"}
    approve = workflow("nfSeerrApprove01", "Media: route and approve requests", [
        approve_trigger,
        {"id": "every-15-minutes", "name": "Every 15 minutes", "type": "n8n-nodes-base.scheduleTrigger",
         "typeVersion": 1.2, "position": [0, 200],
         "parameters": {"rule": {"interval": [{"field": "minutes", "minutesInterval": 15}]}}},
        code("Route and approve", REQUEST_APPROVE_JS, 220, 100),
    ])
    # Both triggers feed the same node.
    approve["connections"] = {
        "Request pending": {"main": [[{"node": "Route and approve", "type": "main", "index": 0}]]},
        "Every 15 minutes": {"main": [[{"node": "Route and approve", "type": "main", "index": 0}]]},
    }
    leaving = workflow("nfLeavingSoon001", "Media: Leaving Soon cleanup", [
        {"id": "every-15-minutes", "name": "Every 15 minutes", "type": "n8n-nodes-base.scheduleTrigger",
         "typeVersion": 1.2, "position": [0, 0],
         "parameters": {"rule": {"interval": [{"field": "minutes", "minutesInterval": 15}]}}},
        code("Clean up", LEAVING_SOON_JS, 220),
    ])
    comics = workflow("nfBooksManga0001", "Books: sort comics and manga", [
        {"id": "every-15-minutes", "name": "Every 15 minutes", "type": "n8n-nodes-base.scheduleTrigger",
         "typeVersion": 1.2, "position": [0, 0],
         "parameters": {"rule": {"interval": [{"field": "minutes", "minutesInterval": 15}]}}},
        {**code("Sort", SORT_COMICS_JS, 220),
         "parameters": {"jsCode": SORT_COMICS_JS.strip() + "\n"}},
    ])
    chapters = workflow("nfBooksChapters1", "Books: audiobook chapters", [
        {"id": "every-15-minutes", "name": "Every 15 minutes", "type": "n8n-nodes-base.scheduleTrigger",
         "typeVersion": 1.2, "position": [0, 0],
         "parameters": {"rule": {"interval": [{"field": "minutes", "minutesInterval": 15}]}}},
        {**code("Check chapters", AUDIOBOOK_CHAPTERS_JS, 220),
         "parameters": {"jsCode": AUDIOBOOK_CHAPTERS_JS.strip() + "\n"}},
    ])
    finder = workflow("nfBooksAudio0001", "Books: find audiobooks", [
        {"id": "every-15-minutes", "name": "Every 15 minutes", "type": "n8n-nodes-base.scheduleTrigger",
         "typeVersion": 1.2, "position": [0, 0],
         "parameters": {"rule": {"interval": [{"field": "minutes", "minutesInterval": 15}]}}},
        {**code("Find audiobooks", FIND_AUDIOBOOKS_JS, 220),
         "parameters": {"jsCode": FIND_AUDIOBOOKS_JS.strip() + "\n"}},
    ])
    books_first = workflow("nfQbBooksFirst01", "Media: qBittorrent queue order", [
        {"id": "every-5-minutes", "name": "Every 5 minutes", "type": "n8n-nodes-base.scheduleTrigger",
         "typeVersion": 1.2, "position": [0, 0],
         "parameters": {"rule": {"interval": [{"field": "minutes", "minutesInterval": 5}]}}},
        {**code("Order the queue", BOOKS_FIRST_QB_JS, 220),
         "parameters": {"jsCode": BOOKS_FIRST_QB_JS.strip() + "\n"}},
    ])
    held_imports = workflow("nfBooksHeldImp01", "Books: file held imports", [
        {"id": "every-15-minutes", "name": "Every 15 minutes", "type": "n8n-nodes-base.scheduleTrigger",
         "typeVersion": 1.2, "position": [0, 0],
         "parameters": {"rule": {"interval": [{"field": "minutes", "minutesInterval": 15}]}}},
        {**code("File held imports", FILE_HELD_JS, 220),
         "parameters": {"jsCode": FILE_HELD_JS.strip() + "\n"}},
    ])
    games = workflow("nfGamesApprove01", "Games: approve shop requests", [
        {"id": "every-15-minutes", "name": "Every 15 minutes", "type": "n8n-nodes-base.scheduleTrigger",
         "typeVersion": 1.2, "position": [0, 0],
         "parameters": {"rule": {"interval": [{"field": "minutes", "minutesInterval": 15}]}}},
        code("Approve requests", AEROFOIL_JS + GAMES_APPROVE_JS, 220),
    ])
    newer = {}
    for fname, wid, name, path, n, check, do in [
        ("helpdesk-app-access.json", "nfAppAccess00001", "Helpdesk: Access to an app",
         "helpdesk-app-access", 7, AEROFOIL_JS + APP_CHECK, AEROFOIL_JS + APP_DO),
        ("helpdesk-sign-in-help.json", "nfSignInHelp0001", "Helpdesk: Sign-in help",
         "helpdesk-sign-in-help", 9, SIGNIN_CHECK, SIGNIN_DO),
        ("helpdesk-account-change.json", "nfAccountChange1", "Helpdesk: Change or close an account",
         "helpdesk-account-change", 11, ACCOUNT_CHECK, ACCOUNT_DO),
    ]:
        newer[fname] = workflow(wid, name, [
            webhook(path, f"7c1d3a52-0e8b-4d4f-9a61-5b2f0c9e1a{n:02d}"),
            code("Check the request", check, 220),
            code("Ask an admin", "return await askAdmin($input.first().json);", 440),
            wait_form("=Approve: {{ $json.title }}?", REQUEST_DESCRIPTION,
                      f"7c1d3a52-0e8b-4d4f-9a61-5b2f0c9e1a{n + 1:02d}"),
            code("Carry out", do, 880),
        ])
    for fname, wf in [*newer.items(),
                      ("notify-ticket-updates.json", tickets),
                      ("notify-seerr-requests.json", requests),
                      ("media-fix-blocked-imports.json", imports),
                      ("media-route-and-approve-requests.json", approve),
                      ("media-leaving-soon-cleanup.json", leaving),
                      ("books-sort-comics.json", comics),
                      ("books-audiobook-chapters.json", chapters),
                      ("books-find-audiobooks.json", finder),
                      ("media-qbittorrent-queue-order.json", books_first),
                      ("books-file-held-imports.json", held_imports),
                      ("games-approve-shop-requests.json", games),
                      ("helpdesk-invite-user.json", invite),
                      ("helpdesk-family-group.json", family),
                      ("alert-workflow-failed.json", alert)]:
        (OUT / fname).write_text(json.dumps(wf, indent=2, ensure_ascii=False) + "\n")
        print("wrote", OUT / fname)


if __name__ == "__main__":
    main()
