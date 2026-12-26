"""Haribon: a daily review coach for Anki.

Tools > Haribon: Review progress (and once a day when the day's reviews are done) shows
a summary of today's reviews built by rules (summary.py): pass rate, missed
cards with hints, decks under aim, and tips. It reads the review log and
changes nothing. The optional "Ask" button (coach.py) sends that summary
to a coach for a written note: Claude through the user's own Claude Code
login, or a local model through Ollama; notes are saved in user_files/ on this computer.
"""

import datetime
import html
import os
import time

from aqt import gui_hooks, mw
from aqt.qt import (QAction, QDialog, QDialogButtonBox, QLabel, QMessageBox, QPushButton,
                    QTextBrowser, QVBoxLayout)

from . import chooser, coach, summary

def _anki_day():
    """Today's date as Anki counts days (it rolls over at the next-day hour)."""
    return datetime.date.fromtimestamp(mw.col.sched.day_cutoff - 86400).isoformat()


def _today_summary():
    """Build the summary from the open collection's review log."""
    col = mw.col
    root_deck = _config().get("deck", summary.ROOT_DECK)
    start = (col.sched.day_cutoff - 86400) * 1000
    since = start - summary.LOOKBACK_DAYS * 86400000
    rows = col.db.all("select id, cid, ease, time, type from revlog where id >= ?", since)
    reviews = [{"id": i, "cid": c, "ease": e, "time": t, "type": ty} for i, c, e, t, ty in rows]
    cards = {}
    for cid in {r["cid"] for r in reviews}:
        try:
            card = col.get_card(cid)
        except Exception:       # deleted since
            continue
        deck = col.decks.name(card.odid or card.did)
        if not summary.in_scope(deck, root_deck):
            continue
        note = card.note()
        front = note["Front"] if "Front" in note.keys() else note.fields[0]
        cards[cid] = {"front": front, "deck": deck, "tags": list(note.tags),
                      "lapses": card.lapses, "ivl": card.ivl, "queue": card.queue}
    repo = summary.load_repo(summary.data_dir(_config().get("data_dir", "")))
    return summary.summarize(reviews, cards, start, repo, root_deck)


def show_summary():
    if not mw.col:
        return
    s = _today_summary()
    base = summary.render_html(s)
    dialog = QDialog(mw)
    dialog.setWindowTitle("Haribon: Review progress")
    layout = QVBoxLayout(dialog)
    view = QTextBrowser(dialog)
    view.setHtml(base)
    layout.addWidget(view)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
    buttons.rejected.connect(dialog.reject)
    cfg0 = _config()
    name = coach.coach_name(cfg0)
    local = cfg0.get("coach") == "ollama"
    # Which coach is chosen, and a link to change it (Tools > Haribon: Settings).
    chosen = {"none": "Coach: none (summary only)", "": "Coach: not chosen yet"}.get(
        cfg0.get("coach", ""), f"Coach: {name}")
    pick = QLabel(f"<small>{html.escape(chosen)} · <a href='#'>change</a></small>", dialog)
    pick.linkActivated.connect(lambda _: chooser.choose_coach(dialog) and (dialog.close(), show_summary()))
    layout.addWidget(pick)
    ask = QPushButton(f"Ask {name}", dialog)
    ask.setToolTip("A coaching note from a model on this computer (Ollama); nothing leaves it"
                   if local else
                   "A coaching note from Claude, through your Claude Code login "
                   "(sends this summary to Anthropic)")
    ask.setEnabled(bool(s["reviews"]))
    if cfg0.get("coach") != "none":
        buttons.addButton(ask, QDialogButtonBox.ButtonRole.ActionRole)

    hist_path = coach.history_path(os.path.dirname(os.path.realpath(__file__)))
    day = _anki_day()

    def note_html(entry, title):
        when = time.strftime("%H:%M", time.localtime(entry["time"]))
        label = f"{title} <small>({entry['day']} {when})</small>"
        return (f"<h4>{label}</h4>" + "".join(
            f"<p>{html.escape(p)}</p>" for p in entry["note"].split("\n") if p.strip()))

    def redraw(extra_top=""):
        history = coach.load_history(hist_path)
        top = extra_top
        mine = coach.today_note(history, day)
        if mine and not extra_top:
            top = note_html(mine, f"Coach ({name}), today")
        bottom = ""
        prev = coach.previous_notes(history, day, 1)
        if prev:
            bottom = "<hr>" + note_html(prev[0], "Previous note")
        view.setHtml((top + "<hr>" if top else "") + base + bottom)

    redraw()    # today's note shows without asking again

    def on_ask():
        cfg = _config()
        if not cfg.get("coach"):        # first use: pick a coach, then ask from a fresh window
            if chooser.choose_coach(dialog):
                dialog.close()
                show_summary()
            return
        history = coach.load_history(hist_path)
        last = history[-1] if history else None
        verdict, minutes = coach.gate(last and last.get("time"), time.time(),
                                      cfg.get("ask_block_minutes", coach.BLOCK_MINUTES),
                                      cfg.get("ask_confirm_minutes", coach.CONFIRM_MINUTES))
        if verdict == "block":
            wait = cfg.get("ask_block_minutes", coach.BLOCK_MINUTES) - minutes
            QMessageBox.information(
                dialog, "Too soon",
                f"You asked {name} {coach.ago(minutes)} ago. Try again in "
                f"{coach.ago(max(wait, 1))}; the last note is shown in the window.")
            redraw()
            return
        if verdict == "confirm":
            since = s["reviews"] - last.get("reviews", 0) if last.get("day") == day else s["reviews"]
            box = QMessageBox(dialog)
            box.setWindowTitle(f"Ask {name} again?")
            box.setText(f"You asked {name} {coach.ago(minutes)} ago ({since} reviews since). "
                        + ("A new note will say much the same. Ask again?" if local else
                           "A new note uses your Claude usage. Ask again?"))
            again = box.addButton("Ask again", QMessageBox.ButtonRole.AcceptRole)
            box.addButton(QMessageBox.StandardButton.Cancel)
            box.exec()
            if box.clickedButton() != again:
                return
        ask.setEnabled(False)
        ask.setText(f"Asking {name}… (10-60 s)")
        text = summary.render_full(s)
        previous = coach.previous_notes(history, day)
        profile = cfg.get("profile_file", "")
        if profile and not os.path.isabs(os.path.expanduser(profile)):
            profile = os.path.join(summary.data_dir(cfg.get("data_dir", "")), profile)
        mw.taskman.run_in_background(
            lambda: coach.ask_coach(cfg, text, profile, previous), on_done)

    def on_done(future):
        ask.setText(f"Ask {name}")
        ask.setEnabled(True)
        try:
            note = future.result()
        except Exception as e:      # RuntimeError from coach, or anything else
            redraw(f"<p style='color:#c00'>{html.escape(str(e))}</p>")
            return
        rate = round(100 * s["passed"] / s["reviews"]) if s["reviews"] else 0
        coach.save_note(hist_path, {"day": day, "time": time.time(), "reviews": s["reviews"],
                                    "passed": f"{rate}%", "note": note})
        redraw()

    ask.clicked.connect(on_ask)
    layout.addWidget(buttons)
    dialog.resize(720, 640)
    dialog.show()


def _config():
    return mw.addonManager.getConfig(__name__) or {}


def _maybe_popup(new_state, old_state):
    """Once a day, when leaving the reviewer with no reviews left in the configured deck."""
    if old_state != "review" or not mw.col:
        return
    config = _config()
    today = datetime.date.today().isoformat()
    if not config.get("popup_when_done", True) or config.get("last_popup") == today:
        return
    deck = summary.deck_search(config.get("deck", summary.ROOT_DECK))
    if mw.col.find_cards(f"{deck} (is:due OR is:learn)"):
        return
    config["last_popup"] = today
    mw.addonManager.writeConfig(__name__, config)
    show_summary()


# Tools > Haribon: Review progress / Haribon: Settings (flat: one click, user's choice)
_action = QAction("Haribon: Review progress", mw)
_action.triggered.connect(show_summary)
mw.form.menuTools.addAction(_action)
_settings = QAction("Haribon: Settings…", mw)
_settings.triggered.connect(lambda: chooser.choose_coach())
mw.form.menuTools.addAction(_settings)
gui_hooks.state_did_change.append(_maybe_popup)
