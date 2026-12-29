# Lewa Reka AI Agent

Handles open issues, pull requests and discussions with Claude Code: it answers, asks for missing facts, and fixes what it can prove, as a pull request with a test. It reviews pull requests and merges its own when it is certain. It runs in Docker, on the maintainer's computer, only when started.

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
| `./ai-agent --loop [--old]` | repeats until every thread is merged, answered or left for you |
| `./ai-agent --ask [n]` | asks before everything that is published |
| `./ai-agent --dry-run [n]` | only shows the drafts |
| `./ai-agent fix 169` | writes the change now and opens the pull request |
| `./ai-agent adopt 148` | continues a pull request of somebody else on an own branch |
| `./ai-agent review [n]` | asks about drafts and reviews that were left |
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
| answer or question with a doubt | left for you |
| anything about safe mode, grid settings, register writes, renamed entities, jumps in history, closing a thread, releases, conflicting evidence | left for you; a fix may touch register writes and jumps in history, because it becomes a pull request |
| fix that needs a new minimum ESPHome version | left for you |

What the comment itself names as unknown, such as a missing firmware version, is shown with the draft and does not stop it. `report` lists the threads where that happened, so you can check them.

At the end it asks about everything that was left: `p` publishes, `e` opens the text in `$EDITOR`, `r` sends it back with a note, `f` turns it into a change of the code, `s` skips it.

A message that was dealt with gets the reaction 👀 of the App. The agent reads your comments as decisions, in issues and in pull requests; no command is needed. A comment that only talks to the reporter is left alone. `/agent fix` skips the question whether you want a change.

Only one agent runs at a time. What was handled is on GitHub. Unfinished drafts are in a Docker volume, a copy and a log of all sessions in `.agent/`. The output of a session that failed is in `.agent/sessions/`. Claude sessions count toward the limits of your Claude plan.

## Until everything is done

One run does one step for a thread: it opens a pull request, or reviews it, or works in the remarks. `./ai-agent --loop` goes on with the next step, up to 5 threads in a round, with 10 minutes between rounds for CI and other reviewers (`AGENT_PAUSE` in seconds). It asks nothing. What it may publish and merge is the same as without `--loop`.

It tries each state of a thread once; a new message or commit is a new state. Only a merge that waits for CI is tried again, after all other threads. It ends when nothing waits for it or the Claude limit is used up, and names what is left for you, also from earlier runs.

## Fixes

Whatever starts a fix, the steps are the same:

1. A session edits a copy of `main`. It has no shell and may only change packages, docs and tests.
2. `patch.py` takes the changed files and refuses everything else: other paths, `AGENTS.md`, the test tools, links, deletions, lost or skipped tests. In its own pull request the agent may rename or remove a test that is not on `main` yet.
3. `verify.py` runs all tests of the affected families in a container without network and secrets. A change of a package needs a test that fails on `main`. `entity_diff.py` compares every entity, and each difference must be declared.
4. If something is wrong, the session gets the result and tries again: Sonnet twice, then Opus. When only the declaration of a changed entity is missing, the same model gets one more try.
5. The App opens the pull request. It names every changed entity and the open doubts. `Fixes #169` closes the issue with the merge; when the change solves only a part of it, the text says `Refs #169` instead. With `--ask` you see the diff first.

When no version passes, the agent writes the last result into the thread, adds `needs-maintainer` and does not try again by itself. An answer that begins with `/agent` starts it again. With `--ask` nothing is written.

## Remarks on own pull requests

Open review threads on a pull request of the agent or of the maintainer are work for the next run, whoever wrote them, also findings of its own review. A session checks each remark against the code. What is right is corrected, tested and pushed, and the thread is resolved. What is wrong gets the reason as an answer in the thread, which stays open for you. What is right but belongs into a file the agent may not change is described and left to you. What only you can decide gets a question. Both add the label `needs-maintainer`.

Every answer begins with what it is: **Fixed**, **No change**, **Right, left for @Lewa-Reka** or **Question for @Lewa-Reka**. When something needs you, the agent also writes one comment that mentions you, with a numbered list of its questions and a list of what only you can change, each with a link. No such comment means that nothing waits for you. Otherwise it mentions you only when it needs a decision in an issue, or when a pull request waits for your merge.

In your pull requests the agent pushes to your branch, so pull before you go on. It leaves your title and text alone. A thread that you answered yourself is settled, unless you answered the agent or start with `/agent`. Keep a pull request as a draft while you work on it: drafts are not touched.

The session also gets `DECISIONS.md`: everything you wrote in the issue, the pull request and its review threads, also closed ones. The text you enter when you submit a review counts like a comment.

A review that ends with `pass` starts no new round for its own minor findings. They stay open in the pull request and do not stop a merge. Answer in the thread of one before the merge, and the agent corrects it. It does not read merged pull requests. A finding that belongs to no shown line has no thread and is only in the text of the review. When other remarks are open, it works in the minor findings together with them.

After three rounds without a message from you the agent stops. Each message from you starts three new rounds.

When remarks are left after the third round, or a review did not end with `pass` and no remark is open, the agent says so in one comment that mentions you and adds `needs-maintainer`.

## Reviews

Every open pull request gets a review for its newest commit, also from forks and from the maintainer; drafts are skipped. The session sees `main` and reads the change as data. Before that, `verify.py` compares the entities and looks for new tests that fail on `main`. Opus reviews changes in `pv_inverter/`, Sonnet the rest.

Open remarks of other reviewers are judged too. In pull requests of the agent and of the maintainer they are worked in. In others the agent answers whether a remark is right and what it recommends; the author changes the code.

## Continuing the work of somebody else

When you write in a pull request of somebody else that you want it in another form, for example as an optional package, the agent makes a branch `agent/<number>-…` from the newest `main`. The first commit is their change, with them as co-author. The changes you asked for come on top, tested like every fix. It opens a new pull request, writes to the author, and leaves the old one open. Such a pull request is never merged without you. `./ai-agent adopt 148` starts it by hand.

It does not work when the pull request conflicts with `main` or changes files the agent may not touch.

## Merging

The agent merges only its own pull requests and those of the maintainer, only the commit that was reviewed, and only when `gates.py` finds no reason against it:

- `CI result`, all other checks and commit statuses are green, and there is no conflict;
- packages and tests on `main` did not change since the branch was last updated;
- the review ended with `pass`, without a doubt, and no remark is open except minor findings of that review;
- only packages, docs and tests change, at most 150 lines without tests;
- a change in a package has a test that fails on `main`;
- no write, register, scale, unit, name of an entity or setting changes, no new register is read, and users notice nothing;
- safe mode and grid settings are not touched.

Otherwise it writes the reasons into its pull request and adds `needs-maintainer`; for yours it only prints them. Good pull requests of other people get the label too: merging them is always up to the maintainer, because the packages are code that runs on inverter controllers.

After a merge it asks in the issue for a test on a real inverter.

## Attachments

`collect` downloads up to 12 pictures and text files of a thread, only from GitHub and without a token: all of the first message, then the newest. The type is decided by the content, not by the name. Archives, spreadsheets and PDF files of users are not opened. The protocol PDF of this repository is turned into text for the session.

## The web

Sessions that answer, fix or review can search the web and read public pages: documentation, other repositories, forums. `web.md` lists good places and says what a source is worth: another project is a hint about a register, never proof. The pages used are listed in the evidence of the draft. A comment that links to anything but github.com, esphome.io or www.home-assistant.io is left for you.

`proxy.conf` lets only https to public addresses through, so a session cannot reach your router, your inverter or your computer, even through a name that points there. A session cannot log in anywhere and has no GitHub token. It reads GitHub like a visitor, at most 60 API requests an hour.

## What each step can reach

| Step | Network | Secrets | Volumes |
|---|---|---|---|
| collect | GitHub | App key, used for a read-only token | state, job |
| agent | public internet over https, through a proxy; no private addresses | Claude token | job |
| verify | none | none | state read-only |
| store | none | none | state, job read-only |
| show | none | none | state read-only |
| publish | GitHub | App key, used for a token with only the permissions the action needs | state read-only |
| test | none | none | none |

`managed-settings.json` is part of the image and a session cannot change it: no shell, no hooks, no MCP servers, no reading or writing outside its folder. Except for the test steps, the containers have a read-only file system.

No step sees your home folder, your SSH keys or your GitHub login. Only `test` sees this folder, and there only `pv_inverter/` and `tests/`, read-only.
