"""Get the project the bot works on, and read its skills and AGENTS.md."""
import pathlib
import re
import subprocess
from dataclasses import dataclass

SKILL_FOLDERS = (".agents/skills", ".claude/skills", "skills")  # the first folder wins on a name clash


@dataclass
class Skill:
    name: str
    description: str
    path: pathlib.Path


def fetch(project: str, ref: str, cache: pathlib.Path) -> pathlib.Path:
    """Return a local folder with the project.

    A local folder is used as it is. A GitHub repo is cloned into the cache the first time,
    and updated to the latest commit every time the bot starts.
    """
    local = pathlib.Path(project).expanduser()
    if local.is_dir():
        return local.resolve()

    url = project if ("://" in project or project.startswith("git@")) else f"https://github.com/{project}.git"
    name = re.sub(r"[^A-Za-z0-9_.-]+", "_", url.removesuffix(".git").split("github.com")[-1].strip("/:"))
    folder = cache / name

    if (folder / ".git").is_dir():
        run_git(folder, "fetch", "--depth", "1", "origin", ref or "HEAD")
        run_git(folder, "reset", "--hard", "FETCH_HEAD")
    else:
        cache.mkdir(parents=True, exist_ok=True)
        branch = ["--branch", ref] if ref else []
        subprocess.run(["git", "clone", "--depth", "1", *branch, url, str(folder)], check=True)
    return folder


def run_git(folder: pathlib.Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(folder), *args], check=True, capture_output=True)


def commit(folder: pathlib.Path) -> str:
    """The short commit the folder is on, or "" if it isn't a git repo."""
    done = subprocess.run(["git", "-C", str(folder), "rev-parse", "--short", "HEAD"], capture_output=True, text=True)
    return done.stdout.strip() if done.returncode == 0 else ""


def load_skills(folder: pathlib.Path) -> dict[str, Skill]:
    """Every SKILL.md the project ships, by name."""
    skills: dict[str, Skill] = {}
    for skills_folder in SKILL_FOLDERS:
        for path in sorted((folder / skills_folder).glob("*/SKILL.md")):
            header = read_header(path)
            name = header.get("name", path.parent.name)
            skills.setdefault(name, Skill(name, header.get("description", ""), path))
    return skills


def read_header(path: pathlib.Path) -> dict[str, str]:
    """The name and description from the --- header at the top of a SKILL.md."""
    parts = path.read_text().split("---", 2)
    if len(parts) < 3:
        return {}
    return dict(re.findall(r"^(name|description):\s*(.+)$", parts[1], re.MULTILINE))


def read_agents_md(folder: pathlib.Path) -> str:
    """A note about AGENTS.md for the instructions. Not its text: pasted in, it pulls every answer toward
    changing the code, even when someone only wants to run the project."""
    if not (folder / "AGENTS.md").exists():
        return "This project has no AGENTS.md."
    return ("The project has an AGENTS.md: its rules for changing the code. Read it with read_file when the "
            "question is about changing the code, or when no skill fits.")
