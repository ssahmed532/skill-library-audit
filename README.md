# skill-library-audit

> **Version:** 1.0.0 — Last updated 2026-12-14

A Claude Code skill that audits your library of Claude Code skills, recommends cleanup in priority order, keeps the list across sessions, and applies only the fixes you approve.

It was built from real cleanup sessions on a library of about 17 skills. Those sessions found a skill duplicated by an organization plugin, a bug copied into three skills when its TODO named only one, seven skills with no version control, descriptions long enough to be cut in the skill listing, and leftover `__pycache__`, trash and test-run folders.

## What it does

- **Inventory:** each skill's size, frontmatter, description length, git state and remote, plus clutter, possible duplicate copies in plugins, overlapping descriptions, and helper functions copied between skills.
- **Last use:** when each skill was last run, from your local Claude Code session transcripts.
- **Audit:** a numbered, prioritized list of findings with evidence. It changes no skill.
- **Status:** re-checks the open items on disk and reports what is done, dropped and remaining, keeping the same item numbers.
- **Fix:** applies the items you name, tests them, and commits and pushes only when you say so.
- **Version control:** puts a skill into its own GitHub repo after a secrets scan, then checks that the remote matches.

Findings are ranked in four groups:

| Priority | Meaning | Examples |
|---|---|---|
| P1 | Fix first: wrong results, risk of loss, exposure | Frontmatter that is not valid YAML, a skill with no version control, an installed copy behind its repo, a bug copied into several skills |
| P2 | Organization | Naming, where the repos live, skills nobody has used, leftover working folders |
| P3 | SKILL.md quality | Descriptions that are too long, overlapping skills that don't point to each other, hard-coded paths |
| P4 | Clutter | `__pycache__`, `.trash`, repeated facts, missing evals |

The workflow and its rules are in [SKILL.md](SKILL.md); the checks are in [references/checks.md](references/checks.md).

## Install

macOS, Linux, Git Bash:

```
git clone https://github.com/ssahmed532/skill-library-audit ~/.claude/skills/skill-library-audit
```

Windows PowerShell:

```
git clone https://github.com/ssahmed532/skill-library-audit "$env:USERPROFILE\.claude\skills\skill-library-audit"
```

For one project only, clone into `.claude/skills/skill-library-audit` in that project. If `/skill-library-audit` does not appear, start a new Claude Code session.

To update, run `git pull` in the skill folder.

## Use

```
/skill-library-audit                     # audit ~/.claude/skills
/skill-library-audit audit ./.claude/skills
/skill-library-audit status              # resume: what's left?
/skill-library-audit fix 2 13            # apply items 2 and 13
```

You can also just ask: "audit my skills and tell me what to clean up", "which of my skills are unused or not in git?", "resume the skills cleanup".

An audit ends with a report in the conversation and the same list saved to `.skill-library-audit.md` in the audited folder. The item numbers never change, so you can come back days later and say "fix item 3". The saved list looks like this:

```markdown
## Items
| ID | Priority | Item | Scope | Status | Updated |
|---|---|---|---|---|---|
| 1 | P1 | meeting-notes frontmatter is not valid YAML (unquoted `: ` in the description), so the skill never triggers. Quote the value. | meeting-notes/SKILL.md | open | 2026-12-12 |
| 2 | P1 | The `read_lines` bug in report-builder's TODO is also in report-viewer. Fix both. | report-builder, report-viewer | open | 2026-12-12 |
| 3 | P4 | `__pycache__` in meeting-notes/scripts (1 file, 2 KB). Delete. | meeting-notes | done | 2026-12-13 |
```

To leave a skill out, say so ("ignore deploy-checklist, another team maintains it"). The exclusion is saved with the list and applies to later runs.

## Requirements

- Claude Code.
- Python 3.8 or later (standard library only). If PyYAML happens to be installed, the frontmatter check uses it; without it the check covers the common mistakes only.
- `git` for repo state; the GitHub CLI `gh`, signed in, for remote checks and creating repos.

Developed and used on Windows 11. The scripts are plain Python with no Windows-only calls, but macOS and Linux have not been tested yet; issues are welcome.

## Limits

- **"Never used" means "not in your local transcripts".** Claude Code deletes transcripts older than its `cleanupPeriodDays` setting (30 days by default), and use on claude.ai or on another machine is not recorded locally. The report states the period it covers.
- **Organization plugins and synced skills can be reported but not removed.** They come from your claude.ai organization settings and return on the next sync, so an organization Owner has to remove them there.
- **Overlap detection finds candidates, not verdicts.** Similar descriptions are matched by word overlap; the skill then reads both SKILL.md files before calling two skills duplicates.
- **The secrets scan is pattern-based.** It catches common token and key formats and flags IPs, GUIDs, email addresses and internal-looking hostnames for your review. It is a check before a push, not a replacement for a dedicated secret scanner.

## Scripts

The three scripts are read-only and can be run on their own:

```
python scripts/inventory.py [SKILLS_DIR] [--exclude a,b] [--plugins-dir DIR] [--json OUT]
python scripts/last_used.py NAME [NAME ...] [--projects-dir DIR]
python scripts/scan_sensitive.py DIR [DIR ...]
```

`inventory.py` defaults to `~/.claude/skills`. `scan_sensitive.py` exits with code 1 when it finds a secret.

## Privacy

- Everything runs locally. The scripts read your skills folder and your transcripts in `~/.claude/projects`, and send nothing anywhere.
- The secrets scan masks every match it prints, so a secret is not repeated in the conversation.
- Every run saves its findings to `.skill-library-audit.md` inside the audited skills folder, so the next session can resume by item number. If that folder is a git repo, the skill adds the file to `.gitignore` so it is never committed.

## Tests

The test cases are generated, so the repo stays small. From this folder:

```
python evals/build_evals.py
claude plugin eval . --allow-tools Write,Edit,Bash --scaffold
```

The first command writes four cases (two audits, a resume and a fix), each with a fake skills library containing planted problems. The second runs each case with and without the skill; it makes real, billed model calls.

## License

MIT. See [LICENSE](LICENSE).

---
*Produced with Claude Code (CLI, Windows), model Opus 5.5.*
