# Local rules

Copy to `~/.claude/config/local-rules.md` on a machine that adds its own rules on top of the setup repo. Optional: without it every local item is reported as undeclared, and the lint uses its built-in limits. `setup-lint` and the `setup-audit` skill read it.

### Local rules (`setup-audit` skill)
<!-- FILL IN: one line per local skill, command, output style or rule. Name it as it is installed (folder or file name), say whether it adds or overrides, what it changes and why. An override changes a rule the repo sets; the audit checks it against the repo like any other rule. -->
- <my-skill>: addition, <what it does>. Why: <reason>
- <pr>: override, <which repo rule it changes and how>. Why: <reason>

### Lint (`setup-lint`)
<!-- Optional: change a limit. Leave out a line to keep the default shown. -->
- Session budget: 40000 <!-- bytes that load every session: your CLAUDE.md, the largest memory index, the active output style -->
- Index budget: 25000 <!-- bytes in one memory index -->
- Index line max: 350 <!-- characters in one memory index line -->
- Dated share: 0.3 <!-- share of a rules file's lines that may start with a date before it counts as a dated log -->
- Audit every days: 30 <!-- a full setup audit is due after this many days -->
- Audit after changes: 15 <!-- or after this many rule files changed since the last one -->
- Private names: <Company, Teammate Name> <!-- words that must never appear in the repo's skills, commands or styles -->
