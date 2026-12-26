"""Today's review summary from the terminal (read-only; Anki open with AnkiConnect).

The same summary Haribon shows in Anki (Tools > Haribon: Review progress), built by
haribon/summary.py from the review log, read here through AnkiConnect
(http://127.0.0.1:8765). --claude adds the coaching note (coach.py), with the
same 5/60-minute rules and the same saved history as the add-on's button.

Settings come from the add-on's config (haribon/config.json, overridden by
your saved haribon/meta.json); the flags below override both.

Usage:
  python3 tools/review_summary.py               # today
  python3 tools/review_summary.py --days-ago 1  # yesterday
  python3 tools/review_summary.py --claude      # plus Claude's coaching note
                                                # (your Claude Code login; sends
                                                # the summary to Anthropic)
Options:
  --deck NAME        top deck ("" = every deck)
  --data-dir DIR     folder with lookalikes.tsv / conjugation.tsv
  --profile-file F   text file about what you've studied (for --claude)
  --anki-profile P   Anki profile to read (switches back afterwards)
  --rollover H       hour the Anki day starts (Preferences > Review; default 4)
  --force            with --claude: skip the confirmation (never the 5-minute block)
  --coach claude|ollama, --ollama-model M   override the add-on's coach settings
"""

import argparse
import datetime
import json
import os
import sys
import time
import urllib.request
from contextlib import contextmanager

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ADDON = os.path.join(ROOT, "haribon")
sys.path.insert(0, ADDON)
import summary  # noqa: E402
import coach  # noqa: E402

ANKICONNECT = os.environ.get("ANKICONNECT_URL", "http://127.0.0.1:8765")


def anki(action, **params):
    req = json.dumps({"action": action, "version": 6, "params": params}).encode()
    try:
        with urllib.request.urlopen(ANKICONNECT, req, timeout=60) as r:
            reply = json.load(r)
    except OSError as e:
        sys.exit(f"Can't reach AnkiConnect at {ANKICONNECT} ({e}). Is Anki open?")
    if reply.get("error"):
        sys.exit(f"AnkiConnect {action}: {reply['error']}")
    return reply.get("result")


@contextmanager
def anki_profile(name):
    """Open profile `name` for the block, then the previous one again."""
    before = anki("getActiveProfile") if name else None
    if name and name != before:
        anki("loadProfile", name=name)
    try:
        yield
    finally:
        if name and before and name != before:
            anki("loadProfile", name=before)


def addon_config():
    cfg = {}
    for path, key in ((os.path.join(ADDON, "config.json"), None),
                      (os.path.join(ADDON, "meta.json"), "config")):
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            cfg.update(data.get(key, {}) if key else data)
        except (OSError, ValueError):
            pass
    return cfg


def day_start(days_ago, rollover):
    """ms epoch where the Anki day `days_ago` days back starts."""
    now = datetime.datetime.now()
    start = now.replace(hour=rollover, minute=0, second=0, microsecond=0)
    if now < start:
        start -= datetime.timedelta(days=1)
    start -= datetime.timedelta(days=days_ago)
    return int(start.timestamp() * 1000)


def collect(days_ago, deck):
    """Reviews of the last days_ago + LOOKBACK_DAYS + 1 days, and their cards."""
    span = days_ago + summary.LOOKBACK_DAYS + 1
    cids = anki("findCards", query=f"{summary.deck_search(deck)} rated:{span}") or []
    if not cids:
        return [], {}
    by_card = anki("getReviewsOfCards", cards=[str(c) for c in cids]) or {}
    reviews = [{"id": r["id"], "cid": int(cid), "ease": r["ease"], "time": r["time"],
                "type": r["type"]} for cid, rs in by_card.items() for r in rs]
    info = anki("cardsInfo", cards=cids) or []
    notes = {n["noteId"]: n for n in anki(
        "notesInfo", notes=sorted({c["note"] for c in info})) or []}
    cards = {}
    for c in info:
        fields = c["fields"]
        if "Front" in fields:
            front = fields["Front"]["value"]
        else:   # first field, as the add-on does
            front = min(fields.values(), key=lambda f: f["order"])["value"] if fields else ""
        cards[c["cardId"]] = {"front": front, "deck": c["deckName"],
                              "tags": notes.get(c["note"], {}).get("tags", []),
                              "lapses": c["lapses"], "ivl": c["interval"], "queue": c["queue"]}
    return reviews, cards


def main_(argv):
    cfg = addon_config()
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--days-ago", type=int, default=0)
    p.add_argument("--rollover", type=int, default=4)
    p.add_argument("--deck", default=cfg.get("deck", summary.ROOT_DECK))
    p.add_argument("--data-dir", default=cfg.get("data_dir", ""))
    p.add_argument("--profile-file", default=cfg.get("profile_file", ""))
    p.add_argument("--anki-profile")
    p.add_argument("--claude", action="store_true", help="add Claude's coaching note")
    p.add_argument("--force", action="store_true")
    p.add_argument("--coach", choices=("claude", "ollama"), help="override config \"coach\"")
    p.add_argument("--ollama-model", help="override config \"ollama_model\"")
    args = p.parse_args(argv)
    if args.coach:
        cfg["coach"] = args.coach
    if args.ollama_model:
        cfg["ollama_model"] = args.ollama_model
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    data = summary.data_dir(args.data_dir)
    with anki_profile(args.anki_profile):
        start = day_start(args.days_ago, args.rollover)
        end = start + 86400000
        reviews, cards = collect(args.days_ago, args.deck)
        reviews = [r for r in reviews if r["id"] < end]
        s = summary.summarize(reviews, cards, start, summary.load_repo(data), args.deck)
    print("\n".join(summary.render(s)))
    if args.claude and s["reviews"]:
        profile = args.profile_file
        if profile and not os.path.isabs(os.path.expanduser(profile)):
            profile = os.path.join(data, profile)
        ask_claude(s, start, args.force, profile, cfg)


def ask_claude(s, start, force, profile, cfg):
    """Same rules and history as the add-on's Ask Claude button."""
    hist = coach.history_path(ADDON)
    history = coach.load_history(hist)
    day = datetime.date.fromtimestamp(start / 1000).isoformat()
    last = history[-1] if history else None
    verdict, minutes = coach.gate(last and last.get("time"), time.time(),
                                  cfg.get("ask_block_minutes", coach.BLOCK_MINUTES),
                                  cfg.get("ask_confirm_minutes", coach.CONFIRM_MINUTES))
    if verdict == "block":
        print(f"\nYou asked Claude {coach.ago(minutes)} ago; try again in a few minutes. "
              "Last note:\n\n" + last["note"], file=sys.stderr)
        sys.exit(1)
    if verdict == "confirm" and not force:
        if not sys.stdin.isatty():
            sys.exit(f"You asked Claude {coach.ago(minutes)} ago; add --force to ask again.")
        if input(f"\nYou asked Claude {coach.ago(minutes)} ago. Ask again? [y/N] ").lower() != "y":
            return
    print(f"\nAsking {coach.coach_name(cfg)}…", file=sys.stderr)
    try:
        note = coach.ask_coach(cfg, summary.render_full(s), profile,
                               coach.previous_notes(history, day))
    except RuntimeError as e:
        print(e, file=sys.stderr)
        sys.exit(1)
    rate = round(100 * s["passed"] / s["reviews"])
    coach.save_note(hist, {"day": day, "time": time.time(), "reviews": s["reviews"],
                           "passed": f"{rate}%", "note": note})
    print(f"\nCoach ({coach.coach_name(cfg)})\n" + note)


if __name__ == "__main__":
    main_(sys.argv[1:])
