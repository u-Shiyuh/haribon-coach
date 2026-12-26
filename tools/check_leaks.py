"""Check Haribon for leaked information before publishing (read-only).

Looks at everything that would be public:
  1. the files git would publish (tracked, plus untracked files not ignored)
  2. the whole commit history: every version of every file, commit messages,
     author and committer names and emails, every file path ever added
  3. the built package, dist/haribon.ankiaddon, if it exists

For:
  - secrets: API keys and tokens (Anthropic, OpenAI-style sk- keys, GitHub,
    Google, AWS, Slack, Stripe), private keys, password-like assignments
  - personal paths: /Users/<name>, /home/<name>, C:\\Users\\<name>
  - email addresses not on the allowed list below
  - private words from .leakcheck-private (gitignored, one per line: your
    work email, real name, username, other projects; never committed, so
    the list itself can't leak)
  - files that must never be public: .env, meta.json (your Anki settings),
    user_files/ (saved coaching notes), Anki collections, keys, credentials
  - files over 1 MB

Matches are shown masked. Exit status 1 if anything is found.

Usage:
  python3 tools/check_leaks.py
"""

import os
import re
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRIVATE_LIST = os.path.join(ROOT, ".leakcheck-private")
PACKAGE = os.path.join(ROOT, "dist", "haribon.ankiaddon")
PACKAGE_FILES = {"__init__.py", "summary.py", "coach.py", "chooser.py", "config.json", "config.md",
                 "README.md", "manifest.json"}
MAX_BYTES = 1_000_000

# Public on purpose: the README contact and the Co-Authored-By line.
ALLOWED_EMAILS = {"xmatthewochoa@gmail.com", "noreply@anthropic.com"}
ALLOWED_EMAIL_DOMAINS = ("users.noreply.github.com",)

SECRETS = [
    ("Anthropic API key", r"sk-ant-[A-Za-z0-9_\-]{20,}"),
    ("sk- style API key", r"\bsk-[A-Za-z0-9_\-]{20,}"),
    ("GitHub token", r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}"),
    ("Google API key", r"\bAIza[0-9A-Za-z_\-]{35}"),
    ("AWS access key", r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    ("Slack token", r"\bxox[abposr]-[A-Za-z0-9\-]{10,}"),
    ("Stripe key", r"\b[rs]k_(?:live|test)_[A-Za-z0-9]{16,}"),
    ("Notion token", r"\b(?:secret_|ntn_)[A-Za-z0-9]{30,}"),
    ("private key", r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    ("password or token assignment",
     r"(?i)\b(?:password|passwd|secret|api_key|apikey|token)\b\s*[:=]\s*['\"][^'\"\s]{8,}['\"]"),
]
PATHS = [("personal path", r"(?:/Users/|/home/)(?!runner/|<)[A-Za-z0-9._\-]+"),
         ("personal path", r"(?i)C:\\\\?Users\\\\?[A-Za-z0-9._\-]+")]
EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
FORBIDDEN = re.compile(r"(?:^|/)(?:\.env(?:\..*)?|meta\.json|user_files/.*|.*\.anki2|.*\.apkg|"
                       r".*\.colpkg|.*\.pem|.*\.key|id_rsa.*|id_ed25519.*|credentials.*|"
                       r".*coach_history\.jsonl)$")


def git(*args):
    return subprocess.run(["git", "-C", ROOT, *args], capture_output=True, text=True,
                          errors="replace").stdout


def mask(text):
    text = text.strip()
    return text if len(text) <= 6 else text[:3] + "…" + text[-2:]


def private_words():
    try:
        with open(PRIVATE_LIST, encoding="utf-8") as f:
            return [w.strip() for w in f if w.strip() and not w.startswith("#")]
    except OSError:
        return []


def scan_text(text, where, words, found):
    for label, pattern in SECRETS + PATHS:
        for m in re.finditer(pattern, text):
            found.append((where, label, mask(m.group(0))))
    for m in EMAIL.finditer(text):
        if re.search(r"[A-Z]", m.group(0).split("@")[1]):
            continue        # mixed-case domain: a random ID (e.g. an Anki guid), not an email
        email = m.group(0).lower()
        if email in ALLOWED_EMAILS or email.endswith(ALLOWED_EMAIL_DOMAINS):
            continue
        if email.split("@")[1] in ("example.com", "example.org"):
            continue
        found.append((where, "email address", mask(email)))
    low = text.lower()
    for w in words:
        if w.lower() in low:
            found.append((where, "private word", mask(w)))


def check_files(words, found):
    files = git("ls-files", "--cached", "--others", "--exclude-standard").splitlines()
    for f in files:
        if FORBIDDEN.search(f):
            found.append((f, "file that must not be public", f))
        path = os.path.join(ROOT, f)
        if not os.path.isfile(path):
            continue
        if os.path.getsize(path) > MAX_BYTES:
            found.append((f, "large file", f"{os.path.getsize(path)} bytes"))
        with open(path, "rb") as fh:
            data = fh.read()
        if b"\0" in data[:8000]:
            continue        # binary
        scan_text(data.decode("utf-8", "replace"), f, words, found)
    return files


def check_history(words, found):
    if not git("rev-parse", "--verify", "HEAD").strip():
        return 0, []
    commits = git("rev-list", "--all").split()
    people = sorted(set(git("log", "--all", "--format=%an <%ae>%n%cn <%ce>").splitlines()) - {""})
    for p in people:
        scan_text(p, "commit author/committer", words, found)
    scan_text(git("log", "--all", "--format=%B"), "commit messages", words, found)
    for path in set(git("log", "--all", "--name-only", "--format=").split("\n")) - {""}:
        if FORBIDDEN.search(path):
            found.append(("history", "file that must not be public was committed", path))
    # Every added line of every commit, so deleted secrets still count.
    for line in git("log", "--all", "-p", "--format=commit %h", "--no-color").splitlines():
        if line.startswith("commit "):
            where = f"history {line.split()[1]}"
        elif line.startswith("+") and not line.startswith("+++"):
            scan_text(line[1:], where, words, found)
    return len(commits), people


def check_package(words, found):
    if not os.path.exists(PACKAGE):
        return None
    with zipfile.ZipFile(PACKAGE) as z:
        names = z.namelist()
        for n in names:
            if n not in PACKAGE_FILES:
                found.append(("dist/haribon.ankiaddon", "unexpected file in package", n))
            else:
                scan_text(z.read(n).decode("utf-8", "replace"),
                          f"dist/haribon.ankiaddon:{n}", words, found)
    return names


def main():
    words = private_words()
    found = []
    files = check_files(words, found)
    n_commits, people = check_history(words, found)
    package = check_package(words, found)
    print(f"Files that would be published: {len(files)}")
    print(f"Commits checked: {n_commits}")
    print(f"Package: {'checked' if package else 'not built'}")
    print(f"Private words: {len(words)}" + ("" if words else
          "  (none: add your work email, real name, username to .leakcheck-private)"))
    if people:
        print("Names and emails on commits (public once pushed):")
        for p in people:
            print("  " + p)
    if not found:
        print("\nNo leaks found.")
        return 0
    print(f"\n{len(found)} finding(s):")
    for where, label, what in sorted(set(found)):
        print(f"  {where}: {label}: {what}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
