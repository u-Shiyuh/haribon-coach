"""Today's review summary: what you reviewed,
what you missed, and where to improve, from Anki's review log.

Rules only, no LLM: every line is a count or a fixed rule over the review log,
the card's deck and tags (topic_*, form_*, leech) and two optional data files
(lookalikes.tsv for look-alike partners, conjugation.tsv for the rule of a
drill). Pure Python with no Anki imports, so the add-on (__init__.py, reading
mw.col) and tools/review_summary.py (reading AnkiConnect) share it and it can
be tested without Anki.

Inputs:
  reviews  [{"id": ms epoch, "cid", "ease": 1-4, "time": ms, "type": 0-4}],
           today's and the last LOOKBACK_DAYS' reviews (older ones are ignored)
  cards    {cid: {"front", "deck", "tags": [..], "lapses", "ivl", "queue"}}
  start    ms epoch where "today" starts (Anki's day cutoff minus one day)
"""

import html
import os
import re
from collections import Counter, defaultdict

ROOT_DECK = ""          # default for config "deck"; "" = every deck
LOOKBACK_DAYS = 7
PASS_AIM = 80           # % of reviews passed; Anki's usual aim is 80-90
SLOW_MS = 15000         # a passed answer slower than this is "slow"
LEECH_LAPSES = 4        # missed this many times in total: a leech candidate
MIN_REVIEWS = 5         # a deck/form needs this many reviews to be judged
MAX_MISSED = 15         # missed cards listed
MAX_PARTNERS = 2        # look-alike partners named per missed kanji
# Lanes count for their home deck in "By deck" (same note, same format).
TOPIC_NAMES = {"color": "Colors", "body": "Body", "family": "Family", "food": "Food",
               "drink": "Drinks", "tableware": "Tableware", "clothes": "Clothes",
               "weather": "Weather", "nature": "Nature", "animals": "Animals",
               "house": "House", "places": "Places", "transport": "Transport",
               "school": "School", "work": "Work", "health": "Health",
               "hobbies": "Hobbies", "shopping": "Shopping", "people": "People"}
_TAGS = re.compile(r"<[^>]+>")


def data_dir(configured=""):
    """Where the optional data files are: config "data_dir", else the add-on's
    own user_files folder (Anki keeps it on updates)."""
    if configured:
        return os.path.expanduser(configured)
    return os.path.join(os.path.dirname(os.path.realpath(__file__)), "user_files")


def _rows(path):
    try:
        with open(path, encoding="utf-8") as f:
            return [l.rstrip("\n").split("\t") for l in f
                    if l.strip() and not l.startswith("#")]
    except OSError:
        return []


def load_repo(root=None):
    """Look-alike partners by kanji, and conjugation rules by card Front. Both
    files are optional: without them those hints are simply left out."""
    root = root or data_dir()
    partners = defaultdict(set)
    for cols in _rows(os.path.join(root, "lookalikes.tsv")):
        if len(cols) >= 2 and cols[0] and cols[1]:
            partners[cols[0]].add(cols[1])
            partners[cols[1]].add(cols[0])
    rules = {}
    for cols in _rows(os.path.join(root, "conjugation.tsv")):
        if len(cols) >= 8:
            rules[f"{cols[0]} · {cols[3]}"] = cols[7]
    return {"partners": partners, "rules": rules}


def short_deck(deck, root_deck=ROOT_DECK):
    if root_deck and deck.startswith(root_deck + "::"):
        return deck.split("::", 1)[1]
    return deck


def in_scope(deck, root_deck=ROOT_DECK):
    return not root_deck or deck == root_deck or deck.startswith(root_deck + "::")


def deck_search(root_deck=ROOT_DECK):
    """Anki search for the decks the summary covers."""
    return f'"deck:{root_deck}*"' if root_deck else "deck:*"


def plain(text):
    return html.unescape(_TAGS.sub("", text or "")).strip()


def _counted(r):
    """A real answer: not a manual reschedule (type 4) or an ease-0 entry."""
    return r.get("type") != 4 and r.get("ease", 0) > 0


def summarize(reviews, cards, start, repo=None, root_deck=ROOT_DECK):
    """The facts for one day, as a dict (render() turns it into lines)."""
    repo = repo or {"partners": {}, "rules": {}}
    reviews = [r for r in reviews if _counted(r) and r["cid"] in cards]
    today = [r for r in reviews if r["id"] >= start]
    week_missed = {r["cid"] for r in reviews if r["ease"] == 1
                   and r["id"] >= start - LOOKBACK_DAYS * 86400000}
    first_seen = {}
    for r in sorted(reviews, key=lambda r: r["id"]):
        first_seen.setdefault(r["cid"], r)
    s = {"reviews": len(today),
         "passed": sum(r["ease"] > 1 for r in today),
         "minutes": round(sum(min(r["time"], 60000) for r in today) / 60000),
         "new": len({r["cid"] for r in today if r["type"] == 0
                     and first_seen[r["cid"]]["id"] >= start}),
         "missed": [], "decks": [], "tips": []}
    if not today:
        return s

    # Missed cards, most-missed first.
    misses = Counter(r["cid"] for r in today if r["ease"] == 1)
    kanji_front = {plain(c["front"]): cid for cid, c in cards.items()}
    for cid, n in misses.most_common():
        c = cards[cid]
        front = plain(c["front"])
        hints = []
        rule = repo["rules"].get(front)
        if rule:
            hints.append(f"rule: {rule}")
        # Look-alikes: the partners also missed this week (a likely mix-up);
        # else at most MAX_PARTNERS studied ones (a new partner can't be confused).
        partners = sorted(repo["partners"].get(front, ()))
        mixed = [p for p in partners if kanji_front.get(p) in week_missed]
        if mixed:
            hints.append("mixed up with " + "、".join(mixed) + "?")
        else:
            seen = [p for p in partners if kanji_front.get(p) in cards
                    and cards[kanji_front[p]].get("queue", 0) != 0]
            if seen:
                hints.append("looks like " + "、".join(seen[:MAX_PARTNERS]))
        topics = [TOPIC_NAMES.get(t[6:], t[6:]) for t in c["tags"] if t.startswith("topic_")]
        if topics:
            hints.append("topic: " + ", ".join(topics))
        if c.get("lapses", 0) >= LEECH_LAPSES or "leech" in c["tags"]:
            hints.append(f"missed {c.get('lapses', 0)} times in all")
        s["missed"].append({"front": front, "times": n, "deck": short_deck(c["deck"], root_deck),
                            "hints": hints})

    # By deck (answers today).
    by_deck = defaultdict(list)
    for r in today:
        by_deck[short_deck(cards[r["cid"]]["deck"], root_deck)].append(r)
    for deck, rs in sorted(by_deck.items(), key=lambda kv: -len(kv[1])):
        rate = round(100 * sum(r["ease"] > 1 for r in rs) / len(rs))
        s["decks"].append({"deck": deck, "reviews": len(rs), "rate": rate,
                           "low": len(rs) >= MIN_REVIEWS and rate < PASS_AIM})

    tips = s["tips"]
    # 1. Decks under the aim: one line, the lowest named for action.
    low = sorted((d for d in s["decks"] if d["low"]), key=lambda d: d["rate"])
    if low:
        listed = ", ".join(f"{d['deck']} {d['rate']}%" for d in low)
        tips.append(f"Under the {PASS_AIM}% aim: {listed}. Lower {low[0]['deck']}'s new "
                    "cards a day for a few days, so its reviews catch up.")
    # 2. Topics missed more than once today.
    topic_miss = Counter()
    topic_all = Counter()
    for r in today:
        for t in cards[r["cid"]]["tags"]:
            if t.startswith("topic_"):
                topic_all[t] += 1
                topic_miss[t] += r["ease"] == 1
    for t, n in topic_miss.most_common():
        if n >= 2:
            tips.append(f"{TOPIC_NAMES.get(t[6:], t[6:])}: {n} of {topic_all[t]} missed. "
                        f"Drill them: Custom Study → study by tag → {t}.")
    # 3. Weakest conjugation form.
    form = defaultdict(lambda: [0, 0])
    for r in today:
        for t in cards[r["cid"]]["tags"]:
            if t.startswith("form_"):
                form[t][0] += r["ease"] > 1
                form[t][1] += 1
    judged = [(p / n, t, p, n) for t, (p, n) in form.items() if n >= 3 and p < n]
    if judged:
        _, t, p, n = min(judged)
        name = t[5:].replace("_", " ").replace("te form", "て-form")
        tips.append(f"Conjugation: {name} is your weakest form today ({p} of {n} right). "
                    "Read the rule line on those cards before the next session.")
    # 4. Leeches.
    leeches = [m["front"] for m in s["missed"]
               if any(h.startswith("missed ") and "in all" in h for h in m["hints"])]
    if leeches:
        tips.append(f"Hard cards (missed {LEECH_LAPSES}+ times): {'、'.join(leeches[:8])}. "
                    "Add a memory hook in the card's note, or suspend and come back later.")
    # 5. Look-alike confusions.
    pairs = [m["front"] for m in s["missed"]
             if any(h.startswith("mixed up with") for h in m["hints"])]
    if pairs:
        tips.append(f"Look-alike mix-ups: {'、'.join(pairs[:8])}. Review their pairs in "
                    "Kanji Look-alikes (the card says which part tells them apart).")
    # 6. Slow answers.
    slow = Counter(short_deck(cards[r["cid"]]["deck"], root_deck) for r in today
                   if r["ease"] > 1 and r["time"] > SLOW_MS)
    if sum(slow.values()) >= 3:
        where = ", ".join(f"{d} {n}" for d, n in slow.most_common(3))
        tips.append(f"Slow answers (over {SLOW_MS // 1000}s, but passed): {sum(slow.values())} "
                    f"({where}). They're not solid yet: press Hard on them, not Good.")
    # 7. A good day.
    rate = 100 * s["passed"] / s["reviews"]
    if not tips and rate >= 90:
        tips.append("Clean day: nothing to fix. Keep the same pace.")
    return s


def render_full(s):
    """The summary as text with every missed card listed (for Claude)."""
    return "\n".join(render(s, max_missed=len(s["missed"])))


def render(s, max_missed=MAX_MISSED):
    """The summary as plain-text lines."""
    if not s["reviews"]:
        return ["No reviews yet today."]
    rate = round(100 * s["passed"] / s["reviews"])
    out = [f"Today: {s['reviews']} reviews · {rate}% passed · {s['new']} new · "
           f"{s['minutes']} min", ""]
    if s["missed"]:
        out.append(f"Missed today ({len(s['missed'])})")
        for m in s["missed"][:max_missed]:
            times = f" ×{m['times']}" if m["times"] > 1 else ""
            hint = f"   {'; '.join(m['hints'])}" if m["hints"] else ""
            out.append(f"  {m['front']}{times}  [{m['deck']}]{hint}")
        if len(s["missed"]) > max_missed:
            out.append(f"  … and {len(s['missed']) - max_missed} more")
        out.append("")
    out.append("By deck")
    for d in s["decks"]:
        out.append(f"  {d['deck']}: {d['rate']}% of {d['reviews']}" + ("  ⚠" if d["low"] else ""))
    out.append("")
    out.append("Where to improve")
    out += [f"  • {t}" for t in s["tips"]] or ["  • Nothing stands out today."]
    return out


def render_html(s):
    """The summary as simple HTML for the add-on's window."""
    esc = html.escape
    if not s["reviews"]:
        return "<p>No reviews yet today.</p>"
    rate = round(100 * s["passed"] / s["reviews"])
    parts = [f"<h3>Today: {s['reviews']} reviews · {rate}% passed · {s['new']} new · "
             f"{s['minutes']} min</h3>"]
    if s["missed"]:
        parts.append(f"<h4>Missed today ({len(s['missed'])})</h4><table>")
        for m in s["missed"][:MAX_MISSED]:
            times = f" ×{m['times']}" if m["times"] > 1 else ""
            parts.append(f"<tr><td style='font-size:1.3em; padding-right:12px'>{esc(m['front'])}"
                         f"{times}</td><td style='color:gray'>{esc(m['deck'])}</td>"
                         f"<td style='padding-left:12px'>{esc('; '.join(m['hints']))}</td></tr>")
        parts.append("</table>")
        if len(s["missed"]) > MAX_MISSED:
            parts.append(f"<p>… and {len(s['missed']) - MAX_MISSED} more</p>")
    parts.append("<h4>By deck</h4><ul>")
    for d in s["decks"]:
        warn = " <b style='color:#c60'>⚠</b>" if d["low"] else ""
        parts.append(f"<li>{esc(d['deck'])}: {d['rate']}% of {d['reviews']}{warn}</li>")
    parts.append("</ul><h4>Where to improve</h4><ul>")
    parts += [f"<li>{esc(t)}</li>" for t in s["tips"]] or ["<li>Nothing stands out today.</li>"]
    parts.append("</ul>")
    return "".join(parts)
