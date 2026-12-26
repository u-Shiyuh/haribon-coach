# Haribon: daily review coach for Anki

Named after the Philippine eagle, which sees everything from up high. Haribon looks over your day's
Anki reviews and tells you where to improve.

## At a glance

After your reviews, Haribon shows a short report: how many cards you reviewed and passed, which
cards you missed (with hints such as the look-alike you probably confused), each deck's pass rate,
and two or three concrete tips. Press **Ask** for a written coaching note from an AI coach that
remembers your last two days.

An example report (shortened):

```
Today: 301 reviews · 79% passed · 31 new · 31 min

Missed today (51)
  菜 ×4  [Core Kanji]   mixed up with 茶?
  次 ×3  [Core Kanji]   mixed up with 吹?

By deck
  Core Kanji: 72% of 140  ⚠
  Words: 86% of 98

Where to improve
  • Under the 80% aim: Core Kanji 72%. Lower its new cards a day for a few days.
  • Look-alikes mixed up: 菜/茶, 次/吹. Review them side by side.
```

## Current support

| | Status |
|---|---|
| Daily summary and tips (rules only, offline) | ✅ Ready |
| Any deck, any note type (reads `Front` or the first field) | ✅ Ready |
| Ask **Claude** (your Claude Code login, no API key) | ✅ Ready |
| Saved notes, building on the last two days | ✅ Ready |
| Ask limits (5-minute block, 60-minute confirmation) | ✅ Ready |
| **Choose your AI coach** (Tools → Haribon: Settings, with a live status for each) | ✅ Ready |
| Ask a **local model** (Ollama) | 🧪 Experimental: built, not yet tried with a real model |
| Gemini CLI | 🗓️ Planned |
| Hosted coach (no setup: Haribon runs the AI, optional paid plan) | 🗓️ Planned |
| Anki | Tested on Anki 26.9.3 |
| macOS | ✅ Tested |
| AnkiWeb listing (install by add-on code, automatic updates) | 🗓️ Planned; install from the `.ankiaddon` file for now |

## What it does

- **Review progress** (Tools → Haribon: Review progress, and once a day when you finish your reviews):
  - your reviews and pass rate, and the cards you missed, with hints
  - the pass rate per deck, against an 80% aim
  - a few tips: decks under the aim, topics or forms you keep missing, hard cards (leeches),
    look-alike mix-ups, slow answers
  - **rules only**: no AI, no network, and it never changes your cards
- **Ask Claude** (optional): a short written coaching note on *why* you're missing things, with one
  concrete action per point.
  - It runs your own [Claude Code](https://claude.com/claude-code) login on your computer: no API
    key, but it counts toward your Claude usage.
  - It sends the day's summary (and your profile file, if you set one) to Anthropic. Claude gets no
    tools, so it can't read or change anything on your computer.
  - Notes are saved on your computer only (`user_files/` in the add-on folder). Today's note shows
    again when you reopen the window, and Claude builds on your last two days' notes, so it can say
    what improved.
  - Asking again is blocked for 5 minutes after a note, and needs a confirmation up to 60 minutes.
  - **Or a local model with [Ollama](https://ollama.com)** (`"coach": "ollama"` in the settings):
    free, private, nothing leaves your computer. Notes are usually weaker than Claude's; a model
    of about 8B (e.g. `qwen3:8b`) needs about 8 GB of free memory.
  - More choices are planned: Gemini CLI, and a hosted coach that needs no setup.

## Install

- **From this repo:** click **Code → Download ZIP**, unzip it, and copy the `haribon` folder into
  Anki's add-ons folder (Tools → Add-ons → View Files). Restart Anki.
- **From a file:** once a release is published, download `haribon.ankiaddon` from the
  [Releases](https://github.com/u-Shiyuh/haribon-coach/releases) page, then Tools → Add-ons →
  Install from file, and restart Anki.
- **From AnkiWeb:** planned. Once listed, you'll be able to install it by its add-on code and get
  updates automatically.

Then pick your coach in **Tools → Haribon: Settings** (or the *change* link in the Haribon: Review progress window): summary only, Claude Code or Ollama. It shows whether each one is ready on your computer. The first time you press **Ask**, it opens by itself.

For Ask Claude, install Claude Code and log in once (`claude`, then `/login`). For Ollama, install it, open it, and download a model (`ollama pull qwen3:8b`).

## All settings (Tools → Add-ons → Haribon → Config)

The coach is easiest to pick in **Tools → Haribon: Settings**. Everything else is here:

| Setting | Meaning |
|---|---|
| `deck` | Top deck to summarise, e.g. `Japanese`; `""` = every deck |
| `learner` | Who Claude is coaching, e.g. `an N4 learner of Japanese` |
| `profile_file` | Optional text file about what you've studied, sent to Claude |
| `data_dir` | Optional folder with `lookalikes.tsv` / `conjugation.tsv` (extra hints, below) |
| `popup_when_done` | Show the summary once a day after your last review |
| `claude_path` | Where the `claude` command is, if not in the usual places |
| `coach` | `none`, `claude` or `ollama`; easier with **Tools → Haribon: Settings** |
| `ollama_model` | Ollama model, e.g. `qwen3:8b`; empty = the first installed |
| `ollama_url` | Where Ollama runs; default `http://127.0.0.1:11434` |
| `ask_block_minutes` | No new Claude note this soon after the last one (default 5) |
| `ask_confirm_minutes` | Ask for confirmation this soon after the last note (default 60) |

**Extra hints, if you have them:**
- Tags on your notes: `topic_<name>` (topics you keep missing), `form_<name>` (conjugation forms),
  `leech`.
- `lookalikes.tsv` in `data_dir`: two look-alike characters per line, tab-separated (`未	末`).
  Haribon then says "mixed up with 末?" when you miss both.
- `conjugation.tsv` in `data_dir`: conjugation drills; the rule column is shown when you miss one.

Haribon reads a card's `Front` field, or its first field if it has none.

## Feature requests and bugs

Have an idea or found a problem? [Open an issue](https://github.com/u-Shiyuh/haribon-coach/issues/new/choose)
and pick *Feature request* or *Bug report*.

Found a **security problem**? Please report it privately instead: see [SECURITY.md](SECURITY.md).

## Contact

Questions, bugs or ideas: xmatthewochoa@gmail.com, or open an issue on this repo.

## Support and refunds

Haribon is free. If you'd like to support it, you can
[buy me a coffee](https://buymeacoffee.com/xmatthewocd) or sponsor it on
[GitHub Sponsors](https://github.com/sponsors/u-Shiyuh), once or monthly. Support is voluntary and
isn't required for any feature. Support payments are non-refundable, except for mistakes (for example, a duplicate payment):
email the address above and it will be refunded.

## Licence

[AGPL-3.0](LICENSE), as AnkiWeb requires for add-ons.
