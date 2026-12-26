"""Ask Claude for a coaching note on today's review summary.

Runs the Claude Code CLI headless (`claude -p`) with today's summary (the
rules-based text from summary.render) and a short excerpt of the optional
profile file, and returns its note as text. It uses the user's own Claude
subscription (counts toward its usage limits) and sends that text to
Anthropic. Claude gets no tools (it can't read or change files), no MCP
servers, and the session isn't saved; it runs in a temporary empty folder.
No Anki imports: the add-on and tools/review_summary.py --claude share it.
"""

import json
import os
import re
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request

TIMEOUT = 180           # seconds
OLLAMA_TIMEOUT = 300    # a local model can take a while to load the first time
OLLAMA_URL = "http://127.0.0.1:11434"   # default for config "ollama_url"
BLOCK_MINUTES = 5       # config "ask_block_minutes": no new note this soon
CONFIRM_MINUTES = 60    # config "ask_confirm_minutes": ask first this soon
PREVIOUS_DAYS = 2       # earlier days' notes Claude sees
PROFILE_CHARS = 6000    # how much of the profile file goes in
# Where the CLI usually lives; an app started from the Dock has a bare PATH.
CANDIDATES = ["~/.local/bin/claude", "/opt/homebrew/bin/claude",
              "/usr/local/bin/claude", "~/.claude/local/claude"]

LEARNER = "a language learner"   # default for config "learner"
SYSTEM = """You are a friendly, precise language tutor coaching {learner} \
who studies with Anki. You get today's review summary (computed by rules from \
the review log) and an excerpt of their learner profile (what they have \
studied). Write a short coaching note in English, plain text, at most 180 words:
1. One sentence on how today went.
2. Two or three concrete points on *why* they are missing things (patterns \
across the missed cards: shared kanji parts, readings, a grammar rule), each \
with one specific action for the next session. Name the actual cards.
3. One sentence of encouragement.
Use only what the summary and profile show; don't invent reviews. Words in \
the studied language are fine (with readings where the learner needs them). \
Plain text only: no markdown (no **bold**, no headings, no tables)."""


def history_path(addon_dir):
    """The saved notes, one JSON object per line, in the add-on's user_files
    folder (Anki keeps that folder on updates; gitignored in the repo)."""
    return os.path.join(addon_dir, "user_files", "coach_history.jsonl")


def load_history(path):
    """Saved notes, oldest first: {"day", "time", "reviews", "passed", "note"}."""
    out = []
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    out.append(json.loads(line))
                except ValueError:      # a damaged line; skip it
                    pass
    except OSError:
        pass
    return out


def save_note(path, entry):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def today_note(history, day):
    """Today's latest note, or None."""
    notes = [h for h in history if h.get("day") == day]
    return notes[-1] if notes else None


def previous_notes(history, day, n=PREVIOUS_DAYS):
    """The latest note of each of the n most recent earlier days, newest first."""
    by_day = {}
    for h in history:
        if h.get("day", "") < day:
            by_day[h["day"]] = h
    return [by_day[d] for d in sorted(by_day, reverse=True)[:n]]


def gate(last_time, now, block=BLOCK_MINUTES, confirm=CONFIRM_MINUTES):
    """("block" | "confirm" | "ok", minutes since the last note). User's rules
    (2026-12-26): under `block` minutes no new note; under `confirm` minutes
    ask first; after that, ask freely."""
    if not last_time:
        return "ok", None
    minutes = max(0.0, (now - last_time) / 60)
    if minutes < block:
        return "block", minutes
    if minutes < confirm:
        return "confirm", minutes
    return "ok", minutes


def ago(minutes):
    if minutes < 1:
        return "less than a minute"
    m = int(minutes)
    return f"{m} minute{'s' if m != 1 else ''}"


def find_claude(configured=""):
    """Path of the claude CLI, or None."""
    for p in [configured] + CANDIDATES:
        if p:
            p = os.path.expanduser(p)
            if os.path.isfile(p) and os.access(p, os.X_OK):
                return p
    return shutil.which("claude")


def profile_excerpt(path):
    """The learner profile (optional) without its log of lessons, trimmed."""
    if not path:
        return ""
    try:
        with open(os.path.expanduser(path), encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return ""
    text = re.split(r"\n## Where lesson vocabulary goes", text)[0]
    return text[:PROFILE_CHARS]


def prompt(summary_text, profile, previous=()):
    """The user message: today's summary, earlier days' notes (so Claude can
    say what improved), and the profile."""
    parts = [f"Today's review summary:\n\n{summary_text}"]
    if previous:
        lines = [f"[{p['day']}] {p.get('reviews', '?')} reviews, "
                 f"{p.get('passed', '?')} passed. Your note then:\n{p['note']}" for p in previous]
        parts.append("Your notes from earlier days (newest first). Say briefly what improved "
                     "and what still slips; don't repeat advice that already worked:\n\n"
                     + "\n\n".join(lines))
    parts.append(f"Learner profile (excerpt):\n\n{profile or '(not available)'}")
    return "\n\n".join(parts)


def ask(summary_text, profile_path="", claude_path="", learner=LEARNER, previous=()):
    """Claude's note (str). Raises RuntimeError with a readable message."""
    exe = find_claude(claude_path)
    if not exe:
        raise RuntimeError("Claude Code isn't installed where the add-on can find it. "
                           "Set claude_path in the add-on's config.")
    # This process's environment, minus a parent Claude Code session's variables
    # (they'd point the CLI at that session instead of the saved login).
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("CLAUDE", "ANTHROPIC"))}
    env["PATH"] = os.pathsep.join([os.path.dirname(exe), env.get("PATH", "/usr/bin:/bin")])
    cmd = [exe, "-p", "--tools", "", "--strict-mcp-config", "--no-session-persistence",
           "--system-prompt", SYSTEM.format(learner=learner or LEARNER), "--output-format", "text"]
    with tempfile.TemporaryDirectory() as empty:
        try:
            done = subprocess.run(cmd, input=prompt(summary_text, profile_excerpt(profile_path), previous),
                                  capture_output=True, text=True, timeout=TIMEOUT,
                                  cwd=empty, env=env)
        except subprocess.TimeoutExpired:
            raise RuntimeError(f"Claude didn't answer within {TIMEOUT} seconds.")
        except OSError as e:
            raise RuntimeError(f"Couldn't start Claude Code: {e}")
    out = (done.stdout or "").strip()
    if done.returncode != 0 or not out:
        err = (done.stderr or out or "no output").strip().splitlines()
        msg = err[-1] if err else "no output"
        if "login" in msg.lower():
            msg += " (open Terminal, run `claude`, then /login)"
        raise RuntimeError(f"Claude Code failed: {msg}")
    return clean(out)


def clean(text):
    """The window shows plain text: drop a model's <think> block, markdown
    emphasis and heading marks if they slip in."""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    text = re.sub(r"\*\*(.+?)\*\*|__(.+?)__", lambda m: m.group(1) or m.group(2), text)
    return re.sub(r"(?m)^#+\s*", "", text).strip()


def _ollama(url, path, payload=None, timeout=10):
    req = urllib.request.Request(url.rstrip("/") + path,
                                 data=json.dumps(payload).encode() if payload else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def ollama_models(url=OLLAMA_URL):
    """Names of the models Ollama has installed ([] if it isn't running)."""
    try:
        return [m["name"] for m in _ollama(url, "/api/tags", timeout=3).get("models", [])]
    except (OSError, ValueError):
        return []


def ask_ollama(summary_text, profile_path="", model="", url=OLLAMA_URL, learner=LEARNER,
               previous=()):
    """A local model's note through Ollama's HTTP API (nothing leaves this
    computer; the model gets only text, no tools). Raises RuntimeError."""
    url = url or OLLAMA_URL
    installed = ollama_models(url)
    if not installed:
        raise RuntimeError(f"Ollama isn't running at {url}. Install it from ollama.com, "
                           "open it, and download a model (e.g. `ollama pull qwen3:8b`).")
    model = model or installed[0]
    if model not in installed and f"{model}:latest" not in installed:
        raise RuntimeError(f"Ollama has no model {model!r}. Installed: {', '.join(installed)}. "
                           f"Run `ollama pull {model}` or set ollama_model.")
    payload = {"model": model, "stream": False, "messages": [
        {"role": "system", "content": SYSTEM.format(learner=learner or LEARNER)},
        {"role": "user", "content": prompt(summary_text, profile_excerpt(profile_path), previous)}]}
    try:
        out = _ollama(url, "/api/chat", payload, OLLAMA_TIMEOUT)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Ollama failed: {e.read().decode(errors='replace')[:200]}")
    except OSError as e:
        raise RuntimeError(f"Ollama didn't answer ({e}).")
    note = clean((out.get("message") or {}).get("content", ""))
    if not note:
        raise RuntimeError("Ollama returned an empty note.")
    return note


# The choices in Tools > Haribon: Settings. "soon" ones are shown greyed out.
COACHES = [
    ("none", "Summary only (no AI)", "The rules-based summary and tips. Nothing is sent anywhere."),
    ("claude", "Claude Code", "Your own Claude Code login: no API key; counts toward your Claude "
     "usage. Sends the day's summary to Anthropic."),
    ("ollama", "Ollama (local model)", "A model on this computer: free and private, nothing leaves "
     "it. Notes are usually weaker than Claude's."),
    ("gemini", "Gemini CLI", "Coming soon."),
    ("hosted", "Hosted coach (no setup)", "Coming soon: Haribon runs the AI for you."),
]
SOON = {"gemini", "hosted"}


def coach_options(cfg):
    """Each coach with whether it's usable on this computer right now, for the
    chooser: [{"key", "label", "about", "soon", "ready", "status", "models"}]."""
    out = []
    for key, label, about in COACHES:
        o = {"key": key, "label": label, "about": about, "soon": key in SOON,
             "ready": key == "none", "status": "", "models": []}
        if key == "claude":
            exe = find_claude(cfg.get("claude_path", ""))
            o["ready"] = bool(exe)
            o["status"] = (f"Found: {exe}" if exe else "Not found. Install Claude Code and log in "
                           "once (`claude`, then /login), or set claude_path.")
        elif key == "ollama":
            o["models"] = ollama_models(cfg.get("ollama_url", OLLAMA_URL))
            o["ready"] = bool(o["models"])
            o["status"] = (f"Running, {len(o['models'])} model(s) installed." if o["models"] else
                           "Not running, or no model downloaded. Install it from ollama.com, "
                           "then `ollama pull qwen3:8b`.")
        elif o["soon"]:
            o["status"] = "Coming soon."
        out.append(o)
    return out


def coach_name(cfg):
    """Shown on the button and above the note."""
    if not cfg.get("coach"):
        return "coach"
    if cfg.get("coach") == "ollama":
        return f"Ollama ({cfg['ollama_model']})" if cfg.get("ollama_model") else "Ollama"
    return "Claude"


def ask_coach(cfg, summary_text, profile_path="", previous=()):
    """The note from the coach chosen in config "coach" ("claude" or "ollama")."""
    learner = cfg.get("learner", LEARNER)
    if cfg.get("coach") == "ollama":
        return ask_ollama(summary_text, profile_path, cfg.get("ollama_model", ""),
                          cfg.get("ollama_url", OLLAMA_URL), learner, previous)
    return ask(summary_text, profile_path, cfg.get("claude_path", ""), learner, previous)
