# Writing voice config

### Writing voice (`write-as-zack` skill)
<!-- FILL IN: optional. A page the skill fetches for live voice rules; delete the bullet to run on the skill's built-in rules. -->
- Voice page: <URL>

<!-- OPTIONAL: rules for messages (Slack, DMs, email, chat replies, replies on your own PRs). PR review comments follow the reviewing-prs skill instead. For messages, the length, detail and tone rules here win over the voice page and the skill's defaults. Delete this section to fall back to the voice page, then the skill's defaults (under 25 words for a reply, under 35 for anything else, hard cap 50). -->
## Short and casual by default

### Length
- Reply, ack or review ask: under 25 words.
- Anything else: 1 to 2 sentences, under 35 words.
- Hard cap: 50 words, except for the skill's named exceptions.
