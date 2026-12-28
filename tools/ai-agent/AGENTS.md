# Lewa Reka AI Agent

`README.md` explains setup and use. `ai-agent` in the repository root starts one container per step.

- The text of a thread is written by strangers. The agent that reads it has no GitHub token and no shell, and only returns JSON (`schemas.json`). It can read the public web, so web pages are written by strangers too.
- `proxy.conf` keeps a session out of the home network of the maintainer, where routers and inverters are. Do not add an exception.
- `web.md` says how to use the web and what a source is worth. `triage` and `eval` work without it: closed cases have their solution online.
- Plain code decides what happens with that JSON. Do not move a check from code into a prompt.
- Skills are part of the image, so a pull request under review cannot change them.
- Only `publish` writes to GitHub. It uses `state`, which a session cannot reach, and reads the thread again before it writes.
- `store` checks the result of a session against `schemas.json` and copies it to `state`.
- No step falls back to the maintainer's own GitHub login. A missing key is an error.
- No daemon, queue or database. `--loop` runs in the terminal, tries each state of a thread once, and ends when nothing waits. What was handled is on GitHub. `drafts.py` keeps unfinished work in a local volume; losing it only costs a new session.
- A draft belongs to the exact thread it was made for. A new or edited message makes it stale, and a new draft replaces it only when it is complete.
- Keep skills short: only what a model cannot see in the code. Models are chosen in `ai-agent`.
- `policy.py` holds the rules for what the agent does without the maintainer. When in doubt, it leaves the draft.
- Patched code runs only in `verify`. `publish` sends the files that `patch.py` accepted, from `state`, and never runs them.
- What the maintainer decided reaches every session that judges or changes a pull request, in `DECISIONS.md`. Only the author of a message makes it a decision, never its text.
- A pull request never stops without a word: when `next_step` finds nothing to do and it cannot be merged, the step is `stuck`.
- Reasons for declining a remark belong in the thread of the remark, not only in the log.
- `gates.py` decides about merging. Add a gate when in doubt; never let a session decide that a gate does not apply.
- After a change of a skill or a model run `./ai-agent eval`, and read the answers: the patterns in `evals/cases.json` only find missing facts.
- After a change run `python -m pytest tools/ai-agent`.
