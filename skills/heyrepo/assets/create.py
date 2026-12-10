"""Create a Slack bot for a project in one command.

    python3 create.py <repo> [--name "My Bot"] [--dir my-bot] [--no-install]

<repo> is a GitHub link (https://github.com/your-org/your-repo), the short form your-org/your-repo, or a local folder. This writes a ready-to-fill bot folder:
the bot's code, a Slack app manifest named after the project, a .env with PROJECT set, and a Python venv
with slack_bolt installed. You add the Slack tokens and the model, then start it.
"""
import argparse
import pathlib
import re
import shutil
import subprocess
import sys

TEMPLATE = pathlib.Path(__file__).resolve().parent / "template"
CODE = ["app.py", "agent.py", "project.py", "settings.py", "prompt.md", "requirements.txt"]


def project_name(repo: str) -> str:
    """A GitHub link, your-org/your-repo or a folder -> "your-repo"."""
    return re.split(r"[/:]", repo.rstrip("/").removesuffix(".git"))[-1] or "project"


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a Slack bot that runs a project from its own skills.")
    parser.add_argument("repo", help="GitHub link (https://github.com/your-org/your-repo), your-org/your-repo, or a local folder")
    parser.add_argument("--name", help="the bot's name in Slack (default: '<repo> bot')")
    parser.add_argument("--dir", help="where to create the bot (default: ./<repo>-slack-bot)")
    parser.add_argument("--no-install", action="store_true", help="don't create the venv or install slack_bolt")
    args = parser.parse_args()

    name = project_name(args.repo)
    bot_name = args.name or f"{name} bot"
    out = pathlib.Path(args.dir or f"{name}-slack-bot").resolve()
    if out.exists() and any(out.iterdir()):
        sys.exit(f"{out} already exists and isn't empty. Pick another --dir.")
    out.mkdir(parents=True, exist_ok=True)

    for file in CODE:
        shutil.copy(TEMPLATE / file, out / file)
    fill = lambda text: text.replace("{name}", bot_name).replace("{project}", args.repo)
    (out / "manifest.yaml").write_text(fill((TEMPLATE / "manifest.yaml").read_text()))
    (out / ".env").write_text(fill((TEMPLATE / "env.example").read_text()))
    (out / ".env").chmod(0o600)
    (out / ".gitignore").write_text(".env\n.venv/\n.projects/\n__pycache__/\n")

    if not args.no_install:
        subprocess.run([sys.executable, "-m", "venv", str(out / ".venv")], check=True)
        subprocess.run([str(out / ".venv" / "bin" / "pip"), "install", "-q", "-r", str(out / "requirements.txt")], check=True)

    print(f"""Created {out}

Next:
  1. Create the Slack app from {out / 'manifest.yaml'} (https://api.slack.com/apps > Create New App > From a manifest)
  2. Choose the model (Ollama on this laptop, or a hosted API) and fill it and the Slack tokens in {out / '.env'}
  3. Start it:  cd {out} && .venv/bin/python app.py""")


if __name__ == "__main__":
    main()
