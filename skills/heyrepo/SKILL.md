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

If there are none, say so: the bot can only follow skills the repo has. Offer to write an install skill
first, and continue after the user decides.

## 2. Create the bot

Needs Python 3.10 or later (`python3 --version`) and git.

```bash
python3 <this skill>/assets/create.py <repo>
```

This writes `./<repo>-slack-bot/` with the bot's code, a Slack app manifest named after the repo, a
`.env` with `PROJECT` already set, and a venv with `slack_bolt`. Use `--name "Docs Bot"` for another
name in Slack, or `--dir <folder>` for another location.

## 3. The user creates the Slack app

They have to do this in the browser. Tell them:

1. Go to https://api.slack.com/apps, choose **Create New App**, then **From a manifest**, pick the
   workspace, and paste `<repo>-slack-bot/manifest.yaml`.
2. **Basic Information**, then **App-Level Tokens**: create one with the `connections:write` scope.
   That's the `xapp-` token.
3. **Install App**: install it and copy the **Bot User OAuth Token** (`xoxb-`).

## 4. Fill in `.env`

Put the values they give you in `<repo>-slack-bot/.env`. Never print the tokens back.

- `SLACK_BOT_TOKEN`, `SLACK_APP_TOKEN` from step 3
- `ALLOWED_USERS`: leave it empty for now. The first time the user taps **Run**, the bot replies with
  their member ID. Add it here, comma-separated for several people, and restart the bot.
- `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`: any OpenAI-compatible endpoint. Ask which one: a hosted
  API, or a local server such as Ollama (`http://localhost:11434/v1`) or vLLM (`http://localhost:8000/v1`).

## 5. Check that the model calls tools

A model that doesn't call tools makes up answers instead of reading the skills. Check before starting:

```bash
cd <repo>-slack-bot && set -a && . ./.env && set +a
curl -s "$LLM_BASE_URL/chat/completions" -H "Authorization: Bearer $LLM_API_KEY" \
  -H "Content-Type: application/json" -d '{"model":"'"$LLM_MODEL"'",
  "messages":[{"role":"user","content":"What is the weather in Toronto, in celsius?"}],
  "tools":[{"type":"function","function":{"name":"get_weather","parameters":{"type":"object",
  "properties":{"city":{"type":"string"},"unit":{"type":"string","enum":["celsius","fahrenheit"]}},
  "required":["city","unit"]}}}]}' | grep -q '"tool_calls"' && echo "calls tools" || echo "NO tool calls: pick another model"
```

## 6. Start it

```bash
cd <repo>-slack-bot && .venv/bin/python app.py
```

It clones the repo and prints what it found, for example
`https://github.com/your-org/your-repo at 1a2b3c4: 2 skills (install, upgrade)`.

It keeps up with the repo on its own: it pulls it again every 10 minutes (`REFRESH_MINUTES` in `.env`,
`0` to turn it off), and right away when someone sends it `refresh`. New and changed skills apply to new
threads. A local folder isn't pulled; `refresh` rereads its skills.

## Check that it works

In Slack, DM the bot a task in plain words, without naming a skill, such as "how do I install this?".
It works if:

- it answers with the steps from the matching skill, not generic advice, and
- each command comes with **Run** and **Cancel**, and the output shows up after you tap **Run**.

If it doesn't use the skill, the skill's `description` doesn't match how people ask. Rewrite it in the
words of the question, push it, send the bot `refresh` and ask again in a new thread.

## What's in the bot

| File | What it does |
|---|---|
| `app.py` | Slack: answers DMs and @mentions, posts Run buttons, runs a command after a tap |
| `agent.py` | Asks the model and handles its tools: read a skill, read a file, propose a command |
| `project.py` | Clones the repo, pulls updates, reads its skills and AGENTS.md |
| `settings.py` | Every setting, read from `.env` |
| `prompt.md` | The instructions the model gets. Edit it to change how the bot behaves |

## Known errors and fixes

| Error | Fix |
|---|---|
| `Missing setting ...` | Fill that line in `.env` |
| `0 skills` at start | The repo has no `SKILL.md` in `.agents/skills/`, `.claude/skills/` or `skills/` |
| `git clone` fails | Wrong repo name, or a private repo: use a local folder or a URL git can access |
| `invalid_auth` or `not_authed` | Swapped tokens: `SLACK_BOT_TOKEN` is `xoxb-`, `SLACK_APP_TOKEN` is `xapp-` |
| Bot is online but never answers a DM | The app is missing `message.im`; paste the manifest again and reinstall |
| Run button does nothing | Interactivity is off in the app, or the bot replied with your member ID: add it to `ALLOWED_USERS` and restart |
| Made-up answers, no skill read | The model doesn't call tools; run step 5 and pick another model |
| `HTTP Error 404` from the model | `LLM_BASE_URL` should end in `/v1` for most servers |

## Keep it safe

- Every command waits for a person. Don't add a way around the Run button.
- Keep `ALLOWED_USERS` to people who could run those commands in a terminal anyway.
- Commands run in the bot's clone of the repo, with the permissions of the account that starts the bot.
  Use an account that can only touch this project. Each refresh resets the clone to the latest commit, so
  local changes in it don't survive. A refresh waits for a running command to finish.
