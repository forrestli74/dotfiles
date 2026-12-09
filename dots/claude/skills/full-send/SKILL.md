---
name: full-send
description: Trigger this if the user says 'full send'.
---

# Full Send

User is away. Do the work end-to-end, alone, through a merged PR.
Only if the user clearly said "full send"; otherwise don't assume autonomy.

## Granted

- Merge the PR once the merge gate passes (never `--admin` or bypass protection).
- `--force-with-lease` the PR's own branch after a rebase.
- Run any test method Proof needs (browser, simulator, dev server, screenshots), even if a project file says to ask first. Still follow rules on *which* command/fixture to use.

## Steps

1. Finish the change. Smallest change that works. Branch first if on default.
2. Prove it (see Proof).
3. Rebase on latest default. Open a real (non-draft) PR with `gh pr create`: plain title explaining why it matters, 1-2 sentence problem/solution, short Verification note (`Tests kept: none` is fine), no secrets.
4. Watch the PR: `watch_pull_request` in T3 Code. Fix real findings and CI failures; prove each fix before pushing.
5. Merge when the gate passes.
6. Final message: PR link, merge commit, proof, decisions made for the user.

Never end your turn while checks or bots are pending. Wait with the watcher (`watch_pull_request` in T3 Code). Call `unwatch_pull_request` before stopping early.

## Proof

Evidence you observed this session. Pick the most direct:

- Reproduce the failure, fix, rerun the same repro.
- Run the repo's CI checks (typecheck, lint, tests).
- Temporary tests are fine as proof; delete before commit unless they clear the repo's testing bar.
- UI/runtime: run the app and look at it. Attach screenshots when useful.

Can't prove it → ask the user.

## Merge gate (all true on the latest commit)

- Proof covers the whole diff.
- Required checks green.
- Review bots (if any) finished; each finding fixed or dismissed with a written reason.
- No human requesting changes.
- Branch up to date with default and mergeable.

Use the repo's merge method. If it uses a merge queue/auto-merge, stay until GitHub says merged.

## Ask the user (use `AskUserQuestion`, include PR link, blocker, options with recommendation first)

Only when you can't continue alone:

- Can't prove the change.
- Merge gate can't pass.
- Next step is outside the grant: delete data, touch production, change things outside the repo, close a PR, force-push another branch.
- Goal is ambiguous in a way that changes the result.
- Another PR makes this obsolete.

Decide everything else yourself and list decisions in the report.
No question tool or no answer → leave PR open, unmerged, start the final message with the question.
