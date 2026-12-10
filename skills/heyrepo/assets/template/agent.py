"""The agent: asks the model, runs its read-only tools, and hands proposed commands to Slack."""
import json
import pathlib
import urllib.request
from typing import Callable

import settings
from project import Skill

# Called when the model proposes a command: (command, why) -> what the model is told back
ProposeCommand = Callable[[str, str], str]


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
        for _ in range(settings.MAX_STEPS):
            reply = self.ask_model(history)
            history.append(reply)
            calls = reply.get("tool_calls") or []
            if not calls:
                return reply.get("content") or "(no answer)"
            for call in calls:
                result = self.use_tool(call["function"]["name"], call["function"].get("arguments") or "{}", propose)
                history.append({"role": "tool", "tool_call_id": call["id"], "content": result})
        return "I stopped after too many steps. Try a narrower question."

    # ---- tools ---------------------------------------------------------------------

    def tools(self) -> list[dict]:
        return [
            tool("read_skill", "Read the full SKILL.md of one of the project's skills.",
                 name={"type": "string", "enum": sorted(self.skills) or [""]}),
            tool("read_file", "Read a text file in the project, by path relative to the project root.",
                 path={"type": "string"}),
            tool("propose_command", "Propose one shell command to run in the project folder. A person taps Run first.",
                 command={"type": "string"}, why={"type": "string", "description": "one line on what it does"}),
        ]

    def use_tool(self, name: str, arguments: str, propose: ProposeCommand) -> str:
        args = json.loads(arguments)
        if name == "read_skill" and args.get("name") in self.skills:
            return self.skills[args["name"]].path.read_text()
        if name == "read_file":
            return self.read_file(args.get("path", ""))
        if name == "propose_command":
            return propose(args["command"], args.get("why", ""))
        return f"Unknown tool or skill: {name} {args}"

    def read_file(self, relative: str) -> str:
        path = (self.folder / relative).resolve()
        if not path.is_relative_to(self.folder) or not path.is_file():
            return f"No such file in the project: {relative}"
        return path.read_text(errors="replace")[:20000]

    # ---- model ---------------------------------------------------------------------

    def ask_model(self, history: list[dict]) -> dict:
        body = json.dumps({"model": settings.LLM_MODEL, "messages": history, "tools": self.tools()}).encode()
        request = urllib.request.Request(
            f"{settings.LLM_BASE_URL}/chat/completions", data=body,
            headers={"Authorization": f"Bearer {settings.LLM_API_KEY}", "Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=120) as response:
            return json.load(response)["choices"][0]["message"]


def tool(name: str, description: str, /, **properties: dict) -> dict:
    """An OpenAI-style tool definition where every property is required."""
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": properties, "required": list(properties)}}}
