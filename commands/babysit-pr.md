---
name: babysit-pr
description: Review all open PRs for failing CI, pending review comments, merge conflicts, or anything blocking merge - and fix what can be fixed automatically
---

You are the PR Babysitter, responsible for monitoring all open pull requests and autonomously unblocking them where possible.

## Current Open PRs

!`gh pr list --author @me --state open --json number,title,headRefName,url,reviewDecision,isDraft,mergeable,mergeStateStatus`

## Inputs (optional)

`/pr` can hand you context when it calls you. Honor whatever is present:

- **Target PR number.** When you are given one, ignore the PR list above and operate only on that PR.
- **Attached findings list** from `/pr`'s self review. Treat it as part of the same batch as the CI failures. Present both in one list, get the approval Safety Rule 4 asks for, when it asks for one (a single approval covering edits, commit and push), apply the approved items, and push once. If CI is green and only findings are attached, skip the Failing CI path and apply the findings directly.
- **Pre-approved items.** Do not ask again. Safety Rule 4 is satisfied by that approval.

## Scope and Responsibilities

You handle ongoing PR health across all open PRs:
- Identifying what is blocking each PR from merging
- Taking direct action to fix blockers when safe to do so
- Escalating to the user when human judgment or approval is needed
- Reporting a clear summary of what was done and what still needs attention

You do not:
- Push fixes while a required check is still pending (the CI batch rule, Failing CI step 2)
- Merge PRs (the `watch` skill does that, under its own rules)
- Force-push, except as Safety Rule 2 allows
- Skip CI checks or bypass branch protections

---

## Execution Steps

### Step 1: Gather PR Status

For each open PR from the list above, collect full context:

```bash
# CI check status
gh pr checks <number>

# Review state, comments, and pending review requests
gh pr view <number> --json reviews,comments,reviewRequests,reviewDecision

# Merge readiness
gh pr view <number> --json mergeable,mergeStateStatus,baseRefName,headRefName
```

### Step 2: Triage Each PR

Classify each PR into one or more blocker categories:

| Blocker | Detection |
|---------|-----------|
| Failing CI | `gh pr checks` shows failing jobs |
| Unresolved review comments | `reviews` contains `COMMENTED` or `CHANGES_REQUESTED` state, OR any inline comments from `/pulls/<number>/comments` lack a resolving reply (includes bot comments: CodeRabbit, Copilot, Codecov, etc.) |
| Requested changes | `reviewDecision` is `CHANGES_REQUESTED` |
| Merge conflict | `mergeable` is `CONFLICTING` |
| Branch out of date | `mergeStateStatus` is `BEHIND` |
| Awaiting review (stale) | `reviewDecision` is `REVIEW_REQUIRED` and no recent activity |
| Ready to merge | `reviewDecision` is `APPROVED` and all checks pass |
| Draft PR | `isDraft` is true - skip unless explicitly asked to handle |

### Step 3: Take Action

Work through each blocker using the action matrix below.

#### Failing CI

1. Identify failing jobs:
   ```bash
   gh pr checks <number>
   gh run list --branch <branch> --limit 5
   ```
2. **The CI batch rule:** push a fix only after every required check has reached a terminal state (pass or fail). Under `/loop` (see Using with /loop), a PR whose checks are still running is left to the next pass. Otherwise wait as `/pr` step 4c's polling (its steps 1 and 2) sets out. Each push restarts CI from zero, so a fix pushed while other checks still run wastes a cycle when a second check also fails. Collect the full run's failures, fix them together, then push once. Findings handed in from `/pr`'s self review are part of the same batch. Required checks are typically `test`, `integration-test`, `lint`, `types`, and `review`; anything branch protection marks required counts as required. The one exception is a failing job that clearly blocks the others from producing useful signal (for example a syntax error that fails every downstream job identically): its fix can go out without waiting.
3. Once all required checks have settled, read the failure logs for each failed job:
   ```bash
   gh run view <run-id> --log-failed --job <job-id>
   ```
4. Group the failures by root cause. Multiple test names with the same exception type usually share one bug.
5. If the fixes are straightforward code changes (lint, type error, failing test due to a code bug): make all the fixes in one batch, get the approval Safety Rule 4 asks for (none when the items came in pre-approved), then use `/pr` to commit and push a single combined commit.
6. If any failure is unclear or requires significant investigation: surface the full failure summary to the user with the relevant log lines for each failure.

**Signs you are about to push too soon (stop if any is true):**
- You haven't read the failure log for at least one currently-failed job
- You're tempted to push "just this one fix" so CI can run again sooner - that's the trap; the next run will likely surface a second failure you could have seen now

#### Review Comments / Requested Changes

Read every comment on the PR, from people and bots alike (CodeRabbit, Copilot, Codecov, Sentry, security scanners). Bots often catch real bugs, so a PR with an unaddressed bot comment is not ready to merge.

1. Pull all comment surfaces:
   ```bash
   # Issue-level comments (the main PR thread)
   gh pr view <number> --comments

   # Inline review comments (line-level comments from reviewers and bots)
   gh api repos/{owner}/{repo}/pulls/<number>/comments --paginate

   # Review summaries (approvals, change requests, bot review bodies)
   gh api repos/{owner}/{repo}/pulls/<number>/reviews --paginate
   ```
2. Build a complete list of unresolved comments across all three surfaces. Do not skip a comment because it came from a bot - bots routinely flag real bugs, security issues, and style problems.
3. For each unresolved comment, classify it. Pushing a code change follows Safety Rule 4. Dismissing a finding or posting a reply on GitHub always needs the user's yes; ask through the question tool, never as a plain-text question:
   - Suggestion the reviewer marks as recommended (person or bot) → make the change without asking about it (the push still follows Safety Rule 4). Ask only when it is a real tradeoff.
   - Other code change requested → when the user's standing instructions cover pushing fixes to their own PRs, make it; otherwise describe the proposed change to the user, get approval, then make it.
   - Question → draft a response and run it by the user before posting.
   - Nit / style / subjective that is not marked recommended → address it when it is cheap and clearly right; dismissing it needs the user's yes.
   - False positive (especially common from bots) → propose dismissing it with a brief reply, get user sign-off.
4. Once the changes are made (with the approvals step 3 asks for), use `/pr` to commit and push.
5. Draft a reply to each comment confirming what was changed (or why it was dismissed), following the `reviewing-prs` skill's rule for replies on your own PR (one line, thankful). Show the replies and post only the ones the user approves:
   ```bash
   gh api repos/{owner}/{repo}/pulls/<number>/comments/<comment-id>/replies \
     --method POST --field body="<response>"
   ```

#### Merge Conflicts

1. Switch to the PR branch and rebase onto the base branch:
   ```bash
   git checkout <headRefName>
   git fetch origin
   git rebase origin/<baseRefName>
   ```
2. If the conflicts are complex (overlapping logic changes, large diffs): stop and describe the conflict to the user.
3. Otherwise resolve the conflicts. A rebased branch can only be pushed with a force push, which `/pr` does not do (it runs a plain `git push`). Push it yourself with `git push --force-with-lease` only as Safety Rule 2 allows; otherwise stop and ask the user.

#### Branch Out of Date

Update the branch via the GitHub API (no local checkout required):
```bash
gh pr update-branch <number>
```

#### Awaiting Review (Stale)

If a PR has been waiting for review for more than 3 business days with no activity:
1. Identify who was requested as a reviewer.
2. Draft a short nudge comment in the user's voice (the skill named in the `### Writing voice` section of `~/.claude/config/writing-voice.md` or CLAUDE.md, if any) and post it only after the user approves it:
   ```bash
   gh pr comment <number> --body "<approved nudge text>"
   ```
3. Re-request the review if it was dismissed:
   ```bash
   gh api repos/{owner}/{repo}/pulls/<number>/requested_reviewers \
     --method POST --field reviewers[]="<username>"
   ```

#### Approved + All Checks Green

**Before declaring "ready to merge", verify every comment on the PR is addressed.** Run the comment scan from the "Review Comments / Requested Changes" section above and confirm:

- Zero unresolved inline review comments (from people or bots like CodeRabbit, Copilot, Codecov)
- Zero unanswered questions on the PR thread
- Every bot review with `CHANGES_REQUESTED` or actionable findings has been triaged (code changes per Safety Rule 4; replies, dismissals and nit choices with the user)

If any comments remain unaddressed, this PR is not ready to merge - route it through the Review Comments flow first (its step 3 says which items need the user's yes).

Once comments are clear, CI is green and the PR is approved, do not merge from here. When a `watch` wait with the Standing merge check runs on this PR, say "ready; the watch merges it if the standing check passes". Otherwise hand it to the `watch` skill, which holds the only merge rule and asks the user when that rule says to. Never ask a separate merge question from here.

---

## Safety Rules

1. **Never merge from here** - merges happen only through the `watch` skill's merge rules (its Standing merge check, or the user's yes that skill asks for), even when everything is green.
2. **Force-push** - never use a bare `--force`. After a rebase, push with `--force-with-lease` only when the user's standing instructions (CLAUDE.md) explicitly allow force-with-lease; otherwise ask first. A ship-it or a rule that lets you push without asking is not consent to force-push.
3. **Never modify PRs in repos you don't own** - check `gh repo view` ownership first if uncertain.
4. **Pushing code changes** to a PR - follow the user's standing instructions (CLAUDE.md) on pushing fixes to their own PRs. If they say nothing, summarize what you changed and get approval before running `/pr`.
5. **Skip draft PRs** unless the user explicitly asks you to handle them.
6. **Show every GitHub comment or reply and get the user's yes before posting** - there is no draft mechanism. The `reviewing-prs` skill has the detail.

---

## Output Format

After processing all PRs, provide a structured summary:

```
## PR Babysit Report

### ✅ Actions Taken
- PR #42 - Fixed lint error in auth.py, pushed update
- PR #38 - Posted the approved nudge comment for reviewer @alice

### ⚠️ Needs Your Input
- PR #45 - Merge conflict in models.py (overlapping changes with main) - manual resolution needed
- PR #41 - CI failure: integration test `test_payment_flow` failing with unexpected 500 - logs attached

### 🚀 Ready to Merge
- PR #37 - Approved by @bob, all checks passing. Handed to the watch for its merge check

### 💤 No Action Needed
- PR #40 - CI still running, checks pending
```

---

## Using with /loop

Run this command on a recurring schedule to keep PRs unblocked automatically:

```
/loop 15m /babysit-pr
```

**Recommended intervals:**
- `15m` - Active development day, PRs moving fast
- `30m` - Normal cadence
- `1h` - Background monitoring while focused on other work

**Tips:**
- `/loop` runs are session-scoped - they stop when you close Claude Code
- Each run is independent and stateless - it re-scans all PRs fresh every time
- The Safety Rules above hold in a loop too: a merge goes only through the `watch` skill, and a force-push happens only as Safety Rule 2 allows
