#!/usr/bin/env python3
"""Find when each skill was last used, from Claude Code session transcripts.
Read-only; standard library only.

A use is a Skill tool call or a /slash-command for the skill. Separately, it
reports the last time any tool call touched the skill's folder (read or run vs
modify), which catches skills run by reading their files directly.

Usage:
  python last_used.py NAME [NAME ...] [--projects-dir DIR]

--projects-dir defaults to ~/.claude/projects. Transcripts older than the
cleanupPeriodDays setting (default 30 days) have been deleted, so "never used"
only covers the period the transcripts cover; the script prints that period.
"""
import argparse
import glob
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

CMD_RE = re.compile(r"<command-name>/?([^<\s]+)</command-name>")
MODIFY_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("names", nargs="+", help="skill folder names to look for")
    ap.add_argument("--projects-dir", default=str(Path.home() / ".claude" / "projects"))
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    names = set(a.names)
    path_re = {n: re.compile(r"skills[\\/]+" + re.escape(n) + r"(?:[\\/]|\b)", re.I) for n in names}
    uses = defaultdict(lambda: {"count": 0, "last": None, "project": None, "how": None})
    touches = {}  # (name, kind) -> (ts, project, tool)
    files = glob.glob(os.path.join(a.projects_dir, "**", "*.jsonl"), recursive=True)
    oldest = newest = None

    def note(raw, ts, proj, how):
        name = raw.split(":")[-1]  # plugin skills appear as plugin:skill
        if name not in names:
            return
        u = uses[name]
        u["count"] += 1
        if u["last"] is None or ts > u["last"]:
            u.update(last=ts, project=proj, how=how)

    for f in files:
        proj = os.path.relpath(f, a.projects_dir).split(os.sep)[0]
        sub = "subagents" in Path(f).parts
        with open(f, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    o = json.loads(line)
                except ValueError:
                    continue
                ts = o.get("timestamp")
                if not ts:
                    continue
                oldest = ts if oldest is None or ts < oldest else oldest
                newest = ts if newest is None or ts > newest else newest
                c = (o.get("message") or {}).get("content")
                blocks = [{"type": "text", "text": c}] if isinstance(c, str) else (c if isinstance(c, list) else [])
                for b in blocks:
                    if not isinstance(b, dict):
                        continue
                    if b.get("type") == "text":
                        for m in CMD_RE.findall(b.get("text") or ""):
                            note(m, ts, proj, "slash command")
                    elif b.get("type") == "tool_use":
                        inp = b.get("input") or {}
                        if b.get("name") == "Skill" and inp.get("skill"):
                            note(inp["skill"], ts, proj, "Skill tool" + (" (subagent)" if sub else ""))
                        s = json.dumps(inp)
                        kind = "modify" if b.get("name") in MODIFY_TOOLS else "read/run"
                        for n, p in path_re.items():
                            if p.search(s):
                                k = (n, kind)
                                if k not in touches or ts > touches[k][0]:
                                    touches[k] = (ts, proj, b.get("name"))

    print(f"Transcripts: {len(files)}  covering {oldest} -> {newest} (UTC)")
    print(f"{'skill':34} {'last use (UTC)':20} {'uses':>4}  how / project")
    for n in sorted(names, key=lambda k: uses[k]["last"] or "", reverse=True):
        u = uses[n]
        if u["last"]:
            print(f"{n:34} {u['last'][:16]:20} {u['count']:>4}  {u['how']} / {u['project']}")
        else:
            print(f"{n:34} {'never':20} {0:>4}")
    print("\nLast tool call touching each skill's folder (includes edits to the skill itself):")
    for (n, kind), (ts, proj, tool) in sorted(touches.items()):
        print(f"  {n:34} {kind:9} {ts[:16]}  {tool} / {proj}")


if __name__ == "__main__":
    main()
