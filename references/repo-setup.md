# Putting a skill in its own GitHub repo

Use this when the user approves moving skills into version control. It uses the `gh` CLI; check `gh --version` first. Do the steps for one skill end to end before starting the next, and report a table at the end.

## 1. Confirm the target

- **Account and owner.** Run `gh auth status`. If more than one account is logged in, or the user named an owner, confirm which owner (user or organization) the repo goes under. Never pick between a work and a personal account yourself.
- **Visibility.** Default to private. Create a public repo only when the user says public for that skill.
- **Name.** The repo name is the skill folder name unless the user says otherwise. Check it is free: `gh repo view <owner>/<name>` should fail with "not found".
- **Commit identity.** Run `git config user.email` and make sure it matches the account the user wants commits attributed to.

## 2. Check the contents

- List the files with sizes and dates.
- Run `python ${CLAUDE_SKILL_DIR}/scripts/scan_sensitive.py <skill-folder>`. Any secret finding stops the push; tell the user the file and line, not the value. Internal findings (IPs, GUIDs, emails, internal hosts, customer names) go to the user for a decision, more strictly for a public repo.
- Look at example and sample files for real people's names or real data; skills that profile people often ship examples.
- If the skill has Python scripts, add a `.gitignore` containing `__pycache__/`. Add nothing else speculative.

## 3. Create and push

```
git init -b main
git add -A
git status --short          # review exactly what will be committed
git commit -m "Add <name> Claude Code skill"
gh repo create <owner>/<name> --private --source=. --remote=origin --push --description "Claude Code skill: <one line>"
```

Use `--public` instead of `--private` only when the user chose public. Don't skip hooks or signing. If the commit fails on signing, stop and diagnose with the user. If the push fails with a transient error (for example at the credential step), retry `git push -u origin main` once; if it fails again, stop and report.

## 4. Verify

- `gh repo view <owner>/<name> --json visibility,defaultBranchRef,url` shows the expected visibility and `main`.
- The remote head equals the local head: compare `git rev-parse HEAD` with `gh api repos/<owner>/<name>/commits/main --jq .sha`.
- The file count on the remote matches the local one (excluding ignored files).

## 5. Old copies

If the skill was also kept in another repo (a dotfiles or config repo):

1. Confirm that repo's copy matches the local skill exactly before removing anything, so nothing is lost. The old copy stays in that repo's history.
2. Remove it there in a separate commit, and update that repo's README if it lists the skills.
3. If a sync script copies skills into that repo, make sure it will not copy this one back (for example, skip skill folders that have their own `.git`). Test it on a throwaway copy of the repo before pushing.
4. Push only with the user's approval, and verify the remote as in step 4.

## Report

| Skill | Repo | Visibility | Commit | Files | Verified |
|---|---|---|---|---|---|

Then list what the scan found and what you decided with the user, retries that were needed, and anything left for the user.
