# Node: summarize

Per-repo / per-sub-issue rundown, the **DEFER punch list** (the collaborative ~10%), whether the feature merged (and why not, if it didn't), and the next step. Then stop.

## Inputs

- Result fields from walker state:
  - **single sub-issue:** `implement_results`, `tests_passed`, `criteria_results`, `commit_results`
  - **multi-sub-issue walk:** `feature_walk_results` (object map keyed by sub-issue ref `<owner/repo#m>`, each entry `{tests, criteria, commits}`) plus `implement_results` and `shipped_subissue_ids`
- Plus: `feature_ref`, `feature_title`, `feature_branch`, `repos`, `subissue_ids`, `active_subissue_ids`, `deferrals`, `merge_result`

```bash
STATE="<path>"
```

## Steps

Print a concise summary:

```
Feature:       <feature_ref> — <feature_title>
Branch:        <feature/<slug>>
Merged:        <yes: <merge sha> on <default> | no: <merge_result.reason>>
Repos:         <single | multi: repo1, repo2>

Sub-issues:
  shipped (commit on branch):
    - <owner>/<repo>#5  →  <sha>  (closed by the merge | open until merged)
    - <owner>/<repo>#6  →  <sha>  (closed by the merge | open until merged)
  resumed/skipped (already on branch from a prior run):
    - <owner>/<repo>#4  →  <sha>
  failed (recorded, not committed):
    - <owner>/<repo>#7  →  <reason>

Files changed (per repo):
  <repo1>: <git diff --stat first line vs the base branch>

Tests:         <PASS | FAIL — see logs>
```

If anything went sideways, include a **Warnings** section:

```
Warnings:
  - Push for <repo> rejected: <error>. Reconcile (pull/rebase the feature
    branch) and re-run /feature-work <feature_ref>.
  - Test suite failed in <repo>: see $TEST_LOG_DIR/<repo>.log
```

## The DEFER punch list (the collaborative handoff)

Read `deferrals` (plus any criteria marked deferred in `validate-success`) and print the punch list — what the autonomous run **intentionally left** for the user to finish together. This is the handoff from the ~90% to the ~10%, not a failure list:

```
Punch list — left for you (autonomous run can't decide these):
  - [#5] Tune the empty-state copy — subjective/visual call.
  - [#6] Verify the haptic on a real device — needs hardware.
  - [#7] Wire the prod API key — needs a secret I won't handle.
  - [#8] Submit the screenshots in App Store Connect — submission step.
```

If there were no deferrals, say so: "Nothing deferred — the full feature built autonomously." Keep each line scoped to a sub-issue and stated so the user can act on it cold.

## Suggested next step

**Merged:** say so plainly, with the merge SHA per repo, that the sub-issues and the feature closed, and whether the local default-branch checkout was fast-forwarded or left alone because it had uncommitted changes. Nothing is left unless the punch list says so.

**Not merged:** lead with `merge_result.reason` and what clears it:

- unshipped or failed sub-issues → re-run `/feature-work <feature_ref>` (shipped ones are skipped) after fixing what failed;
- deferred items → finish the punch list together, then re-run, and the merge happens at the end;
- conflict or red checks after updating from the default branch → resolve on the feature branch, then re-run;
- the project asks to merge by hand, or branch protection needs a PR → the branch is pushed and ready for the user.

If a push was rejected, call it out — that sub-issue's commit didn't reach the branch.

## Don'ts

- **Don't run `git push`** here. `commit-push` already pushed each sub-issue's commit to the feature branch.
- **Don't re-touch the sub-issues here.** `implement` / `commit-push` already commented and assigned them; summarize only reports.
- **Don't merge here, don't open a PR.** The `merge` step already decided.
- **Don't close any sub-issue.** They close on merge.
- **Don't bury the punch list.** It's the point of the handoff — make it prominent.

## Outputs

- Printed summary + punch list

## Outgoing edges

- → `terminal` (always — single outgoing edge)

Record the transition:

```bash
scripts/walk.sh transition --state "$STATE" --from summarize --to terminal
```

## Notes

- **Be specific in the summary.** "Tests: PASS" without the count is worse than "Tests: PASS (218 unit, 14 e2e)" when the numbers are easy to capture.
- **Surface every commit SHA and which sub-issue it ships.** The SHA + sub-issue ref is the audit trail for what's on the branch.
- **Make the punch list the headline of the handoff.** A clean defer-and-report is a successful run, not a half-finished one.
