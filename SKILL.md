---
name: skill-library-audit
description: Audit and clean up a library of Claude Code skills (~/.claude/skills or a project's .claude/skills). Inventories every skill with its last use from session history, git and remote state, and frontmatter; finds duplicate copies in plugins, skills not in git or out of sync with their repo, overlong or overlapping descriptions, missing "use X instead" pointers, code and facts copied between skills, missing evals, and clutter. Produces a numbered, prioritized recommendation list, tracks it across sessions, and applies only the items the user approves, including moving a skill into its own GitHub repo. Use when the user asks to review, audit, organize, tidy or improve their skills, asks which skills are unused, stale, duplicated or not in git, asks to resume or update a skills cleanup list, or wants skills put under version control. Not for writing a new skill or testing one skill's output quality; use skill-creator for that.
argument-hint: "[audit | status | fix <item ids>] [skills-dir]"
license: MIT
metadata:
  version: "1.0.0"
  updated: "2026-12-12"
---

# Skill Library Audit

Audit a folder of Claude Code skills, recommend fixes in priority order, track the recommendations across sessions, and apply the ones the user approves.

The work is split into three modes because the user decides between them: an audit changes no skill, and fixes happen one approved item at a time. People often run the audit in one session and the fixes over several later ones, so the list lives in a ledger file, not in the conversation.

| Mode | Trigger | Changes files? |
|---|---|---|
| `audit` (default) | "audit / review my skills", "which skills are unused" | Only the ledger (and `.gitignore`, see below) |
| `status` | "resume the skills cleanup", "what's left", "updated list" | Only the ledger |
| `fix <ids>` | "fix item 2", "do section A", "put these skills in git" | Yes, only the approved items |

Arguments: `$ARGUMENTS`. The skills directory defaults to `~/.claude/skills`. Scripts are in `${CLAUDE_SKILL_DIR}/scripts/`. Run them with `python`; if it is not on PATH, use `python3`. They are read-only and need only the standard library.

## The ledger

One Markdown file per skills directory: `<skills-dir>/.skill-library-audit.md`. Claude Code loads only folders that contain a SKILL.md, so the file does not affect the skills. If an earlier session's list exists, it is there; read it before anything else.

**Every run ends by saving the ledger, in every mode.** It is the only thing the next session has. Without it, a new session cannot tell which findings were already fixed, and the user's item numbers ("item 13") stop meaning anything; tests of this skill showed exactly that. So:

- Write it even when the user said "don't change anything". It changes no skill; say in the reply that it was saved and where.
- Always write it at `<skills-dir>/.skill-library-audit.md`, never somewhere else, because that is the only place a later session looks.
- **If the skills folder is in a git repo, or the user plans to publish it,** the ledger must not be committed: it holds one user's findings. Check with `git check-ignore -q .skill-library-audit.md` in that folder. If it is not ignored, add the line `.skill-library-audit.md` to the repo's `.gitignore` and tell the user. This is the one change outside the ledger that audit mode makes.
- Write each item so it can be re-checked without the report: the paths, counts, versions and dates it rests on.
- If the file cannot be written, say so and give its content in the reply.

Format:

```markdown
# Skill library audit: <skills dir>
Version: <n> — Last updated <YYYY-MM-DD>
Last run: <YYYY-MM-DD>, <mode>: <one line: what was checked or done>

## Excluded
- <skill>: <reason the user gave> (<date>)

## Items
| ID | Priority | Item | Scope | Status | Updated |
|---|---|---|---|---|---|
| 1 | P1 | <finding and the fix, one or two sentences> | <skills or files> | open | <date> |
```

- **IDs are stable.** Never renumber or reuse an ID; a finding discovered later gets the next free number. The user refers to items by number across sessions ("Item 13 only"), so a renumbered list breaks that.
- **Status** is one of `open`, `needs decision`, `done`, `dropped`. Add a short reason for `dropped` and the commit or evidence for `done`.
- **Exclusions persist.** When the user says to ignore a skill ("it's managed separately"), add it under Excluded, pass it to the scripts with `--exclude`, and drop or narrow any item that involved it. Say which items changed.
- If memory is available, a one-line pointer to the ledger helps the next session find it.

## Mode: audit

Make no changes to any skill. Users ask for "recommendations without making changes" because they want to approve each change themselves.

1. **Read the user's rules.** Read the global and project CLAUDE.md files. Rules there about documents and reports (for example a required footer, a version header, naming conventions) become checks on skills that generate those outputs.
2. **Inventory.**
   `python ${CLAUDE_SKILL_DIR}/scripts/inventory.py <skills-dir> --exclude <excluded, plus this skill> --json <scratch>/inventory.json`
   It reports per skill: frontmatter that is not valid YAML, files, size, description length, body lines, version and updated metadata, git state (own repo, remote, uncommitted, ahead or behind), `__pycache__`, TODO files, `disable-model-invocation`; then non-skill folders, possible duplicates in plugins and app-managed folders, description overlap, and Python functions defined in more than one skill.
3. **Last use.**
   `python ${CLAUDE_SKILL_DIR}/scripts/last_used.py <skill folder names...>`
   State the period the transcripts cover. Transcripts older than `cleanupPeriodDays` (default 30 days) are deleted, so "never used" means "not used in that period". Use on claude.ai or other machines is not recorded locally; say so.
4. **Remote state** for skills with their own repo: owner, visibility, default branch, and whether the remote head matches local (`gh repo view <owner>/<repo> --json visibility,defaultBranchRef,url` and `git ls-remote origin HEAD`). If a skill also has a copy in another repo (a dotfiles or config repo), compare the copies and look for a sync script that would copy it back.
5. **Run the checks** in [references/checks.md](references/checks.md). Read the SKILL.md of every overlapping pair the inventory flags; word overlap only finds candidates.
6. **Write the ledger and report.** Report structure:
   - One line on scope: how many skills, what was excluded, which folders are app-managed and only listed.
   - Findings grouped by priority (P1 fix first, P2 organization, P3 SKILL.md quality, P4 clutter), each with its ID, the evidence, and the recommendation.
   - What is already good (keep it short and specific).
   - Decisions only the user can make, stated as questions.
   - A recommended order.

   Mark anything you could not verify as unverified, with what would verify it. Recommend; do not ask permission for each item.

## Mode: status

1. Read the ledger. If there is none, say so and offer to run the audit.
2. Re-check every `open` and `needs decision` item on disk before reporting it. Files change between sessions, and a list copied forward from last time can be wrong. Check only what each item needs (a folder still there, a line still in a file); `inventory.py` is quick if several items need it. Don't rerun the whole audit or `last_used.py` unless the user asks: a status check should take a minute, not as long as an audit.
3. Update statuses and dates, then report: **Done** (with evidence), **Dropped** (with reason), **Remaining** grouped by section, and a recommended order. Keep the original IDs so they match earlier reports. If something new turns up while re-checking, add it under the next free ID and say it is new; offer a full re-audit instead of doing one.

## Mode: fix

Do exactly the items the user approved and nothing adjacent. If the user says "Item 2 only", a second problem found along the way goes into the report and the ledger as a new item, not into the change.

For every item:

1. **Re-verify** the finding on disk first.
2. **Before deleting anything,** look at what is there and report it: file count, size, dates, and whether anything refers to it. Say whether the delete was permanent or went to the Recycle Bin or Trash.
3. **For a bug in a skill's code,** search the other skills for the same code or the same hard-coded value before fixing. Skills often copy helpers from each other (see the inventory's shared-functions list), and a bug tracked in one skill's TODO is often present in its siblings. Fix every copy the user approved.
4. **Test on the user's real inputs** when the skill processes files. Ask where they are if you don't know. Compare key figures before and after, and run on older inputs too to show nothing else moved.
5. **Keep the skill's own records in step:** bump the patch version and the `updated` date in its metadata, update any SKILL.md text that describes the changed behavior, and remove the finished entry from its TODO file.
6. **Show the diff** for SKILL.md text changes before committing.
7. **Commit and push only when the user approved it,** to the skill's own repo and its default branch. Never skip hooks or commit signing; if signing fails, stop and diagnose. If a push fails with a transient error, retry once; if it fails again, stop and report the error. Afterwards confirm the remote head equals the local head.
8. **Update the ledger** with the status, date and evidence (commit hashes, before-and-after figures).

To put skills under version control (their own repos, or out of a shared config repo), follow [references/repo-setup.md](references/repo-setup.md).

### Things Claude cannot do from here

- **Remove an organization plugin or synced skill.** Those come from the claude.ai organization settings and come back on the next sync if deleted locally. An org Owner removes or disables them in claude.ai organization settings; fetch the current admin docs (claude.com/docs/plugins/admin) for the exact steps rather than giving them from memory. Claude Code syncs at startup, so check again after the user restarts it.
- **Edit `synced/` or empty `.trash/` contents the app still uses.** `~/.claude/skills/synced` is managed by the Claude app and is overwritten on each sync; `.trash` holds skills removed from sync. List them; delete `.trash` contents only when approved.

## Report style

Lead with the answer. Use tables for per-skill data. Give each finding its evidence (path, count, size, date) so the user can act without asking. When an item needs a decision (where repos live, public or private, which account), lay out the options and the tradeoff, recommend one, and leave the choice to the user.
