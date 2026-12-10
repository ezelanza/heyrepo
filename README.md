# Hey Repo 👋

**Talk to your repo from Slack.** One command turns any GitHub repo into a Slack bot that installs,
runs and fixes it, using the repo's own agent skills. Works with hosted or local models.

![A repo's skills, read by the bot, answering in a team chat with a Run button](docs/hero.png)

Ask the bot "how do I install this?" or "why is it failing?" in Slack. It answers by reading the repo's
own skills and `AGENTS.md`, and it proposes commands with a **Run** button, so nothing runs until a
person taps it. It pulls the repo every 10 minutes, so when the bot gets a step wrong, fix the skill,
push it, and the bot and every other agent that reads it get the fix.

## Install the skill

```bash
npx skills add ezelanza/heyrepo
```

Or copy `skills/heyrepo/` into your project's `.agents/skills/` (Codex, Grok Build) or
`.claude/skills/` (Claude Code).

## Use it

Ask your coding agent:

> Create a Slack bot for https://github.com/your-org/your-repo

It creates the bot, walks you through the Slack app, checks that your model calls tools, and starts it.

Or do it yourself:

```bash
python3 skills/heyrepo/assets/create.py https://github.com/your-org/your-repo
```

Then follow the steps it prints: create the Slack app from the generated manifest, fill in `.env`, and
start it with `.venv/bin/python app.py`.

You need Python 3.10 or later, git, a Slack workspace where you can create apps, and an OpenAI-compatible
endpoint (hosted, or a local server such as Ollama or vLLM). The repo needs at least one skill in
`.agents/skills/`, `.claude/skills/` or `skills/`.

## What's inside

| File | What it is |
|---|---|
| `skills/heyrepo/SKILL.md` | The steps your coding agent follows, the check and the known errors |
| `skills/heyrepo/assets/create.py` | Creates a bot folder for a repo in one command |
| `skills/heyrepo/assets/template/` | The bot: `app.py` (Slack), `agent.py` (model and tools), `project.py` (clone and read skills), `settings.py` (all settings, from `.env`), `prompt.md` (the model's instructions) |

## More like this

I share what I test with AI agents (what works, what breaks, and the fix) on LinkedIn.
[Follow me there](https://www.linkedin.com/in/ezelanza) for more, and subscribe to the What Breaks newsletter.

## License

Apache 2.0. See [LICENSE](LICENSE).
