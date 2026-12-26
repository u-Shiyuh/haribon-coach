# Security

## Reporting a security problem

Please **don't open a public issue** for a security problem. Report it privately:

- **On GitHub:** [report a vulnerability](https://github.com/u-Shiyuh/haribon-coach/security/advisories/new)
  (Security tab → Report a vulnerability). Only the maintainer can see it.
- **By email:** xmatthewochoa@gmail.com, with "Haribon security" in the subject.

Please include what you found, how to reproduce it, and which version or commit you used. You'll get
a reply within 7 days. Once it's fixed, you'll be credited in the release notes if you'd like.

## What counts

For example:
- the add-on sending your data somewhere it says it doesn't
- the AI coach being able to run commands, or read or change files
- saved notes or settings readable by other apps or users in a way they shouldn't be
- a way for a shared deck or card to make the add-on run code

## How Haribon handles your data

- The summary is built on your computer from Anki's review log. It never changes your cards.
- **Ask Claude** sends the day's summary (and your profile file, if you set one) to Anthropic
  through your own Claude Code login. Claude runs with no tools, in an empty temporary folder, and
  the session isn't saved.
- **Ollama** keeps everything on your computer.
- Saved notes stay in the add-on's `user_files/` folder on your computer.
- Haribon has no server, no analytics and no API keys of its own.
