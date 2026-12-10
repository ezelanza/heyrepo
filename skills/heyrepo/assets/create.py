"""Create a Slack bot for a repo in one command.

    python3 create.py https://github.com/your-org/your-repo

It writes the bot folder (the bot's code, a Slack app manifest named after the repo, a .env, a Python venv),
then, in a terminal, walks you through the rest: it asks which model to use and checks that it calls tools,
logs you in to Slack, and starts the bot with `slack run`, which creates and installs the Slack app.

Options: --name "My Bot", --dir my-bot, --no-setup (only write the folder, for coding agents and scripts),
--no-install (skip the venv too).
"""
import argparse
import json
import pathlib
import re
import shutil
import subprocess
import sys

TEMPLATE = pathlib.Path(__file__).resolve().parent / "template"
CODE = ["app.py", "agent.py", "ask.py", "project.py", "settings.py", "prompt.md", "requirements.txt"]
SLACK_NAME_MAX = 35   # Slack rejects a longer app name


def fill(text: str, name: str, project: str) -> str:
    """Put the bot's name and the project's name (never a local path) into a template, escaped for JSON."""
    return text.replace("{name}", json.dumps(name)[1:-1]).replace("{project}", json.dumps(project)[1:-1])


def project_name(repo: str) -> str:
    """A GitHub link, your-org/your-repo or a folder -> "your-repo"."""
    return re.split(r"[/:]", repo.rstrip("/").removesuffix(".git"))[-1] or "project"


def bot_name_for(name: str) -> str:
    """"<repo> bot", shortened to fit Slack: "applications.ai.intel-inference" -> "intel-inference bot"."""
    for candidate in (name, name.split(".")[-1]):
        if len(f"{candidate} bot") <= SLACK_NAME_MAX:
            return f"{candidate} bot"
    return f"{name.split('.')[-1][:SLACK_NAME_MAX - 4]} bot"


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a Slack bot that runs a project from its own skills.")
    parser.add_argument("repo", help="GitHub link (https://github.com/your-org/your-repo), your-org/your-repo, or a local folder")
    parser.add_argument("--name", help="the bot's name in Slack (default: '<repo> bot')")
    parser.add_argument("--dir", help="where to create the bot (default: ./<repo>-slack-bot)")
    parser.add_argument("--no-setup", action="store_true", help="only write the bot folder; don't ask about the model or Slack")
    parser.add_argument("--no-install", action="store_true", help="don't create the venv or install slack_bolt (implies --no-setup)")
    args = parser.parse_args()

    name = project_name(args.repo)
    bot_name = args.name or bot_name_for(name)
    if len(bot_name) > SLACK_NAME_MAX:
        sys.exit(f"--name can be at most {SLACK_NAME_MAX} characters in Slack; '{bot_name}' has {len(bot_name)}.")
    out = pathlib.Path(args.dir or f"{name}-slack-bot").resolve()
    if out.exists() and any(out.iterdir()):
        sys.exit(f"{out} already exists and isn't empty. Pick another --dir.")
    out.mkdir(parents=True, exist_ok=True)

    for file in CODE:
        shutil.copy(TEMPLATE / file, out / file)
    (out / "manifest.json").write_text(fill((TEMPLATE / "manifest.json").read_text(), bot_name, name))
    (out / ".slack").mkdir()
    shutil.copy(TEMPLATE / "hooks.json", out / ".slack" / "hooks.json")   # for the Slack CLI (slack run)
    (out / ".env").write_text((TEMPLATE / "env.example").read_text().replace("{project}", args.repo))
    (out / ".env").chmod(0o600)
    (out / ".gitignore").write_text(".env\n.venv/\n.projects/\n.threads/\n__pycache__/\n")

    if not args.no_install:
        subprocess.run([sys.executable, "-m", "venv", str(out / ".venv")], check=True)
        subprocess.run([str(out / ".venv" / "bin" / "pip"), "install", "-q", "-r", str(out / "requirements.txt")], check=True)

    print(f"Created {out}")
    if not (args.no_setup or args.no_install) and sys.stdin.isatty():
        import setup_wizard
        setup_wizard.run(out)
        return

    print(f"""
Next:
  1. Choose the model (Ollama on this laptop, or a hosted API) and fill it in {out / '.env'}
  2. Start it with the Slack CLI, which creates and installs the Slack app:  cd {out} && slack run
     Without the CLI: create the app from {out / 'manifest.json'} at https://api.slack.com/apps,
     put its tokens in .env, and start it with .venv/bin/python app.py""")


if __name__ == "__main__":
    main()
