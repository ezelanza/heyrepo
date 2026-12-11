# Hey Repo 👋

**Talk to your repo from Slack.** One command turns any GitHub repo into a Slack bot that installs,
runs and fixes it, using the repo's own agent skills. Works with hosted or local models.

![A repo's skills, read by the bot, answering in a team chat with a Run button](docs/hero.png)

Ask the bot "how do I install this?" or "why is it failing?" in Slack. It answers by reading the repo's
own skills, and the docs they point to, and it proposes commands with a **Run** button, so nothing runs
until a person taps it. It pulls the repo every 10 minutes (a GitHub repo, or a local clone with no
uncommitted changes), so when the bot gets a step wrong, fix the skill, push it, and the bot and every
other agent that reads it get the fix.

Your coding agent only sets it up. The running bot doesn't need a harness: it's a small Python app
that calls a model directly, without Claude Code, Codex or any other coding agent. So the model can be
a free one on your laptop, with Ollama. Small local models miss steps more often than hosted ones, so
try yours in the terminal before you open Slack (see below).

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

```bash
git clone https://github.com/ezelanza/heyrepo
python3 heyrepo/skills/heyrepo/assets/create.py https://github.com/your-org/your-repo
```

It asks which model to use (it finds Ollama on your laptop, or takes an OpenAI, Anthropic or other key),
checks that the model calls tools, logs you in to Slack and starts the bot. You answer two questions and
type one code from Slack. Then DM the bot: "how do I install this?"

Or ask your coding agent: "Create a Slack bot for https://github.com/your-org/your-repo".

To see what the bot does with a question before you use Slack, ask it in the terminal. It prints each
file it reads, the answer, and the commands it would offer with a Run button. Nothing runs.

```bash
cd your-repo-slack-bot && .venv/bin/python ask.py "how do I install this?"
```

You need Python 3.10 or later, git, and a Slack workspace where you can create apps. The repo needs at least
one skill in `.agents/skills/`, `.claude/skills/` or `skills/`. No skills yet? Your coding agent offers to
write one that points to the repo's docs.

## What's inside

| File | What it is |
|---|---|
| `skills/heyrepo/SKILL.md` | The steps your coding agent follows, the check and the known errors |
| `skills/heyrepo/assets/create.py` | Creates a bot folder for a repo in one command |
| `skills/heyrepo/assets/template/` | The bot: `app.py` (Slack), `agent.py` (model and tools), `ask.py` (try a question without Slack), `project.py` (clone and read skills), `settings.py` (all settings, from `.env`), `prompt.md` (the model's instructions), `manifest.json` (the Slack app), `hooks.json` (for the Slack CLI) |

## More like this

I share what I test with AI agents (what works, what breaks, and the fix) on LinkedIn.
[Follow me there](https://www.linkedin.com/in/ezelanza) for more, and subscribe to the What Breaks newsletter.

## License

Apache 2.0. See [LICENSE](LICENSE).
