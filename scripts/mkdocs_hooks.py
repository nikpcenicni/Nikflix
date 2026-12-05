"""MkDocs hook: fill {{ stack.<key> }} placeholders from docs/explore/stack.json.

scripts/gen_stack.py writes the file (its "summary" block) before every
docs build. Keys: proxmox_nodes, talos_vms, apps, vlans. A page that uses
an unknown key, or a build without the file, fails, so a wrong number is
never published.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

PLACEHOLDER = re.compile(r"\{\{\s*stack\.(\w+)\s*\}\}")
_summary: dict | None = None


def on_config(config):
    global _summary
    path = Path(config["docs_dir"]) / "explore" / "stack.json"
    if not path.exists():
        raise SystemExit(f"{path} is missing: run `python scripts/gen_stack.py` first")
    _summary = json.loads(path.read_text(encoding="utf-8"))["summary"]
    return config


def on_page_markdown(markdown, page, config, files):
    def fill(m):
        key = m.group(1)
        if key not in _summary:
            raise SystemExit(f"{page.file.src_path}: unknown placeholder stack.{key}")
        return str(_summary[key])

    return PLACEHOLDER.sub(fill, markdown)
