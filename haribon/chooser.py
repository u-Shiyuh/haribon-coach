"""Tools > Haribon: Settings. A small window to pick who writes the
coaching note behind the Ask button: summary only, Claude Code or Ollama (with
a live status for each), and the coaches that are coming, greyed out."""

import html

from aqt import mw
from aqt.qt import (QButtonGroup, QComboBox, QDialog, QDialogButtonBox, QLabel,
                    QRadioButton, QVBoxLayout)

from . import coach


def choose_coach(parent=None):
    """Show the chooser. Returns True if the user saved a choice."""
    name = __name__.split(".")[0]
    cfg = mw.addonManager.getConfig(name) or {}
    dialog = QDialog(parent or mw)
    dialog.setWindowTitle("Haribon: Settings")
    layout = QVBoxLayout(dialog)
    intro = QLabel("Who should write your coaching note when you press <b>Ask</b>? "
                   "The daily summary itself never needs AI.")
    intro.setWordWrap(True)
    layout.addWidget(intro)
    group = QButtonGroup(dialog)
    radios = {}
    models = None
    for o in coach.coach_options(cfg):
        radio = QRadioButton(o["label"] + ("  (coming soon)" if o["soon"] else ""), dialog)
        radio.setEnabled(not o["soon"])
        radio.setChecked(o["key"] == cfg.get("coach"))
        group.addButton(radio)
        radios[o["key"]] = radio
        layout.addWidget(radio)
        colour = "#2a2" if o["ready"] and not o["soon"] else "#888"
        text = html.escape(o["about"])
        if o["status"] and not o["soon"]:
            text += f"<br><span style='color:{colour}'>{html.escape(o['status'])}</span>"
        info = QLabel(f"<small>{text}</small>", dialog)
        info.setWordWrap(True)
        info.setContentsMargins(24, 0, 0, 6)
        layout.addWidget(info)
        if o["key"] == "ollama" and o["models"]:
            models = QComboBox(dialog)
            models.addItems(o["models"])
            if cfg.get("ollama_model") in o["models"]:
                models.setCurrentText(cfg["ollama_model"])
            models.setContentsMargins(24, 0, 0, 6)
            layout.addWidget(models)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save
                               | QDialogButtonBox.StandardButton.Cancel)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    if not dialog.exec():
        return False
    chosen = next((k for k, r in radios.items() if r.isChecked()), None)
    if not chosen:
        return False
    cfg = mw.addonManager.getConfig(name) or {}
    cfg["coach"] = chosen
    if chosen == "ollama" and models is not None:
        cfg["ollama_model"] = models.currentText()
    mw.addonManager.writeConfig(name, cfg)
    return True
