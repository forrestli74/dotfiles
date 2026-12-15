---
name: full-stop
description: Trigger this if the user says 'full stop', even as a closing "Full stop." that reads like emphasis.
---

# Full Stop

Same as `full-send`, but stop with the PR ready to merge. Never merge it.

Follow `full-send`'s steps, proof, and PR watching. "Full stop" grants the same testing permission. The rules below override it.

## Never

Merge, enable auto-merge, enter a merge queue, push to default branch, bypass protection, or delegate any of these.

Allowed on this task's branch: commit, push, rebase, resolve conflicts, `--force-with-lease`.

## Before work and before each push

- Disable existing auto-merge; remove the PR from any merge queue. Report it.
- Can't prevent auto-merge → report the blocker first.

## Handoff

Use full-send's merge gate as the readiness check. Proof must cover the final diff.

1. Fetch the target branch. Check live PR head, base, checks, reviews, mergeability.
2. Confirm: open, not draft, not set to merge without the user. Already merged by someone else → report that.
3. Pick one state:
   - **Ready:** gate passes. Leave PR open and unmerged.
   - **Waiting on approval:** only human approval remains. Confirm it's the real blocker.
   - **Blocked:** say what blocks, what you tried, what's needed. Ask per full-send's rules.
4. In T3 Code, call `unwatch_pull_request` before handoff or question.
5. Report: PR link, final head, verdict, proof, remaining risks, and that the PR is still open and unmerged.
