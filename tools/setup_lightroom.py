#!/usr/bin/env python3
"""Create your light-room agent project (week 3).  Usage: setup_lightroom.py --out ~/agent-lab/lightroom

Copies the starter agent (agent.py, prompt.md, tools.json) into a new folder.
The room itself (lightroom.py) and the checker stay in ~/agent-tutorial/tools/,
outside your project, so neither you nor an agent edits them by accident.
"""
import argparse
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out).expanduser()
    if out.exists():
        sys.exit(f"error: {out} already exists / すでに存在します")
    shutil.copytree(HERE / "lightroom_starter", out, ignore=shutil.ignore_patterns("__pycache__"))
    (out / ".gitignore").write_text("runs/\n__pycache__/\ntranscript.jsonl\n*.key\n.env\n")
    print(f"created {out}: " + ", ".join(sorted(p.name for p in out.iterdir())))


if __name__ == "__main__":
    main()
