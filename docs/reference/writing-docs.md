# Writing the docs

<p class="lead">Where each kind of documentation goes, and the rules for
each place. Read this before you add or move a page.</p>

## Where content goes

| Content | Place | Audience |
|---|---|---|
| How to use a service: sign in, install an app, request a title, open a ticket | **Help Desk knowledge base** (`help.nikflix.ca`, private) | Household users |
| What runs today, and why | **This site**: *Current stack* | Admins, readers of the repository |
| How a user service is set up, its settings that are not in git, how to rebuild it | **This site**: *Services* | Admins |
| Step-by-step procedures you do more than once | **This site**: *Tutorials* (build, add, upgrade) or *Operations* (recover, maintain) | Admins |
| One-time migrations, after they are finished | **This site**: *Operations > Completed migrations* | Admins |
| Facts to look up: addresses, ports, VLANs, file layout, designs | **This site**: *Reference* | Admins |
| Open work, plans, open decisions | **This site**: *Project* (Roadmap, Future stack, Questions) | Admins |
| How the files in one folder fit together | The folder's `README.md` | People who edit those files |
| Why a value has its setting | A comment next to the value in the YAML file | People who edit that file |

The repository is public. Never put user steps, user names, email
addresses or secrets in it. Name a Help Desk article by its title
(for example *Getting notifications on your phone*). Do not copy its
steps.

## Rules for this site

- Write in ASD-STE100 Simplified Technical English. The
  `ste100-doc-writer` agent in `.claude/agents/` follows the rules.
- Give a page one job. Put a short lead (`<p class="lead">`) at the top
  that says what the page is for.
- Keep one fact in one place, and link to it. For example, the IP plan
  is only in [Networking](networking.md). Other pages link to it.
- When you change something that users see, change the Help Desk
  article on the same day. Then update the
  [knowledge base catalogue](../services/help-desk.md#catalogue).
- When you finish or find work, update the [Roadmap](../roadmap.md).
- When you move a page, add the old path to `redirects` in `mkdocs.yml`,
  so old links still work.
- Do not type counts that change (Applications, VMs, VLANs). Write a
  `{{ stack.<key> }}` placeholder, with the key `apps`, `talos_vms`,
  `proxmox_nodes` or `vlans`. `scripts/mkdocs_hooks.py` fills it from the
  repository at build time.
- Build the site before you push: `python scripts/gen_stack.py`, then
  `mkdocs build --strict`. The pull request check fails on a broken link.

## Rules for folder READMEs

A folder README tells you how to work with the files in that folder. It
does not repeat the site. When a README section explains a design, or
records settings that are not in git, move it to the site and leave a
link.

## Rules for the Help Desk knowledge base

See [Knowledge base](../services/help-desk.md#knowledge-base) on the Help
Desk page.
