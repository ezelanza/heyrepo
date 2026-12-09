---
name: project-slack-bot
description: Create a Slack bot that installs, runs, checks and fixes this project by reading the project's own skills and AGENTS.md, with a Run button before any command. Use when asked to add a Slack bot, control the project from Slack, or let a team operate the project from chat.
---

# Add a Slack bot that runs this project

The bot reads the project's `AGENTS.md` and the name and description of each skill in `.agents/skills/`
or `.claude/skills/`. When a question matches a skill, it opens that `SKILL.md` and follows it. It
proposes commands with a **Run** button, and nothing runs until an allowed person taps it.

Work in the user's project. Copy the files from this skill's `assets/` folder; don't rewrite them from
memory.

## Prerequisites

Check each one and stop with a clear message if one is missing:

- Python 3.10 or later: `python3 --version`
- A Slack workspace where the user can create apps (ask them; you can't check this).
- An OpenAI-compatible chat endpoint with a model that calls tools. Ask which one: a hosted API, or a
  local server such as Ollama (`http://localhost:11434/v1`) or vLLM (`http://localhost:8000/v1`).
- At least one skill in `.agents/skills/` or `.claude/skills/`. If the project has none, offer to
  write the first one (install and check) before you build the bot. The bot is only as good as the
  skills it reads.

## Steps

1. **Copy the bot into the project:**
   ```bash
   mkdir -p slack-bot
   cp <this skill>/assets/bot.py <this skill>/assets/manifest.yaml slack-bot/
   python3 -m venv slack-bot/.venv
   slack-bot/.venv/bin/pip install slack_bolt
   ```
   Add `slack-bot/.venv/` and `slack-bot/.env` to `.gitignore`.

2. **Name the bot.** In `slack-bot/manifest.yaml`, set `display_information.name`,
   `bot_user.display_name` and `description` to the project's name.

3. **Have the user create the Slack app** (they have to do this in the browser):
   1. Go to https://api.slack.com/apps, choose **Create New App**, then **From a manifest**, pick the
      workspace and paste `slack-bot/manifest.yaml`.
   2. **Basic Information**, then **App-Level Tokens**: create a token with the `connections:write`
      scope. That's the `xapp-` token.
   3. **Install App**: install it to the workspace and copy the **Bot User OAuth Token** (`xoxb-`).
   4. Find their Slack member ID: profile, then **⋮**, then **Copy member ID**.

4. **Write `slack-bot/.env`** with the values the user gives you. Never print the tokens back.
   ```bash
   SLACK_BOT_TOKEN=xoxb-...
   SLACK_APP_TOKEN=xapp-...
   PROJECT_DIR=..            # the project root, relative to slack-bot/
   ALLOWED_USERS=U012ABCDEF  # who may tap Run, comma-separated
   LLM_BASE_URL=https://api.openai.com/v1
   LLM_API_KEY=...
   LLM_MODEL=...
   ```

5. **Check that the model calls tools** before you start the bot. A model that answers with plain text
   here will make up answers instead of reading the skills.
   ```bash
   cd slack-bot && set -a && . ./.env && set +a
   curl -s "$LLM_BASE_URL/chat/completions" -H "Authorization: Bearer $LLM_API_KEY" \
     -H "Content-Type: application/json" -d '{"model":"'"$LLM_MODEL"'",
     "messages":[{"role":"user","content":"What is the weather in Toronto, in celsius?"}],
     "tools":[{"type":"function","function":{"name":"get_weather","parameters":{"type":"object",
     "properties":{"city":{"type":"string"},"unit":{"type":"string","enum":["celsius","fahrenheit"]}},
     "required":["city","unit"]}}}]}' | grep -q '"tool_calls"' && echo "calls tools" || echo "NO tool calls: pick another model"
   ```

6. **Start the bot:**
   ```bash
   cd slack-bot && set -a && . ./.env && set +a && .venv/bin/python bot.py
   ```
   It prints how many skills it found, for example `3 skills from /home/me/myproject: install, check, upgrade`.

## Check that it works

In Slack, send the bot a direct message with a task in plain words, without naming a skill, for example
"how do I install this?". It works if:

- it answers with the steps from the matching skill, not generic advice, and
- any command comes with **Run** and **Cancel** buttons, and the output appears after you tap **Run**.

If it doesn't use the skill, the skill's `description` doesn't match how people ask. Rewrite it in the
words of the question, restart the bot and ask again.

## Known errors and fixes

| Error | Fix |
|---|---|
| `0 skills from ...` | `PROJECT_DIR` is wrong, or the skills aren't in `.agents/skills/<name>/SKILL.md` |
| `invalid_auth` or `not_authed` | Swapped tokens: `SLACK_BOT_TOKEN` is `xoxb-`, `SLACK_APP_TOKEN` is `xapp-` |
| Bot is online but never answers a DM | Event subscriptions are missing `message.im`; re-paste the manifest and reinstall |
| Run button does nothing | Interactivity is off in the app settings, or the user isn't in `ALLOWED_USERS` |
| Answers are made up and no skill is read | The model doesn't call tools; rerun step 5 and pick another model |
| `HTTP Error 404` from the model | `LLM_BASE_URL` must end in `/v1` for most servers |

## Keep it safe

- Every command waits for a person. Don't add a way around the Run button.
- Keep `ALLOWED_USERS` to the people who could run the commands in a terminal anyway.
- The bot runs commands with the permissions of the account that starts it. Use an account that can
  only touch this project.
