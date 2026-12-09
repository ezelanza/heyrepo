"""A Slack bot that runs your project by reading the project's own skills.

It reads the project's AGENTS.md and the name and description of every skill in .agents/skills/ (or
.claude/skills/). When a question matches a skill, the model opens that SKILL.md and follows it. The bot
never runs a command on its own: it posts each one with a Run button, and only the users in
ALLOWED_USERS can tap it.

Environment:
  SLACK_BOT_TOKEN   xoxb-... (OAuth & Permissions)
  SLACK_APP_TOKEN   xapp-... (Basic Information > App-Level Tokens, scope connections:write)
  PROJECT_DIR       path to a clone of your project
  ALLOWED_USERS     comma-separated Slack user IDs that may tap Run (e.g. U012ABCDEF)
  LLM_BASE_URL      any OpenAI-compatible endpoint, e.g. https://api.openai.com/v1 or http://localhost:11434/v1
  LLM_API_KEY       key for that endpoint (any string for a local server)
  LLM_MODEL         a model that calls tools (check it first: it must answer with "tool_calls")
"""
import json
import os
import pathlib
import re
import subprocess
import urllib.request
import uuid

from slack_bolt import App
from slack_bolt.adapter.socket_mode import SocketModeHandler

PROJECT = pathlib.Path(os.environ["PROJECT_DIR"]).resolve()
ALLOWED = {u.strip() for u in os.environ.get("ALLOWED_USERS", "").split(",") if u.strip()}
BASE_URL = os.environ["LLM_BASE_URL"].rstrip("/")
API_KEY = os.environ.get("LLM_API_KEY", "none")
MODEL = os.environ["LLM_MODEL"]
MAX_STEPS = 8          # model turns per question
MAX_OUTPUT = 3000      # characters of command output posted back to Slack


def load_skills() -> dict[str, dict]:
    """name -> {description, path} for every SKILL.md the project ships."""
    skills = {}
    for folder in (".agents/skills", ".claude/skills"):
        for f in sorted((PROJECT / folder).glob("*/SKILL.md")):
            head = f.read_text().split("---")
            meta = dict(re.findall(r"^(name|description):\s*(.+)$", head[1], re.M)) if len(head) > 2 else {}
            name = meta.get("name", f.parent.name)
            skills.setdefault(name, {"description": meta.get("description", ""), "path": f})
    return skills


SKILLS = load_skills()
AGENTS_MD = (PROJECT / "AGENTS.md").read_text()[:6000] if (PROJECT / "AGENTS.md").exists() else ""

SYSTEM = f"""You help people install, run, check and fix the project in {PROJECT}, from Slack.
Answer briefly. Before you give steps for a task, open the matching skill with read_skill and follow it.
Don't invent commands: take them from a skill or from a file you read. To run something, call
propose_command; a person reviews it and taps Run. Never print secrets.

AGENTS.md:
{AGENTS_MD}

Skills (name: when to use it):
""" + "\n".join(f"- {n}: {s['description']}" for n, s in SKILLS.items())

TOOLS = [
    {"type": "function", "function": {
        "name": "read_skill", "description": "Read the full SKILL.md of one of the project's skills.",
        "parameters": {"type": "object", "properties": {"name": {"type": "string", "enum": sorted(SKILLS) or [""]}},
                       "required": ["name"]}}},
    {"type": "function", "function": {
        "name": "read_file", "description": "Read a text file in the project, by path relative to the project root.",
        "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}},
    {"type": "function", "function": {
        "name": "propose_command",
        "description": "Propose one shell command to run in the project folder. A person must tap Run first.",
        "parameters": {"type": "object", "properties": {
            "command": {"type": "string"}, "why": {"type": "string", "description": "one line on what it does"}},
            "required": ["command", "why"]}}},
]

app = App(token=os.environ["SLACK_BOT_TOKEN"])
threads: dict[str, list] = {}      # thread ts -> chat history
pending: dict[str, str] = {}       # button id -> command waiting for a tap


def chat(messages: list) -> dict:
    body = json.dumps({"model": MODEL, "messages": messages, "tools": TOOLS}).encode()
    req = urllib.request.Request(f"{BASE_URL}/chat/completions", data=body, headers={
        "Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)["choices"][0]["message"]


def read_file(path: str) -> str:
    p = (PROJECT / path).resolve()
    if not p.is_relative_to(PROJECT) or not p.is_file():
        return f"No such file in the project: {path}"
    return p.read_text(errors="replace")[:20000]


def ask_run(client, channel: str, thread: str, command: str, why: str) -> str:
    key = uuid.uuid4().hex[:12]
    pending[key] = command
    client.chat_postMessage(channel=channel, thread_ts=thread, text=f"Run this? {command}", blocks=[
        {"type": "section", "text": {"type": "mrkdwn", "text": f"{why}\n```{command}```"}},
        {"type": "actions", "elements": [
            {"type": "button", "text": {"type": "plain_text", "text": "Run"}, "style": "primary",
             "action_id": "run", "value": key},
            {"type": "button", "text": {"type": "plain_text", "text": "Cancel"}, "action_id": "cancel", "value": key}]}])
    return "Posted with a Run button. Wait for the person; don't assume it ran."


def answer(client, channel: str, thread: str, text: str) -> None:
    history = threads.setdefault(thread, [{"role": "system", "content": SYSTEM}])
    history.append({"role": "user", "content": text})
    for _ in range(MAX_STEPS):
        msg = chat(history)
        history.append(msg)
        calls = msg.get("tool_calls") or []
        if not calls:
            client.chat_postMessage(channel=channel, thread_ts=thread, text=msg.get("content") or "(no answer)")
            return
        for call in calls:
            name, args = call["function"]["name"], json.loads(call["function"]["arguments"] or "{}")
            if name == "read_skill" and args.get("name") in SKILLS:
                result = SKILLS[args["name"]]["path"].read_text()
            elif name == "read_file":
                result = read_file(args.get("path", ""))
            elif name == "propose_command":
                result = ask_run(client, channel, thread, args["command"], args.get("why", ""))
            else:
                result = f"Unknown tool or skill: {name} {args}"
            history.append({"role": "tool", "tool_call_id": call["id"], "content": result})
    client.chat_postMessage(channel=channel, thread_ts=thread, text="I stopped after too many steps. Ask again, narrower.")


@app.event("app_mention")
def on_mention(event, client):
    text = re.sub(r"<@[A-Z0-9]+>", "", event["text"]).strip()
    answer(client, event["channel"], event.get("thread_ts", event["ts"]), text)


@app.event("message")
def on_dm(event, client):
    if event.get("channel_type") == "im" and not event.get("bot_id") and not event.get("subtype"):
        answer(client, event["channel"], event.get("thread_ts", event["ts"]), event["text"])


@app.action("run")
def on_run(ack, body, client):
    ack()
    channel, ts, user = body["channel"]["id"], body["message"]["ts"], body["user"]["id"]
    key = body["actions"][0]["value"]
    if user not in ALLOWED:
        client.chat_postEphemeral(channel=channel, user=user, text="You're not on ALLOWED_USERS for this bot.")
        return
    command = pending.pop(key, None)
    if command is None:
        client.chat_update(channel=channel, ts=ts, text="This command already ran or expired.", blocks=[])
        return
    client.chat_update(channel=channel, ts=ts, text=f"Running: {command}", blocks=[])
    try:
        p = subprocess.run(command, shell=True, cwd=PROJECT, capture_output=True, text=True, timeout=900)
        out, code = (p.stdout + p.stderr)[-MAX_OUTPUT:], p.returncode
    except subprocess.TimeoutExpired:
        out, code = "Timed out after 15 minutes.", "timeout"
    thread = body["message"].get("thread_ts", ts)
    client.chat_postMessage(channel=channel, thread_ts=thread, text=f"`{command}` exited {code}\n```{out or '(no output)'}```")
    threads.setdefault(thread, []).append({"role": "user", "content": f"I ran `{command}`, exit {code}:\n{out}"})


@app.action("cancel")
def on_cancel(ack, body, client):
    ack()
    pending.pop(body["actions"][0]["value"], None)
    client.chat_update(channel=body["channel"]["id"], ts=body["message"]["ts"], text="Cancelled, nothing ran.", blocks=[])


if __name__ == "__main__":
    print(f"{len(SKILLS)} skills from {PROJECT}: {', '.join(SKILLS) or 'none'}")
    SocketModeHandler(app, os.environ["SLACK_APP_TOKEN"]).start()
