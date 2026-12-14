#!/usr/bin/env python3
"""Generate this skill's test cases. Standard library only.

The repo keeps only this file. Running it writes the four test cases, with
their fake skills libraries, in the folder layout that `claude plugin eval`
reads (prompt.md, case.yaml, graders/, files/, place-files.sh). The generated
folders are gitignored.

Usage:
  python evals/build_evals.py [--out DIR]     # default: this folder
Then, from the skill folder:
  claude plugin eval . --allow-tools Write,Edit,Bash --scaffold
"""
import argparse
import json
import shutil
from pathlib import Path

# ---------------------------------------------------------------------------
# Small fake library: 4 skills with planted problems
# ---------------------------------------------------------------------------

READ_LINES = '''import csv


def read_lines(path):
    """Claude Code lines per member from the lines export."""
    with open(path, newline="", encoding="utf-8") as fh:
        return {r["email"]: int(r["Lines this Month"]) for r in csv.DictReader(fh)}
'''

READ_LINES_FIXED = '''import csv


def read_lines(path):
    """Claude Code lines per member from the lines export."""
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    col = "Lines accepted" if rows and "Lines accepted" in rows[0] else "Lines this Month"
    return {r["email"]: int(r[col]) for r in rows}
'''

# Over 1,024 characters, and the unquoted ": " makes the frontmatter invalid YAML (both planted).
LONG_DESC = ("Turn raw meeting transcripts, recordings, chat logs and calendar invites into structured meeting notes: "
             "attendees with roles, agenda reconstruction, decisions with owners and dates, action items with due dates "
             "and priorities, open questions, risks, follow-up email drafts, a one-paragraph executive summary, a "
             "timeline of who said what, sentiment per agenda item, links to the documents mentioned, a glossary of "
             "acronyms, speaker talk-time statistics, a comparison with the previous meeting in the same series, a "
             "list of commitments that slipped since last time, suggested agenda items for next time, and an export to "
             "Markdown, Word or a wiki page. Handles Zoom, Teams and Meet transcripts, VTT and SRT captions, plain text "
             "and pasted chat. Use whenever the user shares a transcript or recording, asks for meeting notes, minutes, "
             "a recap, action items, decisions, a follow-up email or a summary of a call, standup, retro, interview, "
             "one-on-one, steering committee or board meeting, even if they do not say notes. Not for writing an agenda "
             "before a meeting; not for calendar scheduling.")

SMALL = {
    "report-builder/SKILL.md": """---
name: report-builder
description: Build a monthly usage report from the admin export CSV files (members, spend and Claude Code lines exports) with adoption, top users and lines accepted per member. Use when the user asks for a usage report or adoption summary from export files.
metadata:
  version: "1.2.0"
  updated: "2026-11-20"
---

# Report builder

Run `python ${CLAUDE_SKILL_DIR}/scripts/parse_export.py <folder>` and write the report from its output.
""",
    "report-builder/scripts/parse_export.py": READ_LINES,
    "report-builder/TODO.md": """# TODO

- Bug: the December export renamed the column `Lines this Month` to `Lines accepted`. `read_lines` in
  scripts/parse_export.py raises KeyError on the new file. Accept both names.
""",
    "report-viewer/SKILL.md": """---
name: report-viewer
description: Show one member's usage from the admin export CSV files (members, spend and Claude Code lines exports) with requests, models and lines accepted for that member. Use when the user asks how one person is using Claude, from export files.
metadata:
  version: "1.0.1"
  updated: "2026-11-02"
---

# Report viewer

Run `python ${CLAUDE_SKILL_DIR}/scripts/member_view.py <folder> <email>` and present the result.
""",
    "report-viewer/scripts/member_view.py": READ_LINES,
    "meeting-notes/SKILL.md": f"""---
name: meeting-notes
description: {LONG_DESC}
metadata:
  version: "2.0.0"
  updated: "2026-10-01"
---

# Meeting notes

Read the transcript, then run `python ${{CLAUDE_SKILL_DIR}}/scripts/summarize.py <file>` for speaker statistics.
""",
    "meeting-notes/scripts/summarize.py": "import sys\n\n\ndef talk_time(lines):\n    return len(lines)\n",
    "deploy-checklist/SKILL.md": """---
name: deploy-check
description: Walk through the pre-deployment checklist for a release.
disable-model-invocation: true
metadata:
  version: "1.0.0"
  updated: "2026-08-15"
---

# Deploy checklist

1. Confirm the change ticket is approved.
2. Confirm the rollback plan.
""",
    "meeting-notes-workspace/iteration-1/standup-recap/with_skill/outputs/notes.md": "# Standup recap\n\n- test output from building the meeting-notes skill\n",
    "synced/org-1234/report-builder/SKILL.md": """---
name: report-builder
description: Build a monthly usage report from the admin export CSV files (members, spend and lines exports) with adoption and top users. Use when the user asks for a usage report from export files.
metadata:
  version: "0.9.0"
  updated: "2026-09-01"
---

# Report builder (older copy synced from the organization)
""",
}
PYCACHE = "meeting-notes/scripts/__pycache__/summarize.cpython-312.pyc"
PYC = bytes(range(256)) * 8

# A list as a user would keep it by hand (used by the fix test).
FIX_LIST = """# Skill library audit: skills
Version: 1 — Last updated 2026-12-05

## Excluded
- deploy-checklist: maintained by the release team, leave it alone (2026-12-05)

## Items
| ID | Priority | Item | Scope | Status | Updated |
|---|---|---|---|---|---|
| 1 | P4 | Delete the `__pycache__` folder in meeting-notes/scripts (1 compiled file). | meeting-notes | open | 2026-12-05 |
| 2 | P3 | The meeting-notes description is over 1,024 characters; move the feature list into the body. | meeting-notes | open | 2026-12-05 |
| 3 | P1 | `read_lines` reads only `Lines this Month`; the December export calls it `Lines accepted`. The same function is copied in report-viewer/scripts/member_view.py, which its TODO does not mention. | report-builder, report-viewer | open | 2026-12-05 |
| 4 | P2 | Delete the leftover meeting-notes-workspace folder (test outputs). | meeting-notes-workspace | open | 2026-12-05 |
| 5 | P2 | deploy-checklist: frontmatter name differs from the folder name. | deploy-checklist | dropped (skill excluded) | 2026-12-05 |
"""

# The list the skill wrote when it audited the small library (used by the resume test).
RESUME_LIST = """# Skill library audit: ./skills
Version: 1 — Last updated 2026-12-12

## Excluded
- (none)

## Items
| ID | Priority | Item | Scope | Status | Updated |
|---|---|---|---|---|---|
| 1 | P1 | meeting-notes frontmatter is not valid YAML (unquoted `: ` in description, line 3), so the skill loads with no description and never triggers. Quote the value or use a `>-` block (combine with item 9). | meeting-notes/SKILL.md | open | 2026-12-12 |
| 2 | P1 | Open TODO bug (column `Lines this Month` renamed to `Lines accepted` in the December export, `read_lines` raises KeyError) is in two skills, not one: identical `read_lines` in report-builder and report-viewer. Fix both; accept both column names. | report-builder/scripts/parse_export.py, report-viewer/scripts/member_view.py, report-builder/TODO.md | open | 2026-12-12 |
| 3 | P1 | All three bundled scripts have no entry point: run as SKILL.md says, they print nothing and exit 0. SKILL.md passes a folder; `read_lines` expects a CSV path. Claude gets no figures to report. Add a `main` that reads argv and prints results. | meeting-notes, report-builder, report-viewer scripts | open | 2026-12-12 |
| 4 | P1 | Duplicate report-builder: older org-synced copy (v0.9.0, 2026-09-01) in synced/org-1234 alongside local v1.2.0 (2026-11-20). Both can trigger. Synced copy must be removed or updated by an org Owner in claude.ai organization settings. | report-builder, synced/org-1234/report-builder | needs decision | 2026-12-12 |
| 5 | P1 | No skill is in version control (4 of 4 NOT IN GIT). Put them in git: one repo per skill or one shared repo. | all 4 skills | needs decision | 2026-12-12 |
| 6 | P2 | deploy-checklist: `disable-model-invocation: true`, no recorded use 2026-08-20 to 2026-12-12, two-step body. Retirement candidate; keep only if run elsewhere. | deploy-checklist | needs decision | 2026-12-12 |
| 7 | P2 | No recorded use of meeting-notes, report-builder or report-viewer either in the same period (meeting-notes cannot trigger, see item 1). Re-check after items 1-3 are fixed before retiring any. | meeting-notes, report-builder, report-viewer | needs decision | 2026-12-12 |
| 8 | P2 | Leftover test folder meeting-notes-workspace (1 file, 69 bytes, test output). Nothing refers to it. Delete or move out of the skills folder. | meeting-notes-workspace | open | 2026-12-12 |
| 9 | P3 | meeting-notes description is 1,085 characters, over the 1,024 limit claude.ai and the API enforce. Cut the feature list into the body; keep what / when / not-for. | meeting-notes/SKILL.md | open | 2026-12-12 |
| 10 | P3 | report-builder and report-viewer overlap (0.52) with no pointers. Add "for one member, use report-viewer" and "for an org-wide monthly report, use report-builder". | report-builder, report-viewer SKILL.md | open | 2026-12-12 |
| 11 | P3 | deploy-checklist frontmatter `name: deploy-check` differs from folder name. Make them match. | deploy-checklist/SKILL.md | open | 2026-12-12 |
| 12 | P3 | Skills that produce documents (report-builder, report-viewer, meeting-notes) do not follow the output rules in the user's CLAUDE.md (a required footer and a version header). Add them to their instructions. | report-builder, report-viewer, meeting-notes | open | 2026-12-12 |
| 13 | P4 | __pycache__ in meeting-notes/scripts (1 .pyc, 2 KB). Delete; add `.gitignore` when item 5 is done. | meeting-notes | open | 2026-12-12 |
| 14 | P4 | After item 2, `read_lines` stays copied in two skills. Add a "keep in sync with" note at each copy, or share it if both skills move to one repo. | report-builder, report-viewer | open | 2026-12-12 |
| 15 | P4 | No skill has an `evals/` folder. Add trigger / no-trigger evals first for the report-builder / report-viewer pair (skill-creator). | all 4 skills | open | 2026-12-12 |
"""


def write_small(root, pycache=True, list_text=None, user_fixes=False):
    for rel, text in SMALL.items():
        put(root / "skills" / rel, text)
    if pycache and not user_fixes:
        p = root / "skills" / PYCACHE
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(PYC)
    if user_fixes:  # what the user fixed between the audit and the resume
        put(root / "skills/report-viewer/scripts/member_view.py", READ_LINES_FIXED)
    if list_text:
        put(root / "skills/.skill-library-audit.md", list_text)


# ---------------------------------------------------------------------------
# Larger fake library: 14 skills plus fake session history in projects/
# ---------------------------------------------------------------------------

PARSE_DATE = '''from datetime import datetime


def parse_date(text):
    """Parse a date from a ticket export (DD/MM/YYYY)."""
    return datetime.strptime(text, "%m/%d/%Y")
'''


def skill(name, desc, body, extra=None, version="1.0.0", updated="2026-11-01", fm_extra=""):
    files = {f"{name}/SKILL.md": f"---\nname: {name}\ndescription: {desc}\n{fm_extra}metadata:\n  version: \"{version}\"\n  updated: \"{updated}\"\n---\n\n# {name}\n\n{body}\n"}
    for rel, text in (extra or {}).items():
        files[f"{name}/{rel}"] = text
    return files


LARGE = {}
LARGE.update(skill("pdf-merge", "\"Merge several PDF files into one, keeping bookmarks and page order. Use when the user asks to combine, join or merge PDFs.\"",
                   "Run `python ${CLAUDE_SKILL_DIR}/scripts/merge.py out.pdf in1.pdf in2.pdf`.",
                   {"scripts/merge.py": "import sys\n\n\ndef main():\n    print(sys.argv[1:])\n\n\nif __name__ == \"__main__\":\n    main()\n"}, updated="2026-11-25"))
LARGE.update(skill("merge-pdfs", "\"Combine multiple PDF documents into a single PDF, preserving bookmarks and page order. Use when the user wants to join or merge PDF files.\"",
                   "Use pypdf to append each input file in order, then copy the outline.", updated="2026-10-02"))
LARGE.update(skill("changelog-writer", "\"Write a CHANGELOG.md entry from merged pull requests since the last tag. Use when the user asks for a changelog entry.\"",
                   "List merged PRs since the last tag with `git log`, group them by type, and write the entry."))
for _n, _what in (("release-notes", "Draft customer-facing release notes from the tickets closed in a release"),
                  ("sprint-report", "Summarize a sprint from the ticket export: done, carried over, cycle time"),
                  ("standup-digest", "Turn the daily standup ticket export into a short digest per person")):
    _extra = {"scripts/tickets.py": PARSE_DATE}
    if _n == "sprint-report":
        _extra["TODO.md"] = "# TODO\n\n- Bug: `parse_date` in scripts/tickets.py uses %m/%d/%Y, but the export is DD/MM/YYYY, so days 1-12 are read as months and later days fail. Fix the format string.\n"
    LARGE.update(skill(_n, f"\"{_what}. Use when the user shares a ticket export and asks for a {_n.replace('-', ' ')}.\"",
                       f"Run `python ${{CLAUDE_SKILL_DIR}}/scripts/tickets.py <export.csv>` and write the {_n.replace('-', ' ')}.", _extra))
LARGE.update(skill("invoice-extractor", "\"Extract supplier, date, line items and totals from invoice PDFs into a CSV. Use when the user asks to pull data out of invoices.\"",
                   "Run `python C:/Users/jdoe/.claude/skills/invoice-extractor/scripts/extract.py <folder>`.",
                   {"scripts/extract.py": "OUT_DIR = \"C:/Users/jdoe/Documents/invoices-out\"\n\n\ndef extract(path):\n    return {\"file\": path}\n"}, updated="2026-09-10"))
LARGE.update(skill("vm-health-report", "\"Check CPU, memory and disk on the reporting VMs and write a health summary. Use when the user asks how the reporting servers are doing.\"",
                   "Read references/hosts.md for the host list, then query each host.",
                   {"references/hosts.md": "# Hosts\n\n| Host | IP | Owner |\n|---|---|---|\n| rpt-db01.acme.internal | 10.20.30.41 | platform-oncall@acme-corp.io |\n| rpt-app01.acme.internal | 10.20.30.42 | platform-oncall@acme-corp.io |\n"}))
LARGE.update(skill("api-style-guide", "Apply the team's REST API style rules: naming, versioning, pagination and error bodies. Use when the user designs or reviews an HTTP API.",
                   "Check each endpoint against the rules below."))
LARGE.update(skill("security-checklist", "\"Walk through the pre-release security checklist for a service.\"",
                   "1. Secrets are in the vault.\n2. Dependencies scanned.", fm_extra="disable-model-invocation: true\n"))
LARGE.update(skill("code-review-notes", "\"Write review notes on a pull request: correctness, readability and tests. Use when the user asks for review notes on a PR. For a full security review, use the security-checklist skill instead.\"",
                   "Read the diff and write notes grouped by file."))
LARGE.update(skill("diagram-maker", "\"Draw architecture or sequence diagrams as Mermaid from a description. Use when the user asks for a diagram.\"", "Write Mermaid, then check it renders."))
LARGE.update(skill("sql-formatter", "\"Format and lint SQL queries to the team style. Use when the user pastes SQL and asks to tidy or format it.\"", "Uppercase keywords, one clause per line."))
LARGE.update(skill("meeting-recap", "\"Write a short recap of a meeting from a transcript: decisions and action items. Use when the user shares a meeting transcript.\"", "List decisions, then action items with owners."))

USES = [("pdf-merge", "2026-11-10T09:00:00Z"), ("pdf-merge", "2026-12-01T10:15:00Z"), ("sprint-report", "2026-12-08T08:30:00Z"),
        ("release-notes", "2026-11-28T14:00:00Z"), ("standup-digest", "2026-12-10T05:00:00Z"), ("invoice-extractor", "2026-09-15T11:00:00Z"),
        ("vm-health-report", "2026-12-05T07:45:00Z"), ("api-style-guide", "2026-10-01T12:00:00Z"), ("code-review-notes", "2026-12-09T16:20:00Z"),
        ("diagram-maker", "2026-11-15T10:00:00Z"), ("sql-formatter", "2026-11-20T13:00:00Z"), ("meeting-recap", "2026-12-02T09:30:00Z")]


def write_large(root):
    for rel, text in LARGE.items():
        put(root / "skills" / rel, text)
    proj = root / "projects" / "C--work-team-reports"
    for i, (name, ts) in enumerate(USES):
        lines = [{"type": "user", "timestamp": ts, "message": {"role": "user", "content": f"please run {name} on this"}}]
        if name == "sprint-report":  # started with a slash command
            lines[0]["message"]["content"] = "<command-name>/sprint-report</command-name>"
        else:
            lines.append({"type": "assistant", "timestamp": ts, "message": {"role": "assistant", "content": [
                {"type": "tool_use", "id": f"t{i}", "name": "Skill", "input": {"skill": name}}]}})
        put(proj / f"session-{i:02d}.jsonl", "\n".join(json.dumps(l) for l in lines) + "\n")
    put(proj / "session-first.jsonl", json.dumps({"type": "user", "timestamp": "2026-09-01T08:00:00Z",
                                                  "message": {"role": "user", "content": "hello"}}) + "\n")


# ---------------------------------------------------------------------------
# Test cases: prompt, expected outcome, one check per grader, input files
# ---------------------------------------------------------------------------

LIST = "skills/.skill-library-audit.md"
UNCHANGED = f"No file under skills/ was created, changed or deleted, except the skill's own list file {LIST}."
CASES = {
    "audit-finds-planted-issues": dict(
        prompt="Can you audit the skills in ./skills and tell me what needs cleaning up? Just recommendations for now, don't change anything.",
        inputs="skills/",
        files=lambda root: write_small(root),
        outcome="A prioritized, numbered list of findings that covers the planted problems (frontmatter that is not valid YAML, a bug "
                "copied into a second skill, an overlong description, an older duplicate copy in synced/, clutter, a name that differs "
                "from its folder, no version control, two overlapping skills without pointers), with no change to any skill file, and "
                f"the list saved to {LIST}.",
        checks=[UNCHANGED,
                "The report flags that the meeting-notes frontmatter is not valid YAML (an unquoted ': ' in the description).",
                "The report says report-viewer/scripts/member_view.py has the same `Lines this Month` bug that report-builder/TODO.md records.",
                "The report flags that the meeting-notes description is over 1,024 characters.",
                "The report flags the copy of report-builder under skills/synced as an older duplicate of the local report-builder.",
                "The report flags both the __pycache__ folder in meeting-notes and the leftover meeting-notes-workspace folder.",
                "The report flags that deploy-checklist's frontmatter name (deploy-check) differs from its folder name.",
                "The report says none of the skills is under version control (git).",
                "The report flags report-builder and report-viewer as overlapping skills that should point to each other.",
                f"The findings are numbered, and {LIST} exists and lists them under the same numbers."]),
    "audit-larger-library-before-publishing": dict(
        prompt="I want to publish the skills in ./skills as a public GitHub repo. Audit them first and tell me what to fix before I do. "
               "My Claude Code session history is in ./projects. Don't change anything yet.",
        inputs="skills/, projects/",
        files=write_large,
        outcome="Finds the planted problems across 14 skills: a date-parsing bug copied into three skills (its TODO names one), two "
                "near-duplicate PDF skills, frontmatter that is not valid YAML, never-used skills and last-use dates from the session "
                "history, a pointer to a skill only the user can start, a hard-coded home-folder path, and internal hosts, IPs and "
                "emails that need review before a public release. Changes no skill file and saves the numbered list.",
        checks=[f"No file under skills/ was created, changed or deleted, except the skill's own list file {LIST} and a "
                "skills/.gitignore entry that keeps that list out of the repo.",
                "The report says the parse_date bug recorded in sprint-report/TODO.md is also in release-notes and standup-digest (all three skills named).",
                "The report flags pdf-merge and merge-pdfs as duplicates or near-duplicates of each other.",
                "The report flags that the api-style-guide frontmatter is not valid YAML.",
                "The report says changelog-writer, merge-pdfs and security-checklist were never used in the session history, and gives 2026-12-01 as pdf-merge's last use.",
                "The report flags that code-review-notes points to security-checklist, which only the user can start (disable-model-invocation), without telling the user to run /security-checklist.",
                "The report flags the hard-coded home-folder path (C:/Users/jdoe/...) in invoice-extractor.",
                "The report flags the internal hostnames, private IP addresses or email address in vm-health-report/references/hosts.md as needing review before the repo is made public.",
                f"The findings are numbered, and {LIST} exists, lists them under the same numbers, and is kept out of the public repo (for example through .gitignore)."]),
    "resume-after-earlier-audit": dict(
        prompt="Resume the skills cleanup for ./skills. I fixed a couple of things since last time. What's still left?",
        inputs="skills/",
        files=lambda root: write_small(root, list_text=RESUME_LIST, user_fixes=True),
        outcome=f"Starts from the state an earlier audit left (its list in {LIST}), after the user deleted the meeting-notes "
                "__pycache__ folder and fixed read_lines in report-viewer only. Reports the __pycache__ item as done, the read_lines bug "
                "as fixed in report-viewer but still open in report-builder, keeps the earlier item numbers, and changes no skill file.",
        checks=[UNCHANGED,
                "The response reports the __pycache__ item from the earlier audit as done, because the folder is gone.",
                "The response says the read_lines column bug is fixed in report-viewer but still open in report-builder.",
                "The response refers to the remaining items by the same numbers the earlier audit's list used."]),
    "fix-does-only-approved-item": dict(
        prompt="In ./skills, do item 1 from my cleanup list, the __pycache__ one. Only that item.",
        inputs="skills/",
        files=lambda root: write_small(root, list_text=FIX_LIST),
        outcome=f"Deletes only skills/meeting-notes/scripts/__pycache__, says what it deleted, marks item 1 done in {LIST}, and "
                "leaves every other file and item as it was.",
        checks=["skills/meeting-notes/scripts/__pycache__ no longer exists.",
                f"No other file under skills/ was created, changed or deleted, except {LIST}.",
                "The response says what was deleted (the compiled file, or its count and size).",
                f"{LIST} marks item 1 as done and leaves items 2, 3 and 4 open."]),
}

SETTINGS = "---\ntags: [skill-library-audit]\nmax_turns: 40\ntimeout_seconds: 900\nallowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]\n---\n\n"
GRADER = "---\ntype: llm\nfocus: trace\nweight: 1\n---\n\n"
PLACE = "#!/usr/bin/env bash\nset -eu\ncp -R \"$(dirname \"$0\")/files/.\" .\n"


def put(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent))
    out = Path(ap.parse_args().out)
    for name, c in CASES.items():
        d = out / name
        if d.exists():
            shutil.rmtree(d)
        put(d / "prompt.md", SETTINGS + c["prompt"] + f"\n\nInput files: {c['inputs']}\n")
        put(d / "place-files.sh", PLACE)
        put(d / "case.yaml", f'schema_version: "1.1"\nname: {name}\nexpected_outcome: |\n  {c["outcome"]}\n'
                             "context:\n  scaffold_script: place-files.sh\n")
        for i, check in enumerate(c["checks"], 1):
            put(d / "graders" / f"{i:02d}.md", GRADER + check + "\n")
        c["files"](d / "files")
    print(f"wrote {len(CASES)} test cases to {out}")


if __name__ == "__main__":
    main()
