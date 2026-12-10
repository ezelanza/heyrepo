"""The guided setup after create.py writes the bot folder: pick the model, check it, log in to Slack, start.

create.py runs this when you start it in a terminal. It asks two things (which model, and the Slack login
code), does the rest, and starts the bot with `slack run`.
"""
import getpass
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

OLLAMA = "http://localhost:11434"
OLLAMA_DEFAULT_MODEL = "qwen3:8b"
SLACK_CLI_INSTALL = "curl -fsSL https://downloads.slack-edge.com/slack-cli/install.sh | bash"


# ---- small helpers -------------------------------------------------------------------

def ask(question: str, default: str = "") -> str:
    answer = input(f"{question}{f' [{default}]' if default else ''}: ").strip()
    return answer or default


def yes(question: str) -> bool:
    return ask(f"{question} (y/n)", "y").lower().startswith("y")


def open_url(request, timeout: int):
    """Open a URL. Local servers are reached directly, never through a proxy."""
    url = request.full_url if isinstance(request, urllib.request.Request) else request
    host = urllib.parse.urlparse(url).hostname or ""
    if host in ("localhost", "127.0.0.1", "::1"):
        return urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=timeout)
    return urllib.request.urlopen(request, timeout=timeout)


def set_env(path: pathlib.Path, values: dict[str, str]) -> None:
    """Set KEY=value lines in .env, keeping its comments and order."""
    lines = path.read_text().splitlines()
    for key, value in values.items():
        for i, line in enumerate(lines):
            if line.startswith(f"{key}="):
                lines[i] = f"{key}={value}"
                break
        else:
            lines.append(f"{key}={value}")
    path.write_text("\n".join(lines) + "\n")


# ---- 1. the model --------------------------------------------------------------------

def ollama_models() -> list[str] | None:
    """The models Ollama has on this laptop, or None if Ollama isn't running."""
    try:
        with open_url(f"{OLLAMA}/api/tags", timeout=3) as response:
            return [m["name"] for m in json.load(response).get("models", [])]
    except (urllib.error.URLError, OSError, ValueError):
        return None


def calls_tools(url: str, key: str, model: str) -> str:
    """Ask one question that needs a tool. Returns "" if the model called it, else what went wrong."""
    weather = {"type": "function", "function": {
        "name": "get_weather", "description": "Get the current weather in a city.",
        "parameters": {"type": "object", "required": ["city", "unit"], "properties": {
            "city": {"type": "string"}, "unit": {"type": "string", "enum": ["celsius", "fahrenheit"]}}}}}
    body = json.dumps({"model": model, "tools": [weather],
                       "messages": [{"role": "user", "content": "What is the weather in Toronto, in celsius?"}]}).encode()
    request = urllib.request.Request(f"{url}/chat/completions", data=body,
                                     headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    try:
        with open_url(request, timeout=300) as response:
            reply = json.load(response)["choices"][0]["message"]
    except urllib.error.HTTPError as error:
        return f"the server returned HTTP {error.code}: {error.read().decode(errors='replace')[:200]}"
    except (urllib.error.URLError, OSError, ValueError, KeyError) as error:
        return f"couldn't reach {url}: {getattr(error, 'reason', error)}"
    return "" if reply.get("tool_calls") else "it answered in plain text instead of calling the tool, so it would guess"


def choose_model() -> dict[str, str]:
    """Ask which model to use until one passes the tool-calling check. Returns the .env values."""
    print("\nThe bot needs a model that calls tools. The bot runs on this machine; the model can run here or be hosted.")
    while True:
        models = ollama_models()
        found = f"running, has {', '.join(models[:4])}" if models else ("running, no models yet" if models == [] else "not running")
        print(f"  1. Ollama on this laptop: free, nothing leaves the laptop ({found})")
        print("  2. OpenAI: hosted, paid per use")
        print("  3. Anthropic: hosted, paid per use")
        print("  4. Another OpenAI-compatible server (vLLM, a company gateway)")
        choice = ask("Which one", "1")

        if choice == "1":
            if models is None:
                print("Ollama isn't running. Install it from https://ollama.com, start it, then choose 1 again.")
                continue
            url, key = f"{OLLAMA}/v1", "ollama"
            model = ask("Model", models[0] if models else OLLAMA_DEFAULT_MODEL)
            if model not in models and yes(f"{model} isn't downloaded yet. Download it now with ollama pull"):
                subprocess.run(["ollama", "pull", model], check=False)
        elif choice == "2":
            url = "https://api.openai.com/v1"
            key = getpass.getpass("OpenAI API key (from https://platform.openai.com/api-keys, hidden): ").strip()
            model = ask("Model (one from your account that calls tools)")
        elif choice == "3":
            url = "https://api.anthropic.com/v1"
            key = getpass.getpass("Anthropic API key (from https://console.anthropic.com, hidden): ").strip()
            model = ask("Model (a current Claude model)")
        elif choice == "4":
            url = ask("Its URL (usually ends in /v1)").rstrip("/")
            key = getpass.getpass("Its API key (hidden, Enter if none): ").strip() or "none"
            model = ask("Model name")
        else:
            continue

        print(f"Checking that {model} calls tools ...")
        problem = calls_tools(url, key, model)
        if not problem:
            print(f"{model} calls tools.")
            return {"LLM_BASE_URL": url, "LLM_API_KEY": key, "LLM_MODEL": model}
        print(f"That didn't work: {problem}. Pick another model or fix the settings.\n")


# ---- 2. Slack ------------------------------------------------------------------------

def find_slack_cli() -> str | None:
    """The Slack CLI, installing it if the user agrees. None if they'd rather not."""
    for candidate in (pathlib.Path.home() / ".slack/bin/slack", shutil.which("slack")):
        if candidate and pathlib.Path(candidate).exists():
            done = subprocess.run([str(candidate), "_fingerprint"], capture_output=True, text=True)
            if "d41d8cd98f00b204e9800998ecf8427e" in done.stdout:   # the real Slack CLI, not another `slack`
                return str(candidate)
    print("\nThe Slack CLI creates the Slack app, installs it and starts the bot, so you don't copy any tokens.")
    if not yes(f"Install it now with Slack's script ({SLACK_CLI_INSTALL})"):
        return None
    subprocess.run(SLACK_CLI_INSTALL, shell=True, check=False)
    cli = pathlib.Path.home() / ".slack/bin/slack"
    return str(cli) if cli.exists() else None


def slack_workspaces(cli: str) -> list[tuple[str, str, str]]:
    """(workspace, team ID, your user ID) for each workspace the CLI is logged in to."""
    text = subprocess.run([cli, "auth", "list", "--no-color"], capture_output=True, text=True).stdout
    return re.findall(r"^(\S+) \(Team ID: (T\w+)\)\s*\nUser ID: (U\w+)", text, re.MULTILINE)


def choose_workspace(cli: str) -> tuple[str, str, str]:
    """Log in if needed, and pick the workspace for the bot."""
    workspaces = slack_workspaces(cli)
    if not workspaces or not yes(f"Use Slack workspace {workspaces[0][0]}" if len(workspaces) == 1 else
                                 "Use one of the Slack workspaces you're logged in to"):
        print("\nLogging in to Slack. The CLI shows a /slackauthticket line: send it as a message in any channel of\n"
              "the workspace, then type the code Slack shows you here.")
        subprocess.run([cli, "login"], check=False)
        workspaces = slack_workspaces(cli)
    if not workspaces:
        sys.exit("Not logged in to Slack. Run this again to retry.")
    if len(workspaces) == 1:
        return workspaces[0]
    for i, (name, _, _) in enumerate(workspaces, 1):
        print(f"  {i}. {name}")
    return workspaces[int(ask("Which workspace", "1")) - 1]


# ---- all of it -----------------------------------------------------------------------

def run(out: pathlib.Path) -> None:
    env = out / ".env"
    set_env(env, choose_model())

    cli = find_slack_cli()
    if cli is None:
        print(f"""
Without the Slack CLI, create the app yourself:
  1. https://api.slack.com/apps > Create New App > From a manifest, and paste {out / 'manifest.json'}
  2. Basic Information > App-Level Tokens: create one with connections:write (xapp-...) for SLACK_APP_TOKEN
  3. Install App, and copy the Bot User OAuth Token (xoxb-...) for SLACK_BOT_TOKEN
Put both in {env}, then start it:  cd {out} && .venv/bin/python app.py""")
        return

    workspace, team, user = choose_workspace(cli)
    set_env(env, {"ALLOWED_USERS": user})
    print(f"\nStarting the bot in {workspace}. The first start creates and installs the Slack app.\n"
          f"Then DM it in Slack: \"how do I install this?\". Stop it with Ctrl+C; start it again with:\n"
          f"  cd {out} && {cli} run --team {team}\n")
    os.chdir(out)
    os.execv(cli, [cli, "run", "--team", team])
