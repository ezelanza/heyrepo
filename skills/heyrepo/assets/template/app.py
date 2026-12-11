"""The Slack side: answers DMs and @mentions, and runs a command only when an allowed person taps Run.

The bot pulls the repo again every REFRESH_MINUTES, and when someone sends it "refresh". New skills
and changed steps apply to new threads right away.

Start it with:  .venv/bin/python app.py
"""
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
import uuid

from slack_bolt import App
from slack_bolt.adapter.socket_mode import SocketModeHandler
from slack_sdk.errors import SlackApiError

import project
import settings
from agent import Agent, ModelError, check_tool_calling, commands_in

sys.stdout.reconfigure(line_buffering=True)   # show each line right away, also under `slack run`
app = App(token=settings.SLACK_BOT_TOKEN)
conversations: dict[str, list] = {}   # Slack thread -> conversation with the model, also saved in THREADS_DIR
waiting: dict[str, str] = {}          # button id -> command waiting for a tap
busy = threading.Lock()               # a refresh never runs while a command is running, and the reverse


last_refresh = {"at": "", "summary": ""}   # for questions like "did you refresh the docs?"
ABOUT_REFRESH = re.compile(r"\b(refresh(ed)?|pull(ed)?|sync(ed)?|up to date|latest)\b", re.IGNORECASE)
ABOUT_ME = re.compile(r"\b(you|your|docs?|repo|skills?|project)\b", re.IGNORECASE)


def refresh() -> str:
    """Pull the repo and reload its skills and AGENTS.md. Returns a one-line summary."""
    global folder, skills, agent
    with busy:
        before = project.commit(folder) if "folder" in globals() else ""
        folder = project.fetch(settings.PROJECT, settings.PROJECT_REF, settings.CACHE_DIR)
        skills = project.load_skills(folder)
        after = project.commit(folder)
        agent = Agent(folder, skills, project.read_agents_md(folder), project.status(settings.PROJECT, after, skills, settings.REFRESH_MINUTES))
    change = f"{before} -> {after}" if before and before != after else (after or "local folder")
    summary = f"{settings.PROJECT} at {change}: {len(skills)} skill{'' if len(skills) == 1 else 's'} ({', '.join(skills) or 'none'})"
    last_refresh.update(at=time.strftime("%Y-%m-%d %H:%M"), summary=summary)
    return summary


def about_refresh() -> str:
    """The bot's own refresh state, from the code instead of the model: a small model guesses at it."""
    note = f" The last pull was skipped: {project.last_pull_note}" if project.last_pull_note else ""
    every = f"every {settings.REFRESH_MINUTES} minutes" if settings.REFRESH_MINUTES else "only when asked"
    return (f"I last refreshed at {last_refresh['at']}: {last_refresh['summary']}.{note}\n"
            f"I refresh {every}. Send `refresh` to do it now.")


def refresh_every(minutes: int) -> None:
    while True:
        time.sleep(minutes * 60)
        try:
            print(refresh())
        except Exception as error:   # a failed pull keeps the skills the bot already has
            print(f"Refresh failed, keeping the current skills: {error}")


startup_summary = refresh()


def mark_as_read(client, channel: str, ts: str) -> None:
    """Put 👀 on the message right away, so people know the bot got it while the model thinks."""
    try:
        client.reactions_add(channel=channel, timestamp=ts, name="eyes")
    except SlackApiError as error:
        print(f"Couldn't add 👀 ({error.response['error']}). Restart slack run, or paste manifest.json again and reinstall the app.")


def reply_in_thread(client, channel: str, thread: str, question: str) -> None:
    if question.strip().lower() == "refresh":
        try:
            text = refresh()
        except Exception as error:
            text = f"Refresh failed, keeping the current skills: {error}"
        client.chat_postMessage(channel=channel, thread_ts=thread, text=text)
        return

    if "?" in question and ABOUT_REFRESH.search(question) and ABOUT_ME.search(question):
        client.chat_postMessage(channel=channel, thread_ts=thread, text=about_refresh())
        return

    proposed: list[str] = []

    def propose(command: str, why: str) -> str:
        proposed.append(command.strip())
        post_run_button(client, channel, thread, command, why)
        return "Posted with a Run button. Wait for the person; don't assume it ran."

    # Show moving dots while the model works, then replace them with the answer
    writing = client.chat_postMessage(channel=channel, thread_ts=thread, text=THINKING[0])
    done = threading.Event()
    dots = threading.Thread(target=animate, args=(client, channel, writing["ts"], done), daemon=True)
    dots.start()
    history = conversation(thread)
    history[0] = agent.new_conversation()[0]   # the current instructions and status, even in an old thread
    try:
        answer = agent.answer(history, question, propose)
    except ModelError as error:
        answer = f"I couldn't reach the model. {error}"
        print(f"Model error: {error}")
    except Exception as error:
        answer = f"Something went wrong: {error}"
        print(f"Answer failed: {error!r}")
    finally:
        done.set()
        dots.join()   # so a last frame can't land on top of the answer
        save(thread)
    text, blocks = for_slack(answer)
    client.chat_update(channel=channel, ts=writing["ts"], text=text, blocks=blocks)
    # Some models paste commands instead of proposing them: offer those with a Run button too
    for command in [c for c in commands_in(answer) if c not in proposed][:3]:
        post_run_button(client, channel, thread, command, "From the answer above:")


# Characters models use that read oddly in Slack: non-breaking hyphens, long dashes, special spaces
PLAIN = str.maketrans({"\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2014": "-",
                       "\u00a0": " ", "\u202f": " "})
MARKDOWN_LIMIT = 12000   # Slack's limit for the markdown blocks in one message


def unindent_code(text: str) -> str:
    """Move code blocks to the left edge. Slack shows a code block indented under a list item as plain text."""
    lines, indent = [], None
    for line in text.splitlines():
        stripped = line.lstrip(" ")
        if stripped.startswith("```"):
            if indent is None:
                indent = len(line) - len(stripped)   # an opening fence
            else:
                indent = None                        # a closing fence
            lines.append(stripped)
        elif indent:
            lines.append(line[indent:] if line[:indent].strip() == "" else line.lstrip(" "))
        else:
            lines.append(line)
    return "\n".join(lines)


def for_slack(answer: str) -> tuple[str, list[dict]]:
    """The model writes standard Markdown; a markdown block makes Slack render it (bold, lists, code blocks)."""
    answer = unindent_code(answer.translate(PLAIN).strip() or "(no answer)")[:MARKDOWN_LIMIT]
    return answer[:3000], [{"type": "markdown", "text": answer}]


def conversation(thread: str) -> list[dict]:
    """A thread's conversation with the model. Saved to disk, so a restart doesn't make the bot forget it."""
    if thread not in conversations:
        path = settings.THREADS_DIR / f"{thread}.json"
        try:
            history = json.loads(path.read_text())
            history[0] = agent.new_conversation()[0]   # the current instructions, in case they changed
        except (OSError, ValueError, IndexError):
            history = agent.new_conversation()
        conversations[thread] = history
    return conversations[thread]


def save(thread: str) -> None:
    try:
        settings.THREADS_DIR.mkdir(parents=True, exist_ok=True)
        (settings.THREADS_DIR / f"{thread}.json").write_text(json.dumps(conversations[thread]))
    except (OSError, KeyError) as error:
        print(f"Couldn't save thread {thread}: {error}")


THINKING = ["●○○", "○●○", "○○●", "○●○"]


def animate(client, channel: str, ts: str, done: threading.Event) -> None:
    """Move the dots every 1.5 seconds (Slack allows about 50 edits a minute), for up to 5 minutes."""
    for step in range(1, 200):
        if done.wait(1.5):
            return
        try:
            client.chat_update(channel=channel, ts=ts, text=THINKING[step % len(THINKING)])
        except SlackApiError:
            pass   # a skipped frame doesn't matter


def post_run_button(client, channel: str, thread: str, command: str, why: str) -> None:
    button_id = uuid.uuid4().hex[:12]
    waiting[button_id] = command
    client.chat_postMessage(channel=channel, thread_ts=thread, text=f"Run this? {command}", blocks=[
        {"type": "section", "text": {"type": "mrkdwn", "text": f"{why}\n```{command}```"}},
        {"type": "actions", "elements": [
            {"type": "button", "text": {"type": "plain_text", "text": "Run"}, "style": "primary",
             "action_id": "run", "value": button_id},
            {"type": "button", "text": {"type": "plain_text", "text": "Cancel"},
             "action_id": "cancel", "value": button_id}]}])


def run_command(command: str, progress=None) -> tuple[str, str]:
    """Run a command in the project folder. Returns (exit code, the end of its output).

    Every PROGRESS_SECONDS it calls progress(seconds so far, last lines of output), so Slack can show it's alive.
    """
    output: list[str] = []
    process = subprocess.Popen(command, shell=True, cwd=folder, text=True, bufsize=1, start_new_session=True,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    reader = threading.Thread(target=lambda: output.extend(process.stdout), daemon=True)
    reader.start()
    started = time.monotonic()
    while True:
        try:
            code = process.wait(timeout=settings.PROGRESS_SECONDS)
            break
        except subprocess.TimeoutExpired:
            elapsed = int(time.monotonic() - started)
            if elapsed >= settings.COMMAND_TIMEOUT:
                os.killpg(process.pid, signal.SIGKILL)   # the shell and everything it started
                process.wait()
                reader.join(5)
                return "timeout", tail(output) + f"\nStopped after {settings.COMMAND_TIMEOUT} seconds."
            if progress:
                progress(elapsed, tail(output, 600))
    reader.join(5)
    return str(code), tail(output) or "(no output)"


def tail(lines: list[str], limit: int | None = None) -> str:
    """The end of a command's output, at most `limit` characters (MAX_OUTPUT by default)."""
    return "".join(lines)[-(limit or settings.MAX_OUTPUT):].strip()


# ---- Slack events -------------------------------------------------------------------

@app.event("app_mention")
def on_mention(event, client):
    question = re.sub(r"<@[A-Z0-9]+>", "", event["text"]).strip()
    mark_as_read(client, event["channel"], event["ts"])
    reply_in_thread(client, event["channel"], event.get("thread_ts", event["ts"]), question)


@app.event("message")
def on_direct_message(event, client):
    if event.get("channel_type") == "im" and not event.get("bot_id") and not event.get("subtype"):
        mark_as_read(client, event["channel"], event["ts"])
        reply_in_thread(client, event["channel"], event.get("thread_ts", event["ts"]), event["text"])


@app.action("run")
def on_run(ack, body, client):
    ack()
    channel, message, user = body["channel"]["id"], body["message"], body["user"]["id"]
    if user not in settings.ALLOWED_USERS:
        client.chat_postEphemeral(channel=channel, user=user, text=(
            f"Only the people in ALLOWED_USERS can run commands. Your member ID is `{user}`. To allow yourself, "
            f"add it to ALLOWED_USERS in .env (comma-separated) and restart the bot."))
        print(f"Run tapped by {user}, who isn't in ALLOWED_USERS")
        return
    command = waiting.pop(body["actions"][0]["value"], None)
    if command is None:
        client.chat_update(channel=channel, ts=message["ts"], text="This command already ran or expired.", blocks=[])
        return

    client.chat_update(channel=channel, ts=message["ts"], text=f"Running: {command}", blocks=[])

    def progress(seconds: int, last_lines: str) -> None:
        minutes, secs = divmod(seconds, 60)
        text = f"Running: `{command}` (still going, {minutes}m {secs:02d}s)"
        if last_lines:
            text += f"\n```{last_lines}```"
        try:
            client.chat_update(channel=channel, ts=message["ts"], text=text, blocks=[])
        except SlackApiError:
            pass   # a missed update doesn't matter

    with busy:
        code, output = run_command(command, progress)
    thread = message.get("thread_ts", message["ts"])
    client.chat_postMessage(channel=channel, thread_ts=thread, text=f"`{command}` exited {code}\n```{output}```")
    conversation(thread).append({"role": "user", "content": f"I ran `{command}`. Exit code {code}. Output:\n{output}"})
    save(thread)


@app.action("cancel")
def on_cancel(ack, body, client):
    ack()
    waiting.pop(body["actions"][0]["value"], None)
    client.chat_update(channel=body["channel"]["id"], ts=body["message"]["ts"], text="Cancelled, nothing ran.", blocks=[])


if __name__ == "__main__":
    print(startup_summary)
    if settings.CHECK_MODEL:
        try:
            problem = check_tool_calling()
        except ModelError as error:
            problem = str(error)
        if problem:
            sys.exit(f"Model check failed: {problem}")
        print(f"Model check passed: {settings.LLM_MODEL} calls tools.")
    if not settings.ALLOWED_USERS:
        print("ALLOWED_USERS is empty: nobody can run commands yet. Tap Run in Slack to see your member ID.")
    if settings.REFRESH_MINUTES > 0:
        threading.Thread(target=refresh_every, args=(settings.REFRESH_MINUTES,), daemon=True).start()
    try:
        SocketModeHandler(app, settings.SLACK_APP_TOKEN).start()
    except KeyboardInterrupt:   # Ctrl+C, or `slack run` restarting the bot after a change
        print("Stopped.")
