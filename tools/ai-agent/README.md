# Lewa Reka AI Agent

Handles open issues, pull requests and discussions with Claude Code: it answers, asks for missing facts, and fixes what it can prove, as a pull request with a test. It runs in Docker, on the maintainer's computer, only when started. Merging stays with the maintainer.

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
| `./ai-agent` | handles up to 5 threads that are new since its first start |
| `./ai-agent --old` | the same, older threads too |
| `./ai-agent 169 166` | the same for chosen threads |
| `./ai-agent --ask [n]` | asks before everything that is published |
| `./ai-agent --dry-run [n]` | only shows the drafts |
| `./ai-agent fix 169` | writes the change now and opens the pull request |
| `./ai-agent review [n]` | asks about drafts that were left |
| `./ai-agent status` | what waits, and for whom |
| `./ai-agent report` | results and usage |
| `./ai-agent eval [model]` | compares models on closed cases, see `evals/README.md` |
| `./ai-agent build` | after a change in `tools/ai-agent/` |
| `./ai-agent test [args]` | simulation tests in the container |

## What it does by itself

`policy.py` decides, not the model:

| Draft | What happens |
|---|---|
| answer, or question to a reporter | published |
| question to the maintainer | published with the label `needs-maintainer` |
| fix with a proven cause | written, tested, opened as a pull request, and the reporter gets the link |
| doubt, safe mode, grid settings, register writes, renamed entities, jumps in history, releases, conflicting evidence | left for you |

At the end it asks about everything that was left: `p` publishes, `e` opens the text in `$EDITOR`, `r` sends it back with a note, `f` turns it into a change of the code, `s` skips it.

A message that was dealt with gets the reaction 👀 of the App. Answer a `needs-maintainer` question with a normal comment, and the next run goes on. In other threads a comment that starts with `/agent` calls the agent, and `/agent fix` asks for a change.

Only one agent runs at a time. What was handled is on GitHub. Unfinished drafts are in a Docker volume, a copy and a log of all sessions in `.agent/`. Claude sessions count toward the limits of your Claude plan.

## Fixes

Whatever starts a fix, the steps are the same:

1. A session edits a copy of `main`. It has no shell and may only change packages, docs and tests.
2. `patch.py` takes the changed files and refuses everything else: other paths, `AGENTS.md`, the test tools, links, deletions, lost or skipped tests.
3. `verify.py` runs all tests of the affected families in a container without network and secrets. A change of a package needs a test that fails on `main`. `entity_diff.py` compares every entity, and each difference must be declared.
4. If something is wrong, the session gets the result and tries again: Sonnet twice, then Opus.
5. The App opens the pull request. It names every changed entity and the open doubts. `Fixes #169` closes the issue with the merge; when the change solves only a part of it, the text says `Refs #169` instead. With `--ask` you see the diff first.

## Remarks on its own pull requests

Open review threads and comments on a pull request of the agent are work for the next run, whoever wrote them. A session checks each remark against the code. What is right is corrected, tested and pushed, and the thread is resolved. What is wrong gets the reason as an answer in the thread, which stays open for you. What only you can decide gets a question and the label `needs-maintainer`.

After three rounds on one pull request the agent stops and leaves the rest to you.

## Attachments

`collect` downloads up to 12 pictures and text files of a thread, only from GitHub and without a token: all of the first message, then the newest. The type is decided by the content, not by the name. Archives, spreadsheets and PDF files of users are not opened. The protocol PDF of this repository is turned into text for the session.

## What each step can reach

| Step | Network | Secrets | Volumes |
|---|---|---|---|
| collect | GitHub | App key, used for a read-only token | state, job |
| agent | Anthropic, through a proxy with an allowlist | Claude token | job |
| verify | none | none | state read-only |
| store | none | none | state, job read-only |
| show | none | none | state read-only |
| publish | GitHub | App key, used for a token with only the permissions the action needs | state read-only |
| test | none | none | none |

No step sees your home folder, your SSH keys or your GitHub login. Only `test` sees this folder, and there only `pv_inverter/` and `tests/`, read-only.
