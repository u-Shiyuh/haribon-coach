**deck**: the top deck to summarise (e.g. `Japanese`); `""` = every deck.

**learner**: who the Ask Claude note is for, e.g. `an N4 learner of Japanese`.

**profile_file**: optional text file about what you've studied (level, grammar learned), sent to Claude with the summary. A relative path is inside `data_dir`.

**data_dir**: optional folder with `lookalikes.tsv` and `conjugation.tsv` (extra hints; see the README). Empty = this add-on's `user_files` folder.

**popup_when_done** (true/false): show *Haribon: Review progress* once a day, when you leave the reviewer with nothing left due. It's always in Tools > Haribon: Review progress.

**claude_path**: where the Claude Code CLI is, for the *Ask Claude* button. Empty = the usual places (`~/.local/bin/claude`, Homebrew). The button uses your Claude Code login and subscription and sends the day's summary (and the profile file) to Anthropic.

**coach**: `"none"` (summary only, no Ask button), `"claude"` or `"ollama"`; empty = not chosen yet (the first *Ask* opens the chooser). Easiest to set in Tools > Haribon: Settings.

**ollama_model**: the Ollama model to use, e.g. `qwen3:8b`; empty = the first one installed.

**ollama_url**: where Ollama runs (default `http://127.0.0.1:11434`). With Ollama the note is written on your computer: nothing is sent anywhere and it costs nothing, but small models write weaker notes than Claude.

**last_popup**: the date the pop-up last showed (set by the add-on; leave it).

**ask_block_minutes** (5): asking Claude again this soon after the last note isn't allowed; the window shows the last note.

**ask_confirm_minutes** (60): asking again this soon shows a confirmation pop-up first. After it, Ask Claude asks straight away.

Every note is saved in this add-on's `user_files/coach_history.jsonl` (on this computer only): today's note shows as soon as the window opens, the previous day's note shows under the summary, and Claude sees the last two days' notes so it can say what improved.
