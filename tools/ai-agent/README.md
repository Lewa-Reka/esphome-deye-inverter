# Lewa Reka AI Agent

Reads open issues, pull requests and discussions and drafts answers with Claude Code. It runs in Docker, on your computer, only when you start it. **This version publishes nothing.**

## Set up

1. Docker with Compose. On Windows, turn on the WSL integration of your distribution in Docker Desktop.
2. A [GitHub App](https://github.com/settings/apps/new) without a webhook, installed only on this repository. Repository permissions: write for Contents, Issues, Pull requests and Discussions, read for Checks, Actions and Commit statuses.
3. Three files in `~/.config/lewa-reka-ai-agent/`, a folder only you can read (`chmod 700`, files `chmod 600`):
   - `app-id`: the App ID
   - `app.pem`: the private key of the App
   - `claude-token`: the output of `claude setup-token`
4. `./ai-agent build`

## Use

`./ai-agent status`, `./ai-agent --dry-run`, `./ai-agent --dry-run 169`, `./ai-agent test`.

Claude sessions count toward the limits of your Claude plan.

## What each step can reach

| Step | Network | Secrets |
|---|---|---|
| collect | GitHub | App key, used for a read-only token |
| agent | Anthropic, through a proxy with an allowlist | Claude token |
| show | none | none |
| test | none | none |

No step sees your home folder, your SSH keys or your GitHub login. Only `test` sees this folder, and there only `pv_inverter/` and `tests/`, read-only.
