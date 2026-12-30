# Setup audit lanes

Each lane is one read-only review agent. Read only your own lane below plus "Every lane". You change no file.

## Every lane

- Inputs from your prompt: the setup repo path (or none), the inventory of installed files, the lint JSON path. Read the files yourself. Do not re-report what the lint already failed.
- Read the installed copy and, when the repo exists, the repo copy. A file in the install that is not in the repo is a local rule: allowed. It is an override only when it changes a repo rule, and an override is fine only when `~/.claude/config/local-rules.md` lists it.
- The standard is the `## Keeping these rules clean` and `## Which rule wins` sections of the user's CLAUDE.md (or of the repo's `claude-md/CLAUDE.md.template` when the user's file lacks them), plus the "What lives where" section of `SKILL.md` next to this file.
- In settings files, never quote a value. Say a secret-looking value exists and where.
- Report at most 15 findings, most harmful first. One line each: `KIND path:line[, path:line] - what is wrong. Fix: <the change>`. Kinds: CONTRADICTION (two rules that cannot both be followed), DUPLICATE (one rule in two places, even worded the same), STALE (points at something gone or describes old behaviour), GAP (a rule a procedure needs that no file states), WRONG LAYER (a rule in the wrong home), SIZE (text that loads every session and could move or shrink), RISK (an outward-facing or hard-to-undo action the looser of two readings allows).
- A fix deletes or merges. Never propose a third rule to settle two.
- End with a 3-line verdict: cohesive or not, the biggest problem, the first fix.

## Lane A: how the assistant writes and talks

Scope: output styles (and which is active), writing-voice config and skills, document and review skills, the communication parts of CLAUDE.md, plugin session text about wording, and memories about tone or format.

Look for: two sources that rank differently for the same kind of writing; a banned word or shape in one file that another file asks for; length limits that disagree; formatting rules (dashes, headings, call-outs, lists) that disagree between chat, documents and messages; an output style that overrides a rule it should defer to; examples that break the rule they illustrate.

## Lane B: when it asks, decides, sends, merges and delegates

Scope: the Always ask list and question rules in CLAUDE.md, standing-yes config, skills and commands that post, send, merge, push, run in production or dispatch agents, plugin hooks and their session text, and memories that grant or limit a yes.

Look for: any place that allows a send, post, merge, production run or force push that the Always ask list keeps with the user (RISK); a merge path other than the one merge rule; two ask formats; a standing yes written somewhere other than config; dispatch rules (model, worktree, report format) that disagree between a skill and the plugin; a memory that loosens a skill or a script check.

## Lane C: structure

Scope: every memory folder and its index, the layer each rule lives in, repo versus install, local-rules.md, and the bytes that load every session (the lint JSON has the numbers).

For wrong-layer findings, read the map first when `~/bin/setup-map` exists: `~/bin/setup-map --local` prints which rule wins, which skill uses which, and every local item with its layer. Without it, work from the inventory.

Look for: a rule held in memory that a skill now holds (make the memory a pointer); company, person, channel or ticket details in a generic file (move them to config or memory; a personal voice skill naming its owner is the one allowed exception); a dated log of one-off rules instead of edited rules; an installed file that is an edited copy of a repo file (drift: upstream or restore); a local override with no line in local-rules.md (give the exact line to add); a memory index line that repeats its file instead of pointing to it; what could leave the every-session load.
