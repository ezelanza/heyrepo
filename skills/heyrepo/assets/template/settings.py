"""Every setting the bot reads, in one place. Values come from the environment or from the .env file next to it."""
import os
import pathlib

HERE = pathlib.Path(__file__).resolve().parent


def load_env_file(path: pathlib.Path) -> None:
    """Read KEY=value lines from .env. Values already in the environment win."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.split(" #", 1)[0].strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_env_file(HERE / ".env")


def env(key: str, default: str = "") -> str:
    """A setting without a trailing " # comment": the Slack CLI passes .env lines on with their comments."""
    return os.environ.get(key, default).split(" #", 1)[0].strip()


def required(key: str) -> str:
    value = env(key)
    if not value:
        raise SystemExit(f"Missing setting {key}. Set it in {HERE / '.env'}.")
    return value


# Slack
SLACK_BOT_TOKEN = required("SLACK_BOT_TOKEN")    # xoxb-..., passed by `slack run`, or set in .env
SLACK_APP_TOKEN = required("SLACK_APP_TOKEN")    # xapp-..., passed by `slack run`, or set in .env
# Slack member IDs that may tap Run. Empty at first: tap Run and the bot shows your ID.
ALLOWED_USERS = {u.strip() for u in env("ALLOWED_USERS", "").split(",") if u.strip()}

# The project: a GitHub repo (owner/repo or a git URL) or a local folder
PROJECT = required("PROJECT")
PROJECT_REF = env("PROJECT_REF", "")  # branch or tag; empty = the default branch
CACHE_DIR = pathlib.Path(env("CACHE_DIR", str(HERE / ".projects"))).expanduser()
REFRESH_MINUTES = int(env("REFRESH_MINUTES", "10"))  # pull the repo this often; 0 = only on start and "refresh"

# The model: any OpenAI-compatible endpoint
LLM_BASE_URL = required("LLM_BASE_URL").rstrip("/")
LLM_API_KEY = env("LLM_API_KEY", "none")
LLM_MODEL = required("LLM_MODEL")

# Limits
MAX_STEPS = int(env("MAX_STEPS", "8"))                  # model turns per question
COMMAND_TIMEOUT = int(env("COMMAND_TIMEOUT", "900"))    # seconds a command may run
MAX_OUTPUT = int(env("MAX_OUTPUT", "3000"))             # characters of output posted to Slack
MAX_HISTORY = int(env("MAX_HISTORY", "30"))             # messages a thread keeps, besides the instructions
PROGRESS_SECONDS = int(env("PROGRESS_SECONDS", "20"))   # how often a running command posts its progress
CHECK_MODEL = env("CHECK_MODEL", "yes").lower() not in ("no", "0", "false")  # check tool calling on start

PROMPT_FILE = HERE / "prompt.md"
THREADS_DIR = HERE / ".threads"   # each Slack thread's conversation, so a restart doesn't forget it
