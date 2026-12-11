# AGENTS.md

Hey Repo is an agent skill that creates a Slack bot for any repo. The bot reads the repo's own skills and
`AGENTS.md`, answers in Slack, and runs a command only after an allowed person taps **Run**.

## Layout

- `skills/heyrepo/` holds the real files: `SKILL.md`, `assets/create.py` (writes the bot folder),
  `assets/setup_wizard.py` (the guided setup create.py runs in a terminal) and the bot template in
  `assets/template/`.
- `.agents/skills/heyrepo` and `.claude/skills/heyrepo` are symlinks to `skills/heyrepo/`, so Codex,
  Grok Build and Claude Code load the skill when they open a clone of this repo. Edit `skills/heyrepo/`;
  never copy files into the links.
- `docs/hero.py` draws `docs/hero.png`, the README image.

## Check a change

```bash
python3 -m py_compile skills/heyrepo/assets/*.py skills/heyrepo/assets/template/*.py
python3 skills/heyrepo/assets/create.py https://github.com/ezelanza/heyrepo --dir /tmp/heyrepo-check --no-install
rm -rf /tmp/heyrepo-check
```

The first line must print nothing. If `python3.10` is installed, run the first line with it too: the bot
supports Python 3.10, and newer syntax (such as nested double quotes in f-strings) breaks it. The second must print `Created` with the folder (`/private/tmp/heyrepo-check` on macOS) and the next steps.

## Rules

- Never add a way to run a command without a person tapping **Run**.
- In `.env` and `env.example`, comments go on their own line. The Slack CLI reads `.env` too, and a comment
  after a value becomes part of the value.
- Every setting lives in `settings.py` and comes from `.env`. Don't hardcode tokens, repos, models or limits.
- When the code changes, update `skills/heyrepo/SKILL.md` (steps, checks, known errors) and `README.md` in
  the same commit.
- Write "open source", never "open-source".
