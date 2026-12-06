---
name: media-cleanup-analysis
description: Find Nikflix media that nobody watches (never played, not played for months, requested but never played, large 4K files) from Tracearr sessions, Jellyfin played history, Radarr/Sonarr and Seerr, and present the candidates with sizes as a CSV and an optional phone-friendly page. Use when the user asks what media can be cleaned up, deleted or downsized, what is unwatched, or how much space unwatched titles use. Read-only - it never deletes or unmonitors anything.
---

# Media cleanup analysis

Answers "what can we clean up?" for the Nikflix library. Everything is
read-only. Deleting, unmonitoring or downsizing is a separate step that
the user must ask for (preferably through Maintainerr "Leaving soon"
rules, see the end).

## Run it

From the repository root, on the admin Mac:

```bash
export KUBECONFIG=development/talos/kubeconfig
python3 -I scripts/media/cleanup_analysis.py --out "$SCRATCH/media-cleanup"
```

- Use the session scratchpad (or another folder outside the repository)
  for `--out`. **Never write the output into the repository or commit
  it**: the CSV names users (requesters), and the repository is public.
- Options: `--stale-days` (default 180), `--request-days` (60),
  `--min-play-minutes` (10), `--big-gb` (30). Use the user's numbers if
  they give any.
- It takes about a minute and prints `summary.json`. It writes
  `candidates.csv` (one row per title and category) beside it.

The user allowed (2026-12-06) using the Jellyfin API token that Tracearr
stores; the script reads it from Tracearr's `servers` table and keeps it in
memory only. Do not print it or write it to a file.

## What the data means

| Source | What it gives | Limits |
|---|---|---|
| Tracearr sessions | Every playback since Tracearr started (2026-08-23) | Short history |
| Jellyfin played marks | Last played date per user, per movie and episode | Real history from January 2026. Dates in December 2025 come from a bulk import of watched status: they mean "watched some time before 2026" |
| Tracearr `first_seen_at` | When Tracearr first saw an item (first full scan 2026-10-01) | The only reliable "on the server since" date |
| Radarr / Sonarr | Series status (ended, continuing), monitored | Their `added` dates are useless: the instances were rebuilt in December 2026 |
| Seerr | Requester and request date | - |

Do **not** use Jellyfin's `DateCreated` or Tracearr's `created_at` as a
"date added": they are the file dates, which Radarr and Sonarr set to the
release date. Real download dates may still be in the legacy Sonarr and
Radarr databases on the old arrs VM (`192.168.50.120`, apps stopped); ask
the user for access if they want them.

Categories in the CSV (a title can be in more than one):

- **Never played**: no Jellyfin played mark and no Tracearr session, and
  on the server since Tracearr's first scan.
- **Last played over N days ago**.
- **Requested, never played**: requested in Seerr at least 60 days ago.
- **Large movie, 0-1 plays**: candidates to downsize to 1080p rather than
  delete.

Titles first seen more than a week after Tracearr's first scan are
"too new to judge" and are left out of the lists.

## Present the result

1. Lead with the finding: library size, TB never played, TB stale, TB
   played recently. Then a short table of the categories, and the largest
   titles of each (top 5-10, with size, status, last play, requester).
2. State the limits above in one or two lines (history length, the
   December 2025 import, too-new titles).
3. Give the CSV's full path.
4. If the user wants to see it on a phone or share it, publish a private
   artifact page: copy `page.html` from this skill's folder next to the
   output's `candidates.csv` and `summary.json`, then publish that
   `page.html` with `files` mapping `candidates.csv` and `summary.json`.
   Follow the Artifact tool's quickstart first. The page fills its
   figures from `summary.json`, so it needs no edits.

## Suggest next steps (do not do them unasked)

Safest first:

1. Unmonitor continuing series that nobody watches, so they stop
   downloading (Sonarr). Deletes nothing.
2. Move large, rarely played 4K movies to a 1080p profile (Profilarr /
   Radarr) instead of deleting them.
3. For deletion, set up Maintainerr rules (Maintainerr uses Jellyfin's own
   play data) with a "Leaving soon" collection in Jellyfin for about 30
   days before it deletes through Radarr and Sonarr.
4. Ask the requester before removing a requested title.

Related: `docs/services/media-stack.md` (Maintainerr, Tracearr),
`docs/services/inactive-accounts.md`.
