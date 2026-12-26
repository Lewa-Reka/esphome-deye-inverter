# Lewa Reka AI Agent

Reads open issues, pull requests and discussions and drafts answers with Claude Code. It runs in Docker, on the maintainer's computer, only when started. Nothing is published before the maintainer accepts it, except with `--auto`.

## Set up

1. Docker with Compose. On Windows, turn on the WSL integration of your distribution in Docker Desktop.
2. A [GitHub App](https://github.com/settings/apps/new) without a webhook, installed only on this repository. Repository permissions: write for Contents, Issues, Pull requests and Discussions, read for Checks, Actions and Commit statuses.
3. Three files in `~/.config/lewa-reka-ai-agent/`, a folder only you can read (`chmod 700`, files `chmod 600`):
   - `app-id`: the App ID
   - `app.pem`: the private key of the App
   - `claude-token`: the output of `claude setup-token`
4. `./ai-agent build`

## Use

| Command | What it does |
|---|---|
| `./ai-agent` | drafts answers for up to 5 waiting threads, then asks about each one |
| `./ai-agent 169 166` | the same for chosen threads |
| `./ai-agent --dry-run [n]` | only shows the drafts |
| `./ai-agent --auto [n]` | publishes what needs no decision, leaves the rest |
| `./ai-agent review [n]` | asks about drafts that `--auto` left |
| `./ai-agent report` | results and usage |
| `./ai-agent eval [model]` | compares models on closed cases, see `evals/README.md` |
| `./ai-agent status` | what waits, and for whom |
| `./ai-agent build` | after a change in `tools/ai-agent/` |
| `./ai-agent test [args]` | simulation tests in the container |

For each draft: `p` publishes, `e` opens it in `$EDITOR`, `r` sends it back with a note, `s` skips it.

A message that was dealt with gets the reaction 👀 of the App. A question for the maintainer gets the label `needs-maintainer`; an answer of the maintainer in that thread is enough to go on. In other threads a comment that starts with `/agent` calls the agent.

## What `--auto` may publish

`policy.py` decides, not the model. Published are questions to the maintainer, and answers or questions to a reporter without a doubt and without a protected topic: safe mode, grid settings, register writes, renamed or removed entities, jumps in history, the minimum ESPHome version, closing a thread, releases, conflicting evidence. A proposed fix always waits.

It starts after you published 10 answers in a row without edits (`--force` starts it earlier). An edited or skipped draft starts the count again. Without numbers it takes only messages written after its first start, at most 5 threads per run.

Drafts and a log of all sessions are in `.agent/`. Claude sessions count toward the limits of your Claude plan.

## Attachments

`collect` downloads up to 12 pictures and text files of a thread, only from GitHub and without a token: all of the first message, then the newest. The type is decided by the content, not by the name. Archives, spreadsheets and PDF files of users are not opened. The protocol PDF of this repository is turned into text for the session.

## What each step can reach

| Step | Network | Secrets | Volumes |
|---|---|---|---|
| collect | GitHub | App key, used for a read-only token | state, job |
| agent | Anthropic, through a proxy with an allowlist | Claude token | job |
| store | none | none | state, job read-only |
| show | none | none | state read-only |
| publish | GitHub | App key, used for a token for this kind of thread | state read-only |
| test | none | none | none |

No step sees your home folder, your SSH keys or your GitHub login. Only `test` sees this folder, and there only `pv_inverter/` and `tests/`, read-only.
