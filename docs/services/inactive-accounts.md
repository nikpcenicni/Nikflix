# Inactive accounts (planned)

<p class="lead">The plan for accounts that nobody uses: a reminder after
180 days, a deletion notice 30 days later, and deletion after an admin
approves it. Not built yet. Go-live: end of Q1 2027. For admins.</p>

!!! note "Status"
    Planned. Agreed on 2026-12-06. Nothing runs yet, and no user has
    been told about this rule. Build it in dry-run mode first (see
    [Build plan](#build-plan)).

## Rule

An account is **inactive** when nobody has used it for 180 days.

| Day of no use | What happens | Email |
|---|---|---|
| 180 | Reminder | *We have not seen you* - what is on Nikflix, how to sign in. No deadline |
| 210 | Deletion notice | *Sign in within 30 days to keep your account*, with the date (the listmonk draft *Inactive users: we miss you*) |
| 240 | An admin approves or refuses the deletion | - |
| After approval | The account is deleted. History is kept, anonymized | - |

Any use of the account at any time stops the countdown and clears the
stage. Nothing more is sent.

## What counts as use

The latest of these dates:

| Source | Why |
|---|---|
| authentik last sign-in | Web apps, and Jellyfin sign-ins (they go through the LDAP outpost and count as authentik logins) |
| Jellyfin last activity | The Jellyfin apps stay signed in for months, so people who watch every day may not sign in again |
| BookOrbit last reading session | People who only read |
| Account creation date | The start for an account that was never used |

authentik sign-in dates start again from the user migration
(2026-12-05). That is one reason the go-live is at the end of Q1 2027.

## Who is never touched

- Admins (superusers and members of `... Admins` groups) and service
  accounts.
- Members of a new authentik group **Keep account** (for example people
  who are away for a long time).
- Invited accounts that were never set up: their invitation expires on
  its own.

## Family groups

When the inactive account is a **family contact**
([Family groups](help-desk-requests.md#family-groups)), the other
members of that family group are told too, at the deletion notice (day
210). Any member can then, on the Help Desk:

- **take over as family contact**; and
- choose to **keep** the inactive account (this resets its countdown) or
  **delete** it now.

An admin approves each choice, the same as the other Help Desk requests.
If nobody answers, the deletion goes to the admin at day 240 as usual,
and the admin picks a new contact for the family.

## Deletion

At day 240 the job opens an approval in n8n (the same approval flow as
the Help Desk requests, in the admins' Gotify *Lab alerts*). Nothing is
deleted without an admin's approval. On approval, n8n:

1. Deletes the authentik user (the listmonk and Help Desk syncs then
   remove the person from their lists on their next run).
2. Deletes the Jellyfin user and the BookOrbit user.
3. **Anonymizes** what stays, instead of deleting it:
    - Seerr: the requests stay, moved to a placeholder user
      *Former user*.
    - Tracearr and Rewind: the watch history stays, under an anonymous
      name.
    - Help Desk: the tickets stay; the contact is renamed *Former user*.
4. Writes a record (who, when, approved by) to the admins' log.

## Safety

- **Dry run first:** the job only reports what it would do (Gotify *Lab
  alerts*, daily summary) until an admin turns sending on.
- **Limits:** at most a few emails and approvals each run; a switch in
  git turns the job off.
- **Daily summary** to admins: who was reminded, who was notified, who is
  waiting for approval.

## How it will run

| Part | Where |
|---|---|
| Daily job | CronJob in the cluster, in git (like `listmonk-sync` and `helpdesk-directory-sync`) |
| Read activity | authentik (read-only token), Jellyfin API, BookOrbit database |
| Stage per account | authentik user attributes: stage, reminder date, notice date. Visible and editable in the authentik admin UI |
| Emails | listmonk transactional emails, one per person, from two templates (the reminder and the deletion notice; the notice gets the person's own deadline) |
| Family messages | Gotify (to members who set it up) and email |
| Approval and deletion | n8n workflow, with its own least-privilege authentik token |

## Build plan

| Step | When |
|---|---|
| 1. Job in dry-run mode: activity from all sources, daily report only | Q1 2027 |
| 2. Email templates in listmonk; family-member notice; Help Desk request *Family contact or inactive account* | Q1 2027 |
| 3. n8n approval, deletion and anonymization (test on a test account) | Q1 2027 |
| 4. Tell users about the rule (Help Desk article, and a line in the next announcement) | Before go-live |
| 5. Go live: sending on | End of Q1 2027 |

Tell users before go-live: deleting accounts after a rule they never
heard of is not fair.
