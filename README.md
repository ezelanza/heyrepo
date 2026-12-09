# project-slack-bot

An agent skill that teaches your coding agent to add a Slack bot to your project. The bot answers
"how do I install this?" or "why is it failing?" in Slack by reading your project's own skills and
`AGENTS.md`, and it proposes commands with a **Run** button, so nothing runs until a person taps it.

Your skills already tell agents how to run your project. This puts them to work for your team, and
every time the bot gets a step wrong, you fix the skill, so every agent that reads it gets the fix.

## Install the skill

```bash
npx skills add ezelanza/project-slack-bot-skill
```

Or copy `skills/project-slack-bot/` into your project's `.agents/skills/` (Codex, Grok Build) or
`.claude/skills/` (Claude Code).

## Use it

In your project, ask your coding agent:

> Add a Slack bot that runs this project.

The agent copies the bot, walks you through creating the Slack app, checks that your model calls tools,
and starts the bot. You need Python 3.10 or later, a Slack workspace where you can create apps, and an
OpenAI-compatible endpoint (hosted, or a local server such as Ollama or vLLM). Your project needs at
least one skill; if it has none, the agent offers to write one first.

## What's inside

| File | What it is |
|---|---|
| `skills/project-slack-bot/SKILL.md` | The steps your agent follows, the check and the known errors |
| `skills/project-slack-bot/assets/bot.py` | The bot, about 200 lines of Python on Bolt for Python |
| `skills/project-slack-bot/assets/manifest.yaml` | The Slack app manifest: Socket Mode, DMs and mentions |

## License

Apache 2.0. See [LICENSE](LICENSE).
