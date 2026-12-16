# Meeting capture config

### Meeting capture (`meeting-capture` skill)
<!-- FILL IN: values for the meeting-capture skill. Delete this file to turn the skill off. Board writes use the board skill's own config (~/.claude/config/board.md). -->
- Meeting tool prefix: <mcp__your_recorder__> <!-- MCP tool prefix of your meeting recorder or transcription tool; the skill needs a tool that lists meetings by date and one that returns a meeting's transcript and summary -->
- Notes folder: <~/handoffs/> <!-- one notes file per meeting lands here as <slug>-<YYYY-MM-DD>.md -->
- Planned items: <the "To raise" lines of today's board row> <!-- where the items you plan to raise live; also checked: a prep file in the notes folder whose name matches the meeting -->
- Board row: <Session state block, else the board data source with Date = today> <!-- how today's board row is found; the data source is in ~/.claude/config/board.md -->
- Prep docs: <~/handoffs/*-prep*.md> <!-- optional glob or folder for meeting prep files -->
- Private meetings: <1:1, one on one, HR, performance, compensation> <!-- title or topic words that make a meeting private -->
- Manager: <Name> <!-- optional; any 1:1 with this person is private -->
- Partner speakers: <Partner A: Person X and Person Y; Partner B: Person Z> <!-- who carries messages to each external partner; the skill never proposes writing to a partner directly -->
- Reader model: <opus> <!-- model for the transcript reader sub-agent -->
