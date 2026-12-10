# Hey Repo 👋

**Talk to your repo from Slack.** One command turns any GitHub repo into a Slack bot that installs,
runs and fixes it, using the repo's own agent skills. Works with hosted or local models.

![A repo's skills, read by the bot, answering in a team chat with a Run button](docs/hero.png)

Ask the bot "how do I install this?" or "why is it failing?" in Slack. It answers by reading the repo's
own skills and `AGENTS.md`, and it proposes commands with a **Run** button, so nothing runs until a
person taps it. It pulls the repo every 10 minutes, so when the bot gets a step wrong, fix the skill,
push it, and the bot and every other agent that reads it get the fix.

Your coding agent only sets it up. The running bot doesn't need a harness: it's a small Python app
that calls a model directly, without Claude Code, Codex or any other coding agent. So the model can be
a free one on your laptop, with Ollama.

## Install the skill

```bash
npx skills add ezelanza/heyrepo
```

Or copy `skills/heyrepo/` into your project's `.agents/skills/` (Codex, Grok Build) or
`.claude/skills/` (Claude Code).

Working on Hey Repo itself? Just clone it. `.agents/skills/heyrepo` and `.claude/skills/heyrepo` link to
`skills/heyrepo/`, so your coding agent loads the skill as soon as it opens the repo. `AGENTS.md` has the
layout, the check to run and the rules.

## Use it

Ask your coding agent:

> Create a Slack bot for https://github.com/your-org/your-repo

It creates the bot, asks which model to use, checks that it calls tools, then creates the Slack app and
starts the bot with the Slack CLI. All you do in Slack is send one login message.

Or do it yourself:

```bash
python3 skills/heyrepo/assets/create.py https://github.com/your-org/your-repo
```

Then put the model in `.env`, and your Slack user ID in `ALLOWED_USERS` (`slack auth list` shows it after
you log in once with `slack login`). Start it with the [Slack CLI](https://docs.slack.dev/tools/slack-cli),
which creates and installs the Slack app and passes the bot its tokens:

```bash
cd your-repo-slack-bot && slack run
```

Without the CLI, create the app from `manifest.json` at https://api.slack.com/apps, put its tokens in
`.env`, and start it with `.venv/bin/python app.py`.

You need Python 3.10 or later, git, a Slack workspace where you can create apps, the Slack CLI (your
coding agent installs it if you say yes), and a model that calls tools. The bot runs on your laptop; the
model can run there too with Ollama, or be a hosted API such as OpenAI or Anthropic. Your coding agent
asks which. The repo needs at least one skill in
`.agents/skills/`, `.claude/skills/` or `skills/`.

## What's inside

| File | What it is |
|---|---|
| `skills/heyrepo/SKILL.md` | The steps your coding agent follows, the check and the known errors |
| `skills/heyrepo/assets/create.py` | Creates a bot folder for a repo in one command |
| `skills/heyrepo/assets/template/` | The bot: `app.py` (Slack), `agent.py` (model and tools), `project.py` (clone and read skills), `settings.py` (all settings, from `.env`), `prompt.md` (the model's instructions), `manifest.json` (the Slack app), `hooks.json` (for the Slack CLI) |

## More like this

I share what I test with AI agents (what works, what breaks, and the fix) on LinkedIn.
[Follow me there](https://www.linkedin.com/in/ezelanza) for more, and subscribe to the What Breaks newsletter.

## License

Apache 2.0. See [LICENSE](LICENSE).
