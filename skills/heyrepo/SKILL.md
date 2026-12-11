---
name: heyrepo
description: Create a Slack bot for a repo, so people can ask it to install, run, check or fix the project from Slack. The bot reads the repo's own skills and AGENTS.md, and asks for a Run tap before any command. Use when asked to create a bot for a repo, add a Slack bot to a project, or control a project from Slack.
---

# Hey Repo: create a Slack bot for a repo

The user gives you a repo; you create a bot that works with it. The bot clones the repo, reads its
`AGENTS.md` and the skills in `.agents/skills/`, `.claude/skills/` or `skills/`, and answers questions in
Slack by following the matching skill. It proposes commands with a **Run** button, and nothing runs until
an allowed person taps it.

Everything is created by `assets/create.py` in this skill. Don't write the bot from memory.

## 1. Find out which repo

Ask for the repo if the user didn't say. Any of these works:

- a GitHub link: `https://github.com/your-org/your-repo`
- or the short form: `your-org/your-repo`
- a local folder, such as the repo you're working in now

Then check that it has at least one skill:

```bash
ls <folder>/.agents/skills/*/SKILL.md <folder>/.claude/skills/*/SKILL.md <folder>/skills/*/SKILL.md 2>/dev/null
```

If there are none, say so: the bot can only follow skills the repo has. Offer to write them first, and
continue after the user decides. If the user agrees:

- Write as few skills as the docs need, usually one: a skill for using the project that points to the docs
  index (`llms.txt`, `docs/README.md` or the README's docs list) and says to follow the page for the task.
  Development is usually covered by `AGENTS.md` or `CONTRIBUTING.md` already; don't add a skill for it.
- Add only the rules an agent needs that the docs don't cover, such as: start a server detached and poll its
  health check, never run `sudo`, never put a token in a command. Don't copy commands from the docs into
  the skill: the docs stay the source of truth, and a copy goes stale.

## 2. Create the bot

Needs Python 3.10 or later (`python3 --version`) and git.

There are two ways. Offer both and let the user pick:

- **The user runs the guided setup** (fastest for them). Give them this line to run in their own terminal
  (in Claude Code they can type it after `!`). It asks which model, checks it, logs in to Slack and starts the
  bot, so steps 3 to 6 happen there and you skip to "Check that it works":
  ```bash
  python3 <this skill>/assets/create.py <repo>
  ```
- **You do it for them.** You can't answer its questions, so write only the folder, then do steps 3 to 6:
  ```bash
  python3 <this skill>/assets/create.py <repo> --no-setup
  ```

This writes `./<repo>-slack-bot/` with the bot's code, a Slack app manifest (`manifest.json`) named
after the repo, the Slack CLI hooks (`.slack/hooks.json`), a `.env` with `PROJECT` already set, and a venv
with `slack_bolt` and Slack's CLI hooks. Slack allows at most 35 characters in a name, so a long repo name
is shortened to its last part (`applications.ai.intel-inference` becomes `intel-inference bot`). Use
`--name "Docs Bot"` for another name in Slack, or `--dir <folder>` for another location.

## 3. The user chooses the model

This is the user's decision. Stop and ask; don't pick one for them, and don't reuse the key or model of
the agent you're running in: the bot needs its own.

Explain first: the bot runs on the machine that starts it, usually their laptop, and the commands it
proposes run there too. It only answers while that machine is on and the bot is running. The model is
the only part that can live somewhere else.

Also say: you, the coding agent, are only needed for this setup. The running bot doesn't need a harness:
it's a small Python app that calls the model directly, without Claude Code, Codex or any other coding
agent. A local model with Ollama is enough. Then give these options:

| Option | Good for | What they need | `.env` values |
|---|---|---|---|
| **On the laptop, with Ollama** | Free, nothing leaves the laptop | Ollama from https://ollama.com, about 8 GB of free memory, then `ollama pull qwen3:8b` | `LLM_BASE_URL=http://localhost:11434/v1`, `LLM_API_KEY=ollama`, `LLM_MODEL=qwen3:8b` |
| **Hosted, OpenAI** | Best answers, nothing to install; paid per use | An API key from https://platform.openai.com/api-keys | `LLM_BASE_URL=https://api.openai.com/v1`, the key, a model from their account that supports tool calling |
| **Hosted, Anthropic** | Best answers, nothing to install; paid per use | An API key from https://console.anthropic.com | `LLM_BASE_URL=https://api.anthropic.com/v1`, the key, a current Claude model |
| **Their own server** (vLLM, a company gateway) | Their team already runs one | Its URL, key and model name | The URL, usually ending in `/v1` |

Say what changes: with a hosted model, the questions and the repo files the bot reads go to that
provider. A small local model is slower and misses steps more often. Step 5 checks whichever they pick.

If they choose Ollama and it isn't installed, tell them to install it from https://ollama.com, then run
`ollama pull qwen3:8b` for them.

## 4. Fill in `.env`

Put the values in `<repo>-slack-bot/.env`. Never print keys back. Keep comments on their own lines: the
Slack CLI reads `.env` too, and a comment after a value becomes part of it.

- `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` from step 3
- `ALLOWED_USERS`: you fill it in step 6, after the Slack login.
- Leave `SLACK_BOT_TOKEN` and `SLACK_APP_TOKEN` empty: `slack run` in step 6 passes them to the bot.

## 5. Check that the model calls tools

A model that doesn't call tools makes up answers instead of reading the skills. The bot checks this
itself every time it starts, and stops with `Model check failed: ...` if the model answers in plain text.
To check before you create the Slack app, run:

```bash
cd <repo>-slack-bot && set -a && . ./.env && set +a
curl -s "$LLM_BASE_URL/chat/completions" -H "Authorization: Bearer $LLM_API_KEY" \
  -H "Content-Type: application/json" -d '{"model":"'"$LLM_MODEL"'",
  "messages":[{"role":"user","content":"What is the weather in Toronto, in celsius?"}],
  "tools":[{"type":"function","function":{"name":"get_weather","parameters":{"type":"object",
  "properties":{"city":{"type":"string"},"unit":{"type":"string","enum":["celsius","fahrenheit"]}},
  "required":["city","unit"]}}}]}' | grep -q '"tool_calls"' && echo "calls tools" || echo "NO tool calls: pick another model"
```

Calling tools isn't enough: a small model can still skip the skills or ignore the writing rules. Ask the bot
a real question in the terminal, without Slack, and read what it did:

```bash
cd <repo>-slack-bot && .venv/bin/python ask.py "how do I install this?"
```

It prints each tool call, the answer, and the commands it would offer with a Run button. Nothing runs. To
compare models, put another one in front: `LLM_MODEL=qwen3:8b .venv/bin/python ask.py "..."`. If the answer
doesn't follow the skill, pick another model.

## 6. Create the Slack app and start the bot

The Slack CLI does this: it creates the app from `manifest.json`, installs it, and starts the bot with
its tokens. The user only sends one message in Slack. Do every other part yourself.

**Find the CLI.** Use `~/.slack/bin/slack` if it exists, or `slack` on the PATH if
`slack _fingerprint` prints `d41d8cd98f00b204e9800998ecf8427e`. If neither, ask the user once whether
you may install it with Slack's script, and run it only if they say yes:

```bash
curl -fsSL https://downloads.slack-edge.com/slack-cli/install.sh | bash
```

**Log in.** Skip this if `slack auth list` already shows the workspace they want.

1. Run `slack login --no-prompt`. It prints `/slackauthticket <ticket>` and exits.
2. Tell the user to send that line as a message in any channel of the workspace. Slack shows them a
   short code.
3. Ask them for the code, then run `slack login --ticket <ticket> --challenge <code>`. A ticket works
   once and expires in a few minutes: if Slack says there was an error, make a new one and give it to
   them right away.

**Allow the user to tap Run.** `slack auth list` shows their `User ID` (`U...`). Put it in
`ALLOWED_USERS` in `.env`. Add other people's IDs, comma-separated, only if the user asks.

**Start the bot.** Get the team ID from `slack auth list`, then run this in the background and keep it
running:

```bash
cd <repo>-slack-bot && slack run --team <team_id>
```

The first run creates the app (Slack adds `(local)` to its name) and installs it. If the workspace is
part of an Enterprise organization, the CLI stops and lists the workspaces to grant: ask the user which,
then run it again with `--org-workspace-grant all` or `--org-workspace-grant <workspace ID>`. If the
workspace needs an admin to approve new apps, tell the user; that part can't be automated.

The CLI reinstalls the app when `manifest.json` changes, and restarts the bot when one of its own `.py`
files changes (not the repo's: `.slack/hooks.json` limits the watch).

**Without the CLI** (they said no, or can't install it), the user creates the app in the browser:

1. Go to https://api.slack.com/apps, choose **Create New App**, then **From a manifest**, pick the
   workspace, and paste `<repo>-slack-bot/manifest.json`.
2. **Basic Information**, then **App-Level Tokens**: create one with the `connections:write` scope.
   That's the `xapp-` token, for `SLACK_APP_TOKEN`.
3. **Install App**: install it and copy the **Bot User OAuth Token** (`xoxb-`), for `SLACK_BOT_TOKEN`.

Put both in `.env`, never print them back, and start it with `cd <repo>-slack-bot && .venv/bin/python app.py`.
Leave `ALLOWED_USERS` empty: the first time the user taps **Run**, the bot shows their member ID (and prints
`Run tapped by U...`). Add it and restart the bot.

On start, the bot clones the repo and prints what it found, for example
`https://github.com/your-org/your-repo at 1a2b3c4: 2 skills (install, upgrade)`.

It keeps up with the repo on its own: it pulls it again every 10 minutes (`REFRESH_MINUTES` in `.env`,
`0` to turn it off), and right away when someone sends it `refresh`. New and changed skills apply right
away, also in open threads. A local folder that is a git clone is pulled too, but only when it has no uncommitted changes and
its branch can fast-forward; otherwise the bot leaves it as it is, keeps its current skills, and the log
says why (`Not pulling ...`). Ask it "did you refresh?" and it answers from its own state: when it
last pulled, the commit, and why a pull was skipped.

## Check that it works

In Slack, DM the bot a task in plain words, without naming a skill, such as "how do I install this?".
It works if:

- 👀 shows up on the message right away: the bot got it. Then moving dots (●○○) appear **in a thread**
  under the message while the model works, and turn into the answer when it's done (a minute or more with a
  small local model),
- it answers with the steps from the matching skill, not generic advice: the answer first, in a few short
  lines, with bold and code rendered (no `**` or stray `bash` lines), and
- each command comes with **Run** and **Cancel**. After you tap **Run**, the message shows
  `still going, 0m 20s` and the last output lines while it runs, then the full result.

If it doesn't use the skill, the skill's `description` doesn't match how people ask. Rewrite it in the
words of the question, push it, send the bot `refresh` and ask again in a new thread.

## What's in the bot

| File | What it does |
|---|---|
| `app.py` | Slack: answers DMs and @mentions, posts Run buttons (also for commands the model pasted in its answer), runs a command after a tap. Saves each thread in `.threads/`, so a restart doesn't make it forget |
| `agent.py` | Asks the model and handles its tools: read a skill, read a file or list a folder, search the files, propose a command. Answers a repeated call without spending a step, and prints each call to the log |
| `ask.py` | Asks the bot one question in the terminal, without Slack, and prints what it did |
| `project.py` | Clones the repo or uses a local folder, pulls updates (a local clone only when it's clean), reads its skills, and notes whether it has an AGENTS.md |
| `settings.py` | Every setting, read from `.env` (the Slack tokens come from `slack run`) |
| `manifest.json` | The Slack app: name, permissions, events |
| `.slack/hooks.json` | Tells the Slack CLI to start `app.py` with the bot's venv, and which files to watch |
| `prompt.md` | The instructions the model gets, including how to write answers. Edit it to change how the bot behaves or writes |

## Known errors and fixes

| Error | Fix |
|---|---|
| Answers show `**`, or a `bash` line before commands | The bot was created by an older Hey Repo: copy `app.py` and `prompt.md` from `assets/template/` into the bot folder |
| Answers are long, guess, or list options nobody asked for | Tighten "How to write the answer" in `prompt.md`. Small local models follow it less well than hosted ones |
| `I stopped after too many steps` | The model kept calling tools; the log shows each call (`Tool: ...`). Small local models do this most: try a bigger or hosted model, or raise `MAX_STEPS` in `.env` |
| `Remote branch # ... not found`, or a setting with a comment in it | A comment is on the same line as a value in `.env`; move it to its own line |
| `Missing setting ...` | Fill that line in `.env`. For the Slack tokens, start it with `slack run` instead |
| `slack login` says the ticket is invalid or expired | Tickets work once: run `slack login --no-prompt` again for a new one |
| `0 skills` at start | The repo has no `SKILL.md` in `.agents/skills/`, `.claude/skills/` or `skills/` |
| `git clone` fails | Wrong repo name, or a private repo: use a local folder or a URL git can access |
| `invalid_auth` or `not_authed` | Swapped tokens: `SLACK_BOT_TOKEN` is `xoxb-`, `SLACK_APP_TOKEN` is `xapp-` |
| No 👀 on messages, `Couldn't add 👀` in the log | The app is missing `reactions:write`: restart `slack run`, or paste `manifest.json` again and reinstall |
| Bot is online but never answers a DM | The app is missing `message.im`: restart `slack run`, or paste `manifest.json` again and reinstall |
| Run button does nothing | Interactivity is off in the app, or the bot replied with your member ID: add it to `ALLOWED_USERS` and restart |
| `Model check failed: ... answered in plain text` | The model doesn't call tools; pick another one (step 3). `CHECK_MODEL=no` starts anyway |
| `I couldn't reach the model` or `Model check failed: Couldn't reach` | The model server isn't running, or `LLM_BASE_URL` is wrong |
| `The model returned HTTP 401` | Wrong `LLM_API_KEY` |
| `The model returned HTTP 404` | `LLM_BASE_URL` should end in `/v1` for most servers, or `LLM_MODEL` is misspelled |
| Answers forget the start of a long thread | A thread keeps its last 30 messages (`MAX_HISTORY`); start a new thread for a new task |
| `Stopped after 900 seconds` | The command ran past `COMMAND_TIMEOUT`; raise it in `.env` for long installs |

## Keep it safe

- Every command waits for a person. Don't add a way around the Run button.
- Keep `ALLOWED_USERS` to people who could run those commands in a terminal anyway.
- `.threads/` in the bot folder holds each conversation, including command output. It stays on that machine; delete it to clear the bot's memory.
- Commands run in the bot's clone of the repo, with the permissions of the account that starts the bot.
  Use an account that can only touch this project. Each refresh resets the clone to the latest commit, so
  local changes in it don't survive. A refresh waits for a running command to finish.
