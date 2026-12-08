---
name: safe-push
description: >-
  Conflict-safe Git push workflow for two developers. Activate whenever the user
  says "push", "push my code", "sync and push", or asks to push changes to GitHub.
---

# Safe Push Workflow

Follow these exact steps whenever the user asks to push code:

1. **Verify working branch:**
   - Run `git status -sb` and `git branch --show-current`.
   - Confirm the current branch is a personal/feature branch (e.g., `dev/<name>` or `feat/<name>`), **never** `main`.
   - If currently on `main`, STOP and ask the user which `dev/<name>` branch to switch to or create before committing.

2. **Guard against secrets & runtime files:**
   - Verify that no `.env`, `env`, `.venv/`, `__pycache__/`, `*.pyc`, `*.db`, `*.db-shm`, `*.db-wal`, `storage/logs/`, or `*.log` files are staged or about to be committed.
   - If any are tracked or staged, unstage them (`git reset HEAD <file>`) before committing.

3. **Commit local changes:**
   - If there are unstaged/staged changes intended for commit, stage the code files and commit them with a clear, concise commit message.

4. **Sync with `origin/main` via rebase:**
   - Run `git fetch origin` and `git rebase origin/main`.
   - If a rebase conflict occurs, **STOP immediately**, list the conflicting files and conflict markers, and ask the user how to resolve them. Never force-overwrite or `git push --force` to `main`.

5. **Push to personal branch:**
   - Push with `git push -u origin <current-branch>` (use `--force-with-lease` only if this personal branch was rebased after a previous push).

6. **Report result:**
   - Share the branch name, latest commit hash, and let the user know they can open or update their Pull Request into `main` on GitHub.
