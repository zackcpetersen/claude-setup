---
name: tech-doc-gate
description: Required for every new document before it is shared, moved to a shared library or called ready. Use when writing, reviewing, shortening, cleaning up or about to share a plan, quarterly goals, roadmap, TDD, design doc, proposal, pod update or write-up that a manager, stakeholder, teammate or another team will read - and whenever asked if such a document is ready to share or send, or after a reader says it reads like notes, minutes or an AI summary.
---

# Tech doc gate

A document for a manager or stakeholder is the author's position: what we will do, in what order, what we will not do, and what it costs. It is not a record of the conversations that led there.

**"Ready to share" means a critical reader would sign it. It does not mean the wording is clean.**

The gate is required for every new document, not only the ones someone asks to have reviewed: run it before a document is shared, moved to a shared library or called ready. A document that has not passed stays marked Draft.

Any request on such a document - "clean it up", "make it shorter", "check it's ready", "I made minor changes" - is a sign-off request. Answer the sign-off question first, then the request as worded.

## The gate

Run all four steps before calling a document ready, or before it goes to anyone.

1. **Two-sentence test.** After one cold read, write two sentences: what will exist by the end date, and how anyone would check. If you cannot, the document is not ready. Say so and stop polishing.
2. **Cold readers.** Dispatch fresh reviewers that have not seen the conversation. The session that wrote or edited the document never signs it off. Give them the document and the reader's role, not your opinion of it.
   - Always: a critical reader in the real reader's seat ("you must sign this and defend it to your own boss").
   - When the document commits people to work: a capacity reader that sizes each commitment from the real tickets and from how long comparable past work took. If there are no tickets or history to read, it checks the author's own numbers add up, and the missing sizes become author's calls.
   - Run the readers in the foreground and wait for their reports in the same turn. Each reader also writes its report to a file you name in its brief, so a report that fails to come back can still be read.
   - A reader that returns nothing is run again; the gate is not passed without its report. When a reader's verdict and the checks disagree, the stricter one stands.
3. **Checks.** Run the table below. Quote the line for every miss.
4. **Verdict.** Reply in the shape under "What the review reply is".

## Checks

| Area | The document passes when |
|---|---|
| Position | Priorities are ranked. At least one thing is named as not being done. It says what gives first when two commitments collide. |
| Position | The document states the author's position in at least 3 places ("we will", a trade-off chosen, not listed). The user's voice config decides first or third person (first person when it says nothing). |
| Commitments | Every commitment has an outcome, one owner, a date and a "done when" an outsider could verify. No empty, "to set", "to fill", "proposed" or "to confirm" cells. |
| Commitments | Everything named in the goal, the vision or the timeline has its own commitment. Anything the reader asked to be added is filled in, not stubbed. |
| Amount | Demand and supply are both stated in person-weeks. Supply is net of on-call, leave, work already in flight and a share for unplanned work taken from last period. Any claimed pace is backed by a measured count. |
| Asks | Each ask of the reader is one they can plausibly grant, with what is needed and by when. Asks unlikely to happen are cut, or the plan says how it works without them. |
| Not minutes | No statement is credited to a person with a date or a meeting. No header names a meeting. The reader is never quoted back to themself. |
| Not minutes | No working notes: decided or action-item blocks, strikethroughs, question-and-answer logs, questions for teammates, "as of" stamps. Those live on a separate notes page. |
| Not minutes | Work from the period that already ended is not in the plan's table. |
| Questions | Every question left in the document is a real ask of this reader. Each other question was first looked up at its source (the ticket, the thread, the code, the calendar); what the source answers is written as a fact, and what it cannot goes to its owner before sending, not onto the page. |
| One truth | Each project is described in one place. Every date, target, count, status and owner matches everywhere it appears. |
| Skim | The reader gets what they need in 2 minutes. There is no word cap: length is judged by whether each line earns its place. Each point is stated once, short and to the point, punchline first. Nothing is repeated, padded or over-explained, and technical detail the reader does not need to decide is left out. A plan still has 5 sections or fewer and 1 table. A TDD or design doc can be longer, but the first screen holds the decision, the cost and the ask. |
| Skim | Terms the reader uses daily are not defined. Sections exist because this reader needs them, not because a template has them. Bullets do not all open with a bold label. |

## What the review reply is

1. **Verdict, first line.** One of: "Would sign", "Would sign with these changes", "Not a plan yet" (or "not a design yet"). Never "ready after small edits" while a Position, Commitments or Amount check fails.
2. **The two sentences** from step 1, or the reason they could not be written.
3. **The author's calls**, as questions: priorities, owners, dates, what to cut. These are never invented or filled in by the reviewer.
4. **Fixes the reviewer can make**: contradictions, stale lines, notes to move, length.
5. The request as worded (shorter, cleaner), last.

## Writing or rewriting

- Start from the position, not the material. Write the two sentences and the ranked priorities first, then add only what supports them.
- A page that grew over weeks from meetings and other people's inputs is working notes. Do not trim it into a plan. Write the plan fresh, and link the notes page.
- Teammates' open questions and unfilled sections are settled before sending, or leave the document.
- If the author's notes state a call (an owner, a date, a cut), use it. If they do not, put a visible `[Author: ...]` marker in the draft, hand it back as "not ready - N calls needed" with the calls listed, and do not send. A draft with a marker in it is never ready.
- Voice comes from the author's own voice guide when one exists. For documents sent to a manager this skill wins over it on two points: do not spell out terms the reader uses daily, and do not add a map of the document.

## After the reader pushes back

Feedback like "reads like an AI summary", "what are we actually committing to" or "this is a lot" is a symptom of a failed gate, not a list of edits. Answer the named points, then rerun the whole gate before anything goes back. Patching only the lines the reader named leaves the cause in place.

## What each kind of document must let the reader do

| Document | The reader can |
|---|---|
| Quarterly or project plan | Say what ships, in what order, what is cut, and hold the author to it |
| TDD or design doc | Approve or reject one chosen design, knowing the cost, the main risk and the alternative that was turned down |
| Proposal | Say yes or no to one specific ask |
| Status or pod update | See what changed, what is at risk and what is needed from them |

## Red flags - stop and run the gate

| Thought | Reality |
|---|---|
| "They only asked me to clean it up" | The question underneath is "can I send this". Answer that first. |
| "They said the changes were minor" | The gate runs on the document, not on the size of the last edit. |
| "They are waiting to send it" | A miss with the reader costs more than a 15-minute review. |
| "I wrote most of it, I know it holds up" | The writer cannot be the cold reader. Dispatch one. |
| "The contradictions are fixed, so it is ready" | Consistent notes are still notes. Check Position and Amount. |
| "I will fill the owner and date so the row is complete" | Those are the author's calls. Ask. |
| "The reader named three problems and all three are fixed" | Rerun the whole gate. |
