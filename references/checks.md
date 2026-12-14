# Audit checks

Each check says what to look for, how to confirm it, and the usual fix. Priorities are defaults; raise one when the evidence says the harm is larger. Facts about skill files come from the Claude Code skills docs (code.claude.com/docs/en/skills) and the Agent Skills specification (agentskills.io/specification), checked December 2026; re-check them if a result depends on an exact limit.

## Contents
- P1: Fix first (wrong results, loss risk, exposure)
- P2: Organization
- P3: SKILL.md quality
- P4: Clutter

## P1: Fix first

**Frontmatter that is not valid YAML.** The inventory's flags start with `FRONTMATTER`. Claude Code loads a skill with malformed frontmatter with empty metadata, so Claude has no description to trigger it on, and the skill silently stops being used. The usual cause is an unquoted value that contains `: ` (or ` #`, which starts a comment and drops the rest). Fix: quote the value or use a `>-` block. Without PyYAML installed the script checks only these common mistakes; say so if you rely on it.

**Duplicate copies of one skill.** The inventory's "possible duplicates" lists skills with the same name (ignoring a short prefix such as `xx-`) or a near-identical description in plugins or app-managed folders. Two live copies can both trigger, and the user may be editing the one that others don't get. Compare the copies (files, dates, content) and say which is newer. Fix: keep one. If the other is an organization plugin or a synced skill, it has to be removed in claude.ai organization settings (see SKILL.md, "Things Claude cannot do from here").

**Known bugs that reach more than one skill.** Read every TODO or known-issues file. For each open bug, search the other skills for the same code, column name, constant or helper (the inventory lists functions defined in several skills). Report every affected skill, not only the one whose TODO mentions it. Bugs that produce wrong numbers in reports go first.

**Skills with no version control.** "NOT IN GIT" in the inventory. A skill that exists only in the skills folder cannot be recovered if it is overwritten or deleted. Fix: its own repo (see repo-setup.md), or a shared repo if the user prefers.

**Copies elsewhere that are out of date or will come back.** A skill may also be copied into a dotfiles or config repo, sometimes by a sync script. Compare the copies (`git diff --no-index` or a file hash) and report which differ. If the user moves a skill to its own repo, check whether a sync script would copy it back into the old repo.

**Unpushed or uncommitted work.** Uncommitted files, commits ahead of the remote, or no upstream. Report them; don't commit someone's work in progress without asking.

**Exposure.** For each repo, note the owner (personal account or organization) and visibility. Run `scan_sensitive.py` on every skill in a public repo or about to be pushed. Secrets block a push. Internal details (IPs, subscription or tenant IDs, internal hostnames, customer names, email addresses) are not secrets, but in a public repo, or in a personal account that holds company material, they are a decision for the user. State what was found and where, and recommend; don't decide.

## P2: Organization

**Naming.** One convention across the library (a personal prefix, or none). Note that plugin skills already show as `plugin-name:skill-name`, so a prefix can become redundant inside a plugin. On claude.ai and the API, skill names may not contain the words `claude` or `anthropic`; this matters for any skill that may be uploaded there. Don't name a skill folder `synced`.

**Ownership and layout.** Where the repos live (one per skill, one shared repo, a plugin) and who owns them. A team that depends on a skill needs access that doesn't depend on one person's account. Lay out the options with their tradeoffs; this is the user's decision.

**Retirement candidates.** Skills never used in the transcript period, or untouched for months, or replaced by a newer skill. A skill with `disable-model-invocation: true` that the user has never run is a strong candidate. Recommend; never delete a skill without approval.

**Leftover working folders.** Folders without a SKILL.md, such as `<skill>-workspace` test-run folders from building or testing a skill. Check that nothing refers to them before recommending deletion.

## P3: SKILL.md quality

**Description length.** The Agent Skills spec allows 1 to 1,024 characters, and claude.ai and the API enforce it. Claude Code cuts the description plus `when_to_use` at 1,536 characters in the skill listing, and when there are many skills the whole listing is held to a budget of about 1% of the context window, so descriptions can be cut much shorter. Check this session's own list of available skills: an entry ending in "…" was cut, and anything after the cut (often the "Use when" triggers and the "not for" redirect) is lost. Fix: keep the description to what the skill does, when to use it, and when not to; move feature lists into the body.

**Missing pointers between overlapping skills.** For each pair from "similar descriptions", and for skills whose names suggest the same area, read both descriptions. Each should say when to use the other instead ("For X, use other-skill instead"), and state the real difference (for example, which one grades people and which only reports activity). A pointer to a skill with `disable-model-invocation: true` must tell the user to run `/skill-name`, because Claude can't start it.

**Frontmatter.** `name` should match the folder name (the spec requires it; Claude Code defaults the command name to the folder). Lowercase letters, digits and single hyphens, up to 64 characters. If the library uses version and updated metadata, every skill should have it.

**Body length.** Over 500 lines in SKILL.md: move reference material into separate files that SKILL.md points to.

**User's output rules.** Rules from CLAUDE.md that apply to documents or reports (footers, headers, naming) must be in the templates and instructions of skills that produce those outputs. Check the template files themselves, not only SKILL.md.

**Hard-coded paths and interpreters.** Absolute paths into one user's home folder, or scripts called without `${CLAUDE_SKILL_DIR}`, break when the skill moves. A note to fall back from `python` to `python3` helps on machines without `python`.

## P4: Clutter and maintenance

**Generated files.** `__pycache__` folders, logs, test outputs inside skill folders. If the skill has a repo, check that `.gitignore` covers them (the inventory reports whether `__pycache__` is ignored). Python recreates `__pycache__` on the next run; that is expected.

**`.trash`.** `~/.claude/skills/.trash` holds skills removed from claude.ai sync. List what is there with sizes and dates before recommending it be emptied.

**Facts and code repeated across skills.** The same host list, IDs or parsing helpers in several skills means one change must be made several times. Skills must stay self-contained, so copying is sometimes right; at minimum add a "keep in sync with <other skill>/<file>" note at each copy. A shared file only works if the skills ship together (one repo or plugin).

**Evals.** Skills without an `evals/` folder, especially overlapping ones, where trigger and no-trigger test cases show which skill wins. Recommend adding them with skill-creator.

**README or index.** A library of many skills in one repo benefits from one README that lists them by group and links each SKILL.md, without repeating the descriptions.
