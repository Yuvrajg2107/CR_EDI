---
name: safe-sync
description: >-
  Conflict-safe Git sync workflow for two developers. Activate whenever the user
  says "sync", "pull", "pull latest main", or asks to update their local repo
  with GitHub before starting work.
---

# Safe Sync Workflow

Follow these exact steps whenever the user asks to sync or pull the latest changes from GitHub:

1. **Check current state:**
   - Run `git branch --show-current` and `git status -sb`.
   - Note the user's working branch (e.g., `dev/<name>`). If currently on `main`, check `git branch --list "dev/*"` to see if they have a personal `dev/<name>` branch.

2. **Protect any uncommitted local changes:**
   - If the working tree is dirty (excluding ignored files), run `git stash push -u -m "safe-sync-temp"` so nothing is lost.

3. **Update `main` to match `origin/main`:**
   - Run `git fetch origin`.
   - Run `git checkout main` and `git pull --rebase origin main`.

4. **Update the personal `dev/<name>` branch (local and remote):**
   - Switch back to `dev/<name>` (`git checkout dev/<name>`).
   - Run `git rebase origin/main` so `dev/<name>` matches `origin/main` (fast-forwards cleanly when there are no local commits).
   - If a rebase conflict occurs, **STOP immediately**, list the conflicting files, and ask the user how to resolve them.
   - Push the updated personal branch to GitHub (`git push --force-with-lease origin dev/<name>`) so `origin/dev/<name>` stays in sync (`Behind 0`) on GitHub too (never force-push to `main`).

5. **Restore any stashed changes:**
   - If step 2 created a stash, run `git stash pop`. If a stash conflict occurs, STOP and report the conflicting files.

6. **Report result:**
   - Run `git branch --show-current`, `git status -sb`, and `git log -1 --oneline` and confirm that local `main`, local `dev/<name>`, and `origin/dev/<name>` are up to date with `origin/main`.
