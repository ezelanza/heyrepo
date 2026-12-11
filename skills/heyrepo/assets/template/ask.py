"""Ask the bot a question in this terminal, without Slack, and see what it does.

    .venv/bin/python ask.py "how do I install this?"
    LLM_MODEL=qwen3:8b .venv/bin/python ask.py "how do I install this?"   # try another model

It prints each tool call, the answer, and the commands Slack would offer with a Run button. Nothing runs.
"""
import os
import sys
import time

os.environ.setdefault("SLACK_BOT_TOKEN", "not-used-by-ask.py")   # settings needs them; ask.py never calls Slack
os.environ.setdefault("SLACK_APP_TOKEN", "not-used-by-ask.py")

import project   # noqa: E402  (after the Slack defaults above)
import settings  # noqa: E402
from agent import Agent, ModelError, commands_in  # noqa: E402


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    folder = project.fetch(settings.PROJECT, settings.PROJECT_REF, settings.CACHE_DIR)
    skills = project.load_skills(folder)
    print(f"{settings.LLM_MODEL} on {settings.PROJECT}: {len(skills)} skill{'' if len(skills) == 1 else 's'} ({', '.join(skills) or 'none'})\n")
    agent = Agent(folder, skills, project.read_agents_md(folder),
                  project.status(settings.PROJECT, project.commit(folder), skills, settings.REFRESH_MINUTES))
    proposed: list[str] = []

    def propose(command: str, why: str) -> str:
        proposed.append(command.strip())
        return "Posted with a Run button. Wait for the person; don't assume it ran."

    start = time.time()
    try:
        answer = agent.answer(agent.new_conversation(), sys.argv[1], propose)
    except ModelError as error:
        sys.exit(f"I couldn't reach the model. {error}")
    print(f"\nAnswer ({time.time() - start:.0f}s):\n{answer}\n")
    offered = proposed + [c for c in commands_in(answer) if c not in proposed][:3]
    print("Run buttons:" if offered else "Run buttons: none")
    for command in offered:
        print(f"  {command}")


if __name__ == "__main__":
    main()
