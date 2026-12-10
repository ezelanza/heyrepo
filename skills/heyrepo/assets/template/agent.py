"""The agent: asks the model, runs its read-only tools, and hands proposed commands to Slack."""
import json
import pathlib
import socket
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable

import settings
from project import Skill

# Called when the model proposes a command: (command, why) -> what the model is told back
SKIP = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
ProposeCommand = Callable[[str, str], str]


class ModelError(Exception):
    """The model endpoint failed. The message says what happened and what to check."""


class Agent:
    def __init__(self, folder: pathlib.Path, skills: dict[str, Skill], agents_md: str):
        self.folder = folder
        self.skills = skills
        self.system_prompt = (settings.PROMPT_FILE.read_text()
                              .replace("{project}", str(folder))
                              .replace("{agents_md}", agents_md)
                              .replace("{skills}", "\n".join(f"- {s.name}: {s.description}" for s in skills.values())
                                       or "(no skills found)"))

    def new_conversation(self) -> list[dict]:
        return [{"role": "system", "content": self.system_prompt}]

    def answer(self, history: list[dict], question: str, propose: ProposeCommand) -> str:
        """Add the question to the conversation and work on it until the model replies in plain text."""
        history.append({"role": "user", "content": question})
        trim(history, settings.MAX_HISTORY)
        for _ in range(settings.MAX_STEPS):
            reply = self.ask_model(history)
            history.append(reply)
            calls = reply.get("tool_calls") or []
            if not calls:
                return reply.get("content") or "(no answer)"
            for call in calls:
                result = self.use_tool(call["function"]["name"], call["function"].get("arguments") or "{}", propose)
                history.append({"role": "tool", "tool_call_id": call["id"], "content": result})
        return self.final_answer(history)

    def final_answer(self, history: list[dict]) -> str:
        """Out of steps: ask for an answer from what it has read. Some models still call tools, so refuse those."""
        history.append({"role": "user", "content": "Stop using tools. Answer now, briefly, from what you have read."})
        for _ in range(2):
            reply = self.ask_model(history, tools=[])
            history.append(reply)
            if reply.get("content"):
                return reply["content"]
            for call in reply.get("tool_calls") or []:
                history.append({"role": "tool", "tool_call_id": call["id"],
                                "content": "Tools are off now. Answer from what you have read."})
        return "I stopped after too many steps. Try a narrower question."

    # ---- tools ---------------------------------------------------------------------

    def tools(self) -> list[dict]:
        return [
            tool("read_skill", "Read the full SKILL.md of one of the project's skills.",
                 name={"type": "string", "enum": sorted(self.skills) or [""]}),
            tool("read_file", "Read a text file in the project, or list a folder (\".\" is the project root), "
                 "by path relative to the project root.", path={"type": "string"}),
            tool("search", "Find text in the project's files (case-insensitive). Returns path:line: text for each match.",
                 query={"type": "string"}),
            tool("propose_command", "Propose one shell command to run in the project folder. A person taps Run first.",
                 command={"type": "string"}, why={"type": "string", "description": "one line on what it does"}),
        ]

    def use_tool(self, name: str, arguments: str, propose: ProposeCommand) -> str:
        print(f"Tool: {name} {arguments[:200]}")   # so the log shows what the model did
        args = json.loads(arguments)
        if name == "read_skill" and args.get("name") in self.skills:
            return self.skills[args["name"]].path.read_text()
        if name == "read_file":
            return self.read_file(args.get("path", ""))
        if name == "search":
            return self.search(args.get("query", ""))
        if name == "propose_command":
            return propose(args["command"], args.get("why", ""))
        return f"Unknown tool or skill: {name} {args}. The tools are read_skill, read_file, search and propose_command."

    def read_file(self, relative: str) -> str:
        path = (self.folder / relative).resolve()
        if path.is_relative_to(self.folder) and not path.exists():
            path = self.find_by_suffix(relative) or path   # a link relative to another doc, like "getting-started/x.md"
        if not path.is_relative_to(self.folder) or not path.exists():
            return f"No such file in the project: {relative}. List a folder with read_file to see what's there."
        if path.is_dir():
            entries = sorted(e.name + ("/" if e.is_dir() else "") for e in path.iterdir() if e.name != ".git")
            return "\n".join(entries[:300]) or "(empty folder)"
        return path.read_text(errors="replace")[:20000]

    def find_by_suffix(self, relative: str) -> pathlib.Path | None:
        """The one file whose path ends with this one, if exactly one does."""
        suffix = "/" + relative.strip("/").removeprefix("./")
        matches = [p for p in self.folder.rglob(suffix.rsplit("/", 1)[-1])
                   if ".git" not in p.parts and ("/" + str(p.relative_to(self.folder))).endswith(suffix)]
        return matches[0] if len(matches) == 1 else None

    def search(self, query: str, limit: int = 40) -> str:
        """Matching lines in the project's text files, skipping caches and big or binary files."""
        query = query.strip().lower()
        if not query:
            return "Give a word or phrase to search for."
        found = []
        for path in sorted(self.folder.rglob("*")):
            if SKIP.intersection(path.parts) or not path.is_file() or path.stat().st_size > 500_000:
                continue
            try:
                lines = path.read_text().splitlines()
            except (UnicodeDecodeError, OSError):
                continue
            for number, line in enumerate(lines, 1):
                if query in line.lower():
                    found.append(f"{path.relative_to(self.folder)}:{number}: {line.strip()[:160]}")
                    if len(found) >= limit:
                        return "\n".join(found) + f"\n(first {limit} matches; search for something narrower)"
        return "\n".join(found) or f"No matches for {query!r}."

    # ---- model ---------------------------------------------------------------------

    def ask_model(self, history: list[dict], tools: list[dict] | None = None) -> dict:
        return call_model(history, self.tools() if tools is None else tools)


def call_model(messages: list[dict], tools: list[dict]) -> dict:
    """One chat completion. Raises ModelError with a readable reason when the endpoint fails."""
    request_body = {"model": settings.LLM_MODEL, "messages": messages}
    if tools:   # some servers reject an empty tools list
        request_body["tools"] = tools
    body = json.dumps(request_body).encode()
    request = urllib.request.Request(
        f"{settings.LLM_BASE_URL}/chat/completions", data=body,
        headers={"Authorization": f"Bearer {settings.LLM_API_KEY}", "Content-Type": "application/json"})
    try:
        with open_url(request, timeout=120) as response:
            return json.load(response)["choices"][0]["message"]
    except urllib.error.HTTPError as error:
        detail = error.read().decode(errors="replace")[:300]
        hint = {401: "check LLM_API_KEY", 403: "check LLM_API_KEY", 404: "check LLM_BASE_URL (most end in /v1) and LLM_MODEL",
                429: "the endpoint is rate limiting you, try again in a minute",
                502: "the server is down, or a proxy in between couldn't reach it", 503: "the server is down or still loading the model"}.get(error.code, "check the endpoint's logs")
        raise ModelError(f"The model returned HTTP {error.code}: {hint}. {detail}") from error
    except (urllib.error.URLError, socket.timeout, TimeoutError) as error:
        raise ModelError(f"Couldn't reach the model at {settings.LLM_BASE_URL}: {getattr(error, 'reason', error)}. "
                         "Is the server running, and is LLM_BASE_URL right?") from error
    except (KeyError, IndexError, json.JSONDecodeError) as error:
        raise ModelError(f"The model's reply wasn't an OpenAI-style chat completion ({error}). Check LLM_BASE_URL.") from error


def open_url(request: urllib.request.Request, timeout: int):
    """Open a URL. A model on this machine (Ollama, vLLM) is reached directly, never through a proxy."""
    host = urllib.parse.urlparse(request.full_url).hostname or ""
    if host in ("localhost", "127.0.0.1", "::1"):
        return urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=timeout)
    return urllib.request.urlopen(request, timeout=timeout)


def trim(history: list[dict], keep: int) -> None:
    """Keep the instructions plus about the last `keep` messages.

    The cut always lands on a question from a person, so a tool result never loses the model turn that asked for it.
    """
    if len(history) - 1 <= keep:
        return
    starts = [i for i, m in enumerate(history) if i > 0 and m["role"] == "user" and i >= len(history) - keep]
    if starts:
        del history[1:starts[0]]


def check_tool_calling() -> str:
    """Ask the model one question that needs a tool. Returns "" if it called the tool, else what went wrong.

    A model that answers in plain text here would make up answers instead of reading the skills.
    """
    weather = tool("get_weather", "Get the current weather in a city.",
                   city={"type": "string"}, unit={"type": "string", "enum": ["celsius", "fahrenheit"]})
    reply = call_model([{"role": "user", "content": "What is the weather in Toronto, in celsius?"}], [weather])
    if reply.get("tool_calls"):
        return ""
    return (f"{settings.LLM_MODEL} answered in plain text instead of calling a tool, so it would guess instead of "
            f"reading the skills. Pick a model that calls tools, or set CHECK_MODEL=no to start anyway. "
            f"It said: {(reply.get('content') or '')[:150]!r}")


def tool(name: str, description: str, /, **properties: dict) -> dict:
    """An OpenAI-style tool definition where every property is required."""
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": properties, "required": list(properties)}}}
