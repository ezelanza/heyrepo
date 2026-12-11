"""Get the project the bot works on, and read its skills and AGENTS.md."""
import os
import pathlib
import re
import subprocess
import time
from dataclasses import dataclass

SKILL_FOLDERS = (".agents/skills", ".claude/skills", "skills")  # the first folder wins on a name clash
last_pull_note = ""   # why the last pull of a local folder was skipped, or "" if it pulled


@dataclass
class Skill:
    name: str
    description: str
    path: pathlib.Path


def fetch(project: str, ref: str, cache: pathlib.Path) -> pathlib.Path:
    """Return a local folder with the project.

    A local folder is used in place, and pulled when that's safe (see pull_local). A GitHub repo is cloned
    into the cache the first time, and updated to the latest commit on every refresh.
    """
    local = pathlib.Path(project).expanduser()
    if local.is_dir():
        pull_local(local.resolve())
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


def pull_local(folder: pathlib.Path) -> None:
    """Bring a local clone up to date with its branch's remote, without ever touching someone's work.

    It pulls only when there are no uncommitted changes and the branch can fast-forward. Otherwise it leaves
    the folder as it is and says why, and the bot keeps using what's there.
    """
    global last_pull_note
    last_pull_note = ""

    def skip(reason: str) -> None:
        global last_pull_note
        last_pull_note = reason
        print(f"Not pulling {folder}: {reason}")

    def git(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True, timeout=120,
                              env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})   # fail, don't wait for a password

    if git("rev-parse", "--is-inside-work-tree").returncode != 0:
        return   # not a git repo: nothing to pull
    if git("rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}").returncode != 0:
        return skip("its branch doesn't track a remote branch.")
    if git("status", "--porcelain", "--untracked-files=no").stdout.strip():
        return skip("it has uncommitted changes. Commit or stash them, and it pulls again.")
    done = git("pull", "--ff-only", "--quiet")
    if done.returncode != 0:
        lines = (done.stderr or done.stdout).strip().splitlines()
        skip(lines[-1] if lines else "git pull failed")


def status(project: str, commit: str, skills: dict, refresh_minutes: int) -> str:
    """What the bot knows about itself, for the model: so "did you refresh?" gets a real answer."""
    note = f" The last pull was skipped: {last_pull_note}" if last_pull_note else ""
    every = f"every {refresh_minutes} minutes" if refresh_minutes else "only when asked"
    return (f"You read {project} at commit {commit or '(not a git repo)'}, last refreshed "
            f"{time.strftime('%Y-%m-%d %H:%M %Z')}.{note} You refresh it (pull the repo and reread its skills and "
            f"docs) {every}, and right away when someone sends the single word `refresh`. "
            f"Skills loaded: {', '.join(skills) or 'none'}.")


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
