# Working on this repo

These rules are for changes to this repo itself. This file is not installed: the user-level starter that `install.sh` copies to `~/.claude/CLAUDE.md` is `claude-md/CLAUDE.md.template`.

- A change to an instruction file (an output style, command, skill, plugin hook text, the template or a config example) gets a prompt audit before the PR. Run `/claude-api prompt-audit <paths>` on the changed files and on the files that refer to them, and fix what it finds in the same PR. If that skill is not available, run `/self-review implementation` on the diff, with rules that repeat or contradict a rule in another file as its focus.
- Each rule lives in one file, and other files point to it. A rule stated twice drifts apart over time, and a model reads both copies literally.
- When a change touches a skill, command, script or plugin, check the lines in README.md and SETUP.md that describe it, and update them in the same PR. Most past drift in this repo was a description that no longer matched the file.
- Run `python3 -m unittest discover -s bin/tests` before pushing, plus the tests next to anything else you changed (`skills/project-status/tests`, a plugin's `tests/*.test.sh`). This repo has no CI, so a local run is the only one. `bin/tests` includes `test_prompt_hygiene.py`, which checks for em-dashes and en-dashes, dead paths and broken section references.
- Keep everything generic, as the top of SETUP.md describes. Plugin changes need a version bump, as each plugin's README explains.
