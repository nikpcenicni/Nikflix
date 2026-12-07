"""Publish the Help Desk knowledge base from Git.

Source of truth: the Forgejo repository nikflix/helpdesk-articles
(https://git.lab.pcenicni.dev/nikflix/helpdesk-articles). Runs every 5
minutes (cronjob.yaml) with Frappe's own Python, inside the Helpdesk image,
against the Helpdesk site - the same way as helpdesk-directory-sync.

Repository layout:

  categories.yaml        the categories, in the order the knowledge base
                         home shows them (pinned_order 1, 2, ...):
                           - folder: getting-started
                             id: rjr5lgrf8n          # HD Article Category name
                             name: Getting started
                             description: Your account, passwords, ...
  <folder>/<slug>.md     one article. Front matter, then Markdown:
                           ---
                           id: rjshjf8trd            # HD Article name; optional,
                                                     # defaults to <slug> without
                                                     # its hyphens. No hyphens:
                                                     # the portal reads the id
                                                     # from /help/articles/
                                                     # <id>-<title slug> up to
                                                     # the first hyphen
                           title: Changing or resetting your password
                           weight: 20                # highest first
                           status: Published         # or Draft
                           visibility: Customers     # signed-in users (default);
                                                     # Public, or Private (agents)
                           ---

What a run does:
  - checks the whole repository first; any error (unknown folder, missing
    title, repeated id, ...) stops the run before anything is written
  - creates or updates each category and article that differs from Git;
    a new one gets the id from Git as its name, so links
    (/help/articles/<id>) are known before it is published
  - archives (status Archived, never deletes) every article that is not
    in Git, except those in the category General (Frappe's sample)
Edits made in the agent desk are overwritten on the next run.

Markdown: CommonMark plus tables (markdown-it-py). Raw HTML is not
allowed. Links open as written; to link to another article use
/help/articles/<id>.

Environment: KB_REPO_URL, KB_REPO_BRANCH (default main), FORGEJO_TOKEN
(read-only), FRAPPE_SITE, DRY_RUN=1 to only print what would change.
"""

import os
import re
import subprocess
import sys
import tempfile

import yaml
from bs4 import BeautifulSoup
from markdown_it import MarkdownIt

BENCH = "/home/frappe/frappe-bench"
KEEP_CATEGORIES = {"General"}  # by category_name: never archived from here
STATUSES = {"Published", "Draft"}
VISIBILITIES = {"Public", "Customers", "Private"}
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,62}$")
# Article ids: no hyphens. The portal's article URL is /help/articles/
# <id>-<title slug>, and helpdesk.api.knowledge_base._get_article_name keeps
# only the part before the first hyphen, so an id with a hyphen never opens.
ARTICLE_ID_RE = re.compile(r"^[a-z0-9]{2,63}$")

_md = MarkdownIt("commonmark", {"html": False}).enable("table")


def render(markdown_text):
    """Markdown to the HTML stored in HD Article.content."""
    html = _md.render(markdown_text)
    soup = BeautifulSoup(html, "html.parser")
    # The desk editor stores list items without <p>: <li>text</li>, and
    # <li>text<table>...</table> more text</li>. Markdown "loose" lists give
    # <li><p>text</p>...; unwrap those paragraphs, keeping a line break
    # between blocks.
    for li in soup.find_all("li"):
        for para in [k for k in li.children if getattr(k, "name", None) == "p"]:
            if para.next_sibling is not None:
                para.insert_after("\n")
            para.unwrap()
    # Code blocks are stored as <pre>text</pre>, without <code>.
    for pre in soup.find_all("pre"):
        if len(pre.contents) == 1 and getattr(pre.contents[0], "name", None) == "code":
            pre.contents[0].unwrap()
    # Same as the desk editor: every link gets rel="noopener noreferrer".
    for a in soup.find_all("a", href=True):
        a["rel"] = "noopener noreferrer"
    return str(soup).strip()


def normalize(html):
    """Comparable form of article HTML: parsed and re-serialised, attributes
    sorted, whitespace between tags removed. Two contents that look the same
    to a reader compare equal, so unchanged articles are not rewritten."""
    soup = BeautifulSoup(html or "", "html.parser")
    for tag in soup.find_all(True):
        tag.attrs = {k: (" ".join(v) if isinstance(v, list) else v) for k, v in sorted(tag.attrs.items())}
    text = str(soup)
    # Whitespace next to a block tag does not show.
    text = re.sub(r"\s*(</?(?:p|li|ul|ol|table|thead|tbody|tr|th|td|h[1-6]|pre|blockquote|hr|br)\b[^>]*>)\s*", r"\1", text)
    text = re.sub(r"\s+", " ", text).strip()
    # Code blocks keep their exact whitespace, so an indentation-only edit
    # still counts as a change.
    return text + "".join("\0" + pre.get_text() for pre in soup.find_all("pre"))


def split_front_matter(text, path):
    if not text.startswith("---\n"):
        raise ValueError(f"{path}: must start with front matter (---)")
    end = text.find("\n---\n", 4)
    if end < 0:
        raise ValueError(f"{path}: front matter has no closing ---")
    meta = yaml.safe_load(text[4:end]) or {}
    if not isinstance(meta, dict):
        raise ValueError(f"{path}: front matter is not a mapping")
    return meta, text[end + 5 :]


def load_repo(root):
    """Read and check the whole repository. Returns (categories, articles)."""
    errors = []
    with open(os.path.join(root, "categories.yaml"), encoding="utf-8") as f:
        cats = yaml.safe_load(f) or []
    categories, by_folder = [], {}
    for i, c in enumerate(cats, start=1):
        missing = [k for k in ("folder", "id", "name") if not c.get(k)]
        if missing:
            errors.append(f"categories.yaml entry {i}: missing {', '.join(missing)}")
            continue
        cat = {
            "folder": str(c["folder"]),
            "id": str(c["id"]),
            "name": str(c["name"]),
            "description": str(c.get("description") or ""),
            "pinned_order": i,
        }
        if cat["folder"] in by_folder:
            errors.append(f"categories.yaml: folder {cat['folder']} is listed twice")
        by_folder[cat["folder"]] = cat
        categories.append(cat)

    articles, seen = [], {}
    for folder in sorted(os.listdir(root)):
        full = os.path.join(root, folder)
        if folder.startswith(".") or not os.path.isdir(full):
            continue
        md_files = sorted(n for n in os.listdir(full) if n.endswith(".md"))
        if folder not in by_folder:
            if md_files:
                errors.append(f"{folder}/: not in categories.yaml")
            continue
        for name in md_files:
            path = f"{folder}/{name}"
            try:
                with open(os.path.join(full, name), encoding="utf-8") as f:
                    meta, body = split_front_matter(f.read(), path)
            except (ValueError, yaml.YAMLError) as e:
                errors.append(str(e))
                continue
            art_id = str(meta.get("id") or name[:-3].replace("-", ""))
            status = str(meta.get("status") or "Published")
            visibility = str(meta.get("visibility") or "Customers")
            if not meta.get("title"):
                errors.append(f"{path}: no title")
            if not ARTICLE_ID_RE.match(art_id):
                errors.append(f"{path}: id {art_id!r} must be lowercase letters and digits only (no -)")
            if status not in STATUSES:
                errors.append(f"{path}: status must be one of {sorted(STATUSES)}")
            if visibility not in VISIBILITIES:
                errors.append(f"{path}: visibility must be one of {sorted(VISIBILITIES)}")
            try:
                weight = int(meta.get("weight") or 0)
            except (TypeError, ValueError):
                errors.append(f"{path}: weight must be a whole number")
                weight = 0
            if art_id in seen:
                errors.append(f"{path}: id {art_id} is also used by {seen[art_id]}")
            seen[art_id] = path
            articles.append(
                {
                    "path": path,
                    "id": art_id,
                    "title": str(meta.get("title") or ""),
                    "category": by_folder[folder]["id"],
                    "weight": weight,
                    "status": status,
                    "visibility": visibility,
                    "content": render(body),
                }
            )
    if errors:
        raise SystemExit("Repository has errors, nothing was changed:\n  " + "\n  ".join(errors))
    return categories, articles


def clone(dest):
    url = os.environ["KB_REPO_URL"]
    branch = os.environ.get("KB_REPO_BRANCH", "main")
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", HOME=dest)
    # The token goes in a header from the environment, never in the URL or
    # the process arguments.
    env.update(
        {
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "http.extraHeader",
            "GIT_CONFIG_VALUE_0": f"Authorization: token {os.environ['FORGEJO_TOKEN']}",
        }
    )
    repo = os.path.join(dest, "repo")
    subprocess.run(
        ["git", "clone", "--quiet", "--depth", "1", "--branch", branch, url, repo],
        env=env,
        check=True,
        timeout=120,
    )
    rev = subprocess.run(["git", "-C", repo, "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True)
    return repo, rev.stdout.strip()


def sync(categories, articles, dry_run):
    import frappe

    changes = []

    def save(doc, what):
        changes.append(what)
        if not dry_run:
            doc.save(ignore_permissions=True)

    for cat in categories:
        fields = {
            "category_name": cat["name"],
            "description": cat["description"],
            "pinned": 1,
            "pinned_order": cat["pinned_order"],
        }
        if frappe.db.exists("HD Article Category", cat["id"]):
            doc = frappe.get_doc("HD Article Category", cat["id"])
            diff = [k for k, v in fields.items() if (doc.get(k) or ("" if isinstance(v, str) else 0)) != v]
            if diff:
                doc.update(fields)
                save(doc, f"category {cat['id']} ({cat['name']}): {', '.join(diff)}")
        else:
            changes.append(f"category {cat['id']} ({cat['name']}): created")
            if not dry_run:
                doc = frappe.get_doc({"doctype": "HD Article Category", **fields})
                doc.insert(ignore_permissions=True, set_name=cat["id"])

    for art in articles:
        fields = {k: art[k] for k in ("title", "category", "weight", "status", "visibility", "content")}
        if frappe.db.exists("HD Article", art["id"]):
            doc = frappe.get_doc("HD Article", art["id"])
            diff = [k for k in ("title", "category", "weight", "status", "visibility") if doc.get(k) != fields[k]]
            if normalize(doc.content) != normalize(fields["content"]):
                diff.append("content")
            if diff:
                doc.update(fields)
                save(doc, f"article {art['id']} ({art['path']}): {', '.join(diff)}")
        else:
            changes.append(f"article {art['id']} ({art['path']}): created")
            if not dry_run:
                doc = frappe.get_doc({"doctype": "HD Article", **fields})
                doc.insert(ignore_permissions=True, set_name=art["id"])

    keep_cats = {
        c.name for c in frappe.get_all("HD Article Category", filters={"category_name": ["in", list(KEEP_CATEGORIES)]})
    }
    in_git = {a["id"] for a in articles}
    for row in frappe.get_all("HD Article", fields=["name", "title", "category", "status"]):
        if row.name in in_git or row.category in keep_cats or row.status == "Archived":
            continue
        doc = frappe.get_doc("HD Article", row.name)
        doc.status = "Archived"
        save(doc, f"article {row.name} ({row.title}): archived - not in Git")
    return changes


def main():
    dry_run = os.environ.get("DRY_RUN") == "1"
    with tempfile.TemporaryDirectory() as tmp:
        repo, rev = clone(tmp)
        categories, articles = load_repo(repo)

    sys.path.insert(0, f"{BENCH}/apps/frappe")
    import frappe

    os.chdir(f"{BENCH}/sites")
    frappe.init(site=os.environ["FRAPPE_SITE"], sites_path=".")
    frappe.connect()
    try:
        frappe.set_user("Administrator")
        changes = sync(categories, articles, dry_run)
        if not dry_run:
            frappe.db.commit()
    finally:
        frappe.destroy()

    mode = "dry run, would change" if dry_run else "changed"
    print(f"helpdesk-articles@{rev}: {len(categories)} categories, {len(articles)} articles; {mode} {len(changes)}")
    for c in changes:
        print(f"  {c}")


if __name__ == "__main__":
    main()
