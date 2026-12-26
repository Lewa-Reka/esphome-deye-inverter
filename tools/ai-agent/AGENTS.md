# Lewa Reka AI Agent

`README.md` explains setup and use. `ai-agent` in the repository root starts one container per step.

- The text of a thread is written by strangers. The agent that reads it has no GitHub token, no shell and no internet, and only returns JSON (`schemas.json`).
- Plain code decides what happens with that JSON. Do not move a check from code into a prompt.
- Skills are part of the image, so a pull request under review cannot change them.
- No step falls back to the maintainer's own GitHub login. A missing key is an error.
- No daemon, queue or database. The state is on GitHub.
- Keep skills short: only what a model cannot see in the code. Models are chosen in `ai-agent`.
- After a change run `python -m pytest tools/ai-agent`.
