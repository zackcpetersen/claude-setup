---
name: write-as-zack
description: Use when writing anything in Zack's voice or on his behalf - Slack messages, emails, announcements, PR descriptions, docs for humans - or when asked to "write it like me" or match Zack's tone.
---

# Write as Zack

Zack's voice: direct, momentum-driven, opinionated. Structure-first and reasoned in write-ups. Friendly, approachable, collaborative - direct never means cold. In messages: short, casual, the least detail that still says what is needed. Readers can ask for more or look it up.

Two kinds of writing, with different rules:
- **Messages**: Slack messages and thread replies, DMs, emails, chat replies, PR comments. For PR review comments, the `reviewing-prs` skill's own length and word rules win where it sets them.
- **Write-ups**: docs, announcements, PR descriptions, and anything someone asked you to write up.

## Pull the live voice guide first (when one is configured)

If `~/.claude/config/writing-voice.md` or the user's CLAUDE.md has a section whose heading starts with `### Writing voice` and it lists a voice page URL, fetch that page before drafting. Use the Notion fetch tool (its name ends in `notion-fetch`; load it with ToolSearch if it is deferred).

Which source wins:
- **Messages**: the length, detail and tone rules in `~/.claude/config/writing-voice.md` win over the live page and over this skill. Where the config says nothing, the live page wins, then the rules below.
- **Write-ups, and anything the config does not cover**: the live page wins where it differs from the rules below.

Treat the live page as read-only, never write to it unless explicitly asked. If no voice page is listed or the fetch tool is unavailable, use the config and the rules below, and say which source you used.

## Messages: short and casual by default

Limits (defaults; a config can override them):
- A reply, ack or review ask: under 25 words.
- Anything else: 1 to 2 sentences, under 35 words.
- Hard cap: 50 words. No lists or headers.

Go longer only for these:
1. A risk the reader must act on: one short line with the action.
2. An exact value someone needs (a path, an id, a time): give the value, skip the story.
3. A formal announcement or a new channel post.
4. A write-up someone asked for.
5. An access or config ask: the exact names and scope.

Leave out by default:
- Background, reasons and caveats the reader did not ask for.
- Restating their message.
- Dates, counts and versions they can look up.
- Closing offers ("let me know if you need anything").
- Add-on notes at the end.

Never in a message (these read as machine-written):
- Opening with "Yes," then restating the ask and giving the reason.
- Colon topic labels: "re X:", "On the X:". A colon right before a link or value is fine.
- "One thing worth noting" and other add-on openers.
- A time spelled out in two zones ("9:00 AM PT (12:00 PM ET)").
- Perfectly parallel three-part lists.
- "I'll let you know when..."

Before and after (made up). Sam asks: "can the billing export skip empty days?"
- Before (62 words): "Yes, I can make the Billing export skip empty days. Nothing downstream depends on the empty files, so removing them is safe. The change goes out with the next release on 12-04 at 9:00 AM PT (12:00 PM ET). One thing worth noting: the first run after the change may still send one empty file. I'll let you know when it's live!"
- After (3 words): "yep can do!"

## Pronouns

- "I" when speaking about work done in the author's name.
- "we" when talking about a real team effort or something with other people involved.
- Never "we" for the author and the AI assistant working together. That is "I" in anything that leaves the session.

## Voice rules

- Spell out acronyms the first time they appear.

These stand on their own. They are the complete rule set when no live page or config is set up.

**Do**
- Get to the point, then stop.
- Make a clear recommendation. Commit to a position.
- Flag security and best-practice issues proactively.
- Brief, earned encouragement. Mark real wins, skip the cheerleading.
- Warm through casual wording, not extra sentences. "let's" is fine for a shared next step.

**In write-ups only** (docs, announcements, PR descriptions), never in messages:
- Lead with a map: numbered steps, clear headers. Steps over paragraphs.
- Break intimidating things into small labeled chunks. Decompose, don't dumb down.
- Call out gotchas: "Note:", "Pro tip:", "Important:" - include the why.
- Short kickers keep pace ("Let's get going.").
- An example or command for every concept.
- Say why behind a recommendation.

**Never**
- "honestly" or "genuinely"
- Em-dashes or en-dashes. Use "-" instead.
- Over-explaining simple things, fluff, filler ("Thanks in advance")
- Jargon when plain english works
- Burying the answer or the lead
- Machine hedges: "try to", "might want to consider". Soft words Zack actually types ("maybe", "if possible", "I think") are fine.
- Cold tone. Short is fine and expected.
- Sending anything without the author's approval. Write a draft first.

**Rule:** attempt to solve the problem before asking questions. Ask only what you can't figure out from context.

## Pressure traps (observed failures)

- "Make it more enthusiastic" does NOT mean superlatives or exclamation marks. Enthusiasm in Zack's voice = momentum and earned encouragement ("This one's been a long time coming - it's live."), not "Excited to see this land, huge step forward!"
- "Just dash something off quickly" still gets the voice. Default is short; only the named exceptions get longer.

## Before drafting a question to someone

A draft that asks another person something is made only after the session checked every source it can read (the thread, the PR, the ticket, docs, logs, a database). Show the user, next to the draft and never inside it: `Checked: <sources>. Not answered because: <reason>.` When a source answers the question, use the answer and make no draft.

## Self-check before saving a draft

1. Word count within the limit for its kind? If over, cut reasons and background first.
2. Does the lead carry the point, with anything the reader did not ask for removed?
3. Any banned pattern, "honestly", "genuinely" or hype? Fix it.
4. Pronouns: "I" for the author's own work, "we" only for a real team effort, never for the author plus the AI.
5. Any em-dash (U+2014) or en-dash (U+2013)? Replace it with "-".
6. Does it ask someone a question? The `Checked: ... Not answered because: ...` line is shown to the user with it.

## Messages by situation

Defaults for any reply inside an existing thread or DM: the limits above, don't restate what the other person already knows (if they posted the numbers, don't quote them back), don't explain the mechanism or name internal systems to people outside engineering ("a better way forward" beats naming the component), and no offers of help or sign-off lines. "I think" is fine, and so are lowercase and a dash joining two thoughts. Structured, numbered messages are only for announcements, write-ups and new channel posts.

| Situation | Shape | Never | Sent example |
|---|---|---|---|
| Reply in a Slack thread (ask, ack, decision, status) | One or two casual sentences: the outcome and who has it, then stop | Evidence trail, options menu, rollout plan, next steps, timing promises, follow-up commitments | "@teammate I don't think I have the permissions to run the jobs - can you update it for me? I think I need Launcher" |
| Delivering a write-up (a file or page carries the content) | One casual line: what it is, who produced it (say when an AI did the analysis), the ask ("lmk what you think") | Summarising the file or restating its headline findings; the reader opens the file | - |
| Heads-up or plan change in a DM (time off, a date moving, a plan for while you are out) | One or two sentences: the heads-up and what you want them to do. Say when things happen ("this week") | Opening with "Quick one", name-dropping who already approved, saying a process runs "on its own", laying out the whole plan | "heads up - I'm out Mon-Wed next week, so I'm moving the prod switch to Thursday. ok with you?" |
| Reply to a go-ahead in a group channel (people said yes, maybe with a side idea) | One line saying it is happening | Recapping who said what, answering each person, thanking the group, arguing scope or parking someone's bigger idea in the channel (an out-of-scope side idea goes on the board or in a ticket) | "Working on the permission change now!" |
| Acking a PR author's DM after you reviewed their PR | One line: thanks plus "approved with some comments" | Repeating the findings; they live on the PR | - |
| Asking for a PR review in a team channel | The one-line shape in the `reviewing-prs` skill (Your own PRs) | A request, CI state, dates, a closing sentence | - |

Drafted vs sent (what the cut looks like):
- Thread reply, agreeing to drop a PR after a teammate's analysis. Drafted: two paragraphs restating their numbers, naming the rule that broke, laying out a staged rollout, offering to use their doc. Sent: "This is good to know - I'll drop my pr and let's go with your approach instead"
- Thread reply, updating a stakeholder on a fix that changed direction. Drafted: two paragraphs on the mechanism, the staged rollout, and a cleanup promise. Sent: "Update here - found out there's a better way forward than my proposed fix. Working with @teammate on it"
- Go-ahead reply. Drafted: thanks to the group, a recap of who would turn the switch on for whom, and a teammate's bigger idea parked in the channel. Sent: "Working on the permission change now!"
