#!/usr/bin/env python3
"""Claude Code PreToolUse hook: stop secrets before they land in files or commits.

What it checks (Python 3 standard library only, no installs):
- Write / Edit / MultiEdit: blocks writing to a secrets file (.env, .dev.vars,
  *.pem, *.key, id_rsa*, credentials.json) and blocks new text that looks like
  a real secret (see PATTERNS below).
- Bash: on `git commit`, scans the added lines of the staged diff for the same
  patterns and blocks secrets files being committed; on `git add`, blocks a
  secrets file named on the command line. For `git add X && git commit` in one
  command it also checks what the add is about to stage. Commands can be on
  several lines, in ( ) subshells, or after cd / git -C.

Known limits: git run through env / sudo / bash -c / scripts is not seen;
the add pre-scan stops reading files after PRESCAN_MAX_BYTES / _SECONDS and
then allows; a Meta/Threads token right after '/' or '-' is not caught;
`git commit <paths>` without a prior add is not scanned; the generic rule only
catches quoted values named api_key / secret / token / password.

Exit codes (Claude Code hooks contract):
- 0 = allow.
- 2 = block; the one-line reason on stderr is shown to Claude. The matched
  value is never printed.

Fail open: any bug, unparsable input or git error exits 0 silently, so a hook
problem can never stop all work. This is a safety net, not a guarantee.
"""
import json
import os
import re
import shlex
import subprocess
import sys
import time

# ---------------------------------------------------------------------------
# Secrets files (matched on the file's base name).
# ---------------------------------------------------------------------------
ALLOWED_ENV_FILES = {".env.example", ".env.sample", ".env.template"}
SECRET_FILE_EXACT = {".env", ".dev.vars", "credentials.json"}
SECRET_FILE_SUFFIXES = (".pem", ".key")
SECRET_FILE_PREFIXES = ("id_rsa",)


def is_secret_file(path):
    name = os.path.basename(str(path).rstrip("/\\"))
    if not name:
        return False
    if name in ALLOWED_ENV_FILES:
        return False
    if name in SECRET_FILE_EXACT:
        return True
    if name.startswith(".env."):
        return True
    if name.endswith(SECRET_FILE_SUFFIXES):
        return True
    if name.startswith(SECRET_FILE_PREFIXES):
        return True
    return False


# ---------------------------------------------------------------------------
# Secret patterns. Short list on purpose: precision over recall, so ordinary
# code never gets blocked. Each entry: (rule name, compiled regex, value group).
# ---------------------------------------------------------------------------
_END = r"(?![A-Za-z0-9_])"  # token must end here (not mid-identifier)
_B64_END = r"(?![A-Za-z0-9_+/=])"  # ... and not continue as base64

PATTERNS = [
    # PEM private key block header (RSA, EC, OPENSSH, plain, ...).
    ("private key block", re.compile(r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----"), 0),
    # GitHub personal / OAuth / user / server tokens and fine-grained PATs.
    ("GitHub token", re.compile(r"(?<![A-Za-z0-9_])(?:ghp|gho|ghu|ghs)_[A-Za-z0-9]{20,}" + _END), 0),
    ("GitHub token", re.compile(r"(?<![A-Za-z0-9_])github_pat_[A-Za-z0-9_]{20,}"), 0),
    # AWS access key id.
    ("AWS access key id", re.compile(r"(?<![A-Za-z0-9])AKIA[0-9A-Z]{16}(?![A-Za-z0-9])"), 0),
    # Slack bot / app / user / refresh / legacy tokens.
    ("Slack token", re.compile(r"(?<![A-Za-z0-9])xox[baprs]-[A-Za-z0-9-]{10,}"), 0),
    # Brevo (Sendinblue) API key.
    ("Brevo API key", re.compile(r"(?<![A-Za-z0-9])xkeysib-[A-Za-z0-9-]{20,}"), 0),
    # Meta (Facebook) and Threads long-lived access tokens. 60+ characters and
    # must mix upper case, lower case and digits (see _looks_random), so long
    # identifiers like THISIsSomeVeryLongName... do not match. The lookarounds
    # also exclude base64 characters so the middle of a base64 blob (npm
    # integrity hashes, data URIs) does not match. "=" is excluded only AFTER
    # the token (base64 padding), not before, so KEY=EAA... is still caught.
    ("Meta access token", re.compile(r"(?<![A-Za-z0-9_+/\-])EAA[A-Za-z0-9]{60,}" + _B64_END), 0),
    ("Threads access token", re.compile(r"(?<![A-Za-z0-9_+/\-])TH[A-Za-z0-9]{60,}" + _B64_END), 0),
    # Stripe live secret / restricted keys (test keys are fine).
    ("Stripe live key", re.compile(r"(?<![A-Za-z0-9])[sr]k_live_[A-Za-z0-9]{16,}"), 0),
    # Generic: api_key / secret / token / password = "<24+ token chars>".
    # The optional quote after the name covers JSON ("apiKey": "...").
    # The value must look generated (see _looks_like_key), so readable test
    # fixtures like 'local-test-password-01' do not match.
    (
        "hard-coded secret assignment",
        re.compile(
            r"(?i)(?:api[_-]?key|secret|token|password|passwd)[\"']?\s*[:=]\s*[\"']"
            r"([A-Za-z0-9_\-/+=]{24,})[\"']"
        ),
        1,
    ),
]


# A match whose value contains any of these is treated as a placeholder.
# (References like ${{ secrets.X }}, process.env.X or <your-key> never match
# in the first place: their characters are outside every pattern above.)
ALLOWLIST = ("mamu0000", "example", "placeholder", "xxxx", "your_")


def _looks_random(value):
    return (
        any(c.isdigit() for c in value)
        and any(c.islower() for c in value)
        and any(c.isupper() for c in value)
    )


def _looks_like_key(value):
    """Generic rule: needs a letter and a digit, and must not be plain words
    joined by - or _ (like 'local-test-password-01'): those are readable
    fixtures, not generated keys."""
    if not (any(c.isdigit() for c in value) and any(c.isalpha() for c in value)):
        return False
    parts = re.split(r"[-_]", value)
    readable = len(parts) > 1 and all(
        p == "" or (p.isalpha() and p.islower()) or p.isdigit() for p in parts
    )
    return not readable


# Extra checks a match must pass to count (precision over recall).
_RULE_CHECKS = {
    "Meta access token": _looks_random,
    "Threads access token": _looks_random,
    "hard-coded secret assignment": _looks_like_key,
}


def find_secret(text):
    """Return (rule name, 1-based line number) of the first secret, or None."""
    if not text or not isinstance(text, str):
        return None
    for rule, regex, group in PATTERNS:
        for m in regex.finditer(text):
            value = m.group(group)
            low = value.lower()
            if any(a in low for a in ALLOWLIST):
                continue
            extra = _RULE_CHECKS.get(rule)
            if extra and not extra(value):
                continue
            return rule, text.count("\n", 0, m.start()) + 1
    return None


# ---------------------------------------------------------------------------
# Block helper: one plain line on stderr, never the secret itself.
# ---------------------------------------------------------------------------
class Blocked(Exception):
    pass


def block(message):
    raise Blocked(message)


HINT = "Value hidden. Put real secrets in env vars / secret storage; placeholders like mamu0000 are allowed."


# ---------------------------------------------------------------------------
# File edits.
# ---------------------------------------------------------------------------
def check_edit(tool_name, tool_input):
    path = tool_input.get("file_path") or ""
    if path and is_secret_file(path):
        block(
            "Blocked by guard_secrets: '%s' is a secrets file and must not be written by Claude. "
            "Use a .env.example with placeholders instead." % os.path.basename(path)
        )
    texts = []
    if tool_name == "Write":
        texts.append(tool_input.get("content"))
    elif tool_name == "Edit":
        texts.append(tool_input.get("new_string"))
    elif tool_name == "MultiEdit":
        for edit in tool_input.get("edits") or []:
            if isinstance(edit, dict):
                texts.append(edit.get("new_string"))
    for text in texts:
        hit = find_secret(text)
        if hit:
            rule, _line = hit
            block("Blocked by guard_secrets: possible %s in %s. %s" % (rule, path or "the new text", HINT))


# ---------------------------------------------------------------------------
# Bash: git add / git commit.
# ---------------------------------------------------------------------------
_SEP_CHARS = set(";&|()\n")
# git global options that take a separate value.
_GIT_OPTS_WITH_VALUE = {"-c", "-C", "--git-dir", "--work-tree", "--namespace", "--exec-path"}
MAX_FILE_BYTES = 1_000_000
MAX_UNTRACKED_FILES = 2000
# Total budget for reading untracked files in the add pre-scan. When it runs
# out the rest is allowed (fail open) so the hook never hits its 10 s timeout.
PRESCAN_MAX_BYTES = 50_000_000
PRESCAN_MAX_SECONDS = 6.0
_START = time.monotonic()


_HEREDOC_WORD = re.compile(r"-?[ \t]*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1")


def _heredoc_words(line, stack):
    """Return the heredoc delimiters started on this line.

    Only a real `<<WORD` / `<<-WORD` counts: not `<<<` (here-string), not
    inside quotes, not inside `$(( ))` arithmetic. `stack` carries the open
    quote / $( / $(( context across lines and is updated in place."""
    words, i, n = [], 0, len(line)
    while i < n:
        c, top = line[i], (stack[-1] if stack else "")
        if top == "'":
            if c == "'":
                stack.pop()
            i += 1
            continue
        if c == "\\":
            i += 2
            continue
        if line.startswith("$((", i):
            stack.append("$((")
            i += 3
            continue
        if line.startswith("$(", i):
            stack.append("$(")
            i += 2
            continue
        if top == "$((":
            if line.startswith("))", i):
                stack.pop()
                i += 2
            else:
                i += 1
            continue
        if top == '"':
            if c == '"':
                stack.pop()
            i += 1
            continue
        # Top level or inside $( ) / ( ): a command context.
        if c in "'\"":
            stack.append(c)
        elif c == "(":
            stack.append("(")
        elif c == ")" and top in ("$(", "("):
            stack.pop()
        elif c == "#" and (i == 0 or line[i - 1] in " \t;&|("):
            break  # comment
        elif line.startswith("<<", i):
            if line.startswith("<<<", i):
                i += 3
                continue
            m = _HEREDOC_WORD.match(line, i + 2)
            if m:
                words.append(m.group(2))
                i = m.end()
                continue
            i += 2
            continue
        i += 1
    return words


def _strip_heredocs(command):
    """Drop heredoc bodies (e.g. a commit message) so odd quotes in them
    cannot confuse the splitter. The line holding the << stays."""
    out, waiting, stack = [], [], []
    for line in command.split("\n"):
        if waiting:
            if line.strip() == waiting[0]:
                waiting.pop(0)
            continue
        out.append(line)
        waiting = _heredoc_words(line, stack)
    return "\n".join(out)


def _split_segments(command):
    """Split a shell command into simple-command token lists (best effort).
    Newlines, ; & | && || and ( ) outside quotes all end a command."""
    command = _strip_heredocs(command)
    try:
        lexer = shlex.shlex(command, posix=True, punctuation_chars=";&|()\n")
        lexer.whitespace = " \t\r"
        lexer.commenters = ""  # shlex comments would swallow the newline separator
        lexer.whitespace_split = True
        tokens = list(lexer)
    except ValueError:
        tokens = []
        for part in re.split(r"[;&|()\n]+", command):
            tokens.extend(part.split() + [";"])
    segments, current = [], []
    for tok in tokens:
        if tok and set(tok) <= _SEP_CHARS:
            if current:
                segments.append(current)
            current = []
        else:
            current.append(tok)
    if current:
        segments.append(current)
    return segments


def _parse_git(tokens):
    """If tokens run git, return (extra -C dir or None, subcommand, args)."""
    i = 0
    # Skip leading VAR=value assignments.
    while i < len(tokens) and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", tokens[i]):
        i += 1
    if i >= len(tokens) or os.path.basename(tokens[i]) != "git":
        return None
    i += 1
    cdir = None
    while i < len(tokens) and tokens[i].startswith("-"):
        opt = tokens[i]
        if opt in _GIT_OPTS_WITH_VALUE:
            if opt == "-C" and i + 1 < len(tokens):
                cdir = tokens[i + 1] if cdir is None else os.path.join(cdir, tokens[i + 1])
            i += 2
        else:
            i += 1
    if i >= len(tokens):
        return None
    return cdir, tokens[i], tokens[i + 1:]


def _git(cwd, args):
    """Run git and return stdout bytes, or None on any failure."""
    try:
        out = subprocess.run(["git"] + args, cwd=cwd or None, capture_output=True, timeout=8)
    except Exception:
        return None
    if out.returncode != 0:
        return None
    return out.stdout


def _git_diff(cwd, args):
    out = _git(cwd, ["diff", "-U0", "--no-color", "--no-ext-diff"] + args)
    return None if out is None else out[:10_000_000].decode("utf-8", "replace")


def _git_names(cwd, args):
    """File names from a git command run with -z (no quoting, any characters)."""
    out = _git(cwd, args)
    if not out:
        return []
    return [n.decode("utf-8", "surrogateescape") for n in out.split(b"\0") if n]


def _check_names(names, where):
    for name in names:
        if is_secret_file(name):
            return "Blocked by guard_secrets: %s file '%s' is a secrets file; keep it out of git (.gitignore, git restore --staged)." % (where, name)
    return None


def scan_diff(diff):
    """Return a block message for the first secret in a diff's added lines, or None."""
    current = None
    in_hunk = False
    for line in diff.splitlines():
        if line.startswith("diff --git "):
            in_hunk = False
            current = None
            continue
        if not in_hunk:
            if line.startswith("+++ "):
                target = line[4:]
                current = target[2:] if target.startswith("b/") else target
            elif line.startswith("@@"):
                in_hunk = True
            continue
        if line.startswith("@@"):
            continue
        if line.startswith("+"):
            hit = find_secret(line[1:])
            if hit:
                return "Blocked by guard_secrets: possible %s in changes to %s. %s" % (hit[0], current or "a file", HINT)
    return None


def _add_scope(args):
    """Turn `git add` args into (pathspecs, include_untracked, include_ignored)."""
    paths, untracked, force, seen_dashdash = [], True, False, False
    for a in args:
        if not seen_dashdash and a == "--":
            seen_dashdash = True
        elif not seen_dashdash and a.startswith("-"):
            if a in ("-u", "--update"):
                untracked = False
            elif a == "--force" or re.match(r"^-[A-Za-z]*f[A-Za-z]*$", a):
                force = True
        else:
            paths.append(a)
    return (paths or [":/"]), untracked, force


def scan_pending_add(gitcwd, args):
    """`git add X && git commit` in one command: the hook runs before the add,
    so check what the add is about to stage (tracked changes + untracked files)."""
    paths, untracked, force = _add_scope(args)
    problem = _check_names(_git_names(gitcwd, ["diff", "--name-only", "-z", "--diff-filter=d", "--"] + paths), "changed")
    if problem:
        return problem
    diff = _git_diff(gitcwd, ["--"] + paths)
    if diff:
        problem = scan_diff(diff)
        if problem:
            return problem
    if not untracked:
        return None
    ls = ["ls-files", "-o", "-z"] + ([] if force else ["--exclude-standard"]) + ["--"] + paths
    names = _git_names(gitcwd, ls)[:MAX_UNTRACKED_FILES]
    problem = _check_names(names, "new")
    if problem:
        return problem
    budget = PRESCAN_MAX_BYTES
    for name in names:
        if budget <= 0 or time.monotonic() - _START > PRESCAN_MAX_SECONDS:
            return None  # budget used up: allow rather than time out
        try:
            full = os.path.join(gitcwd or os.getcwd(), name)
            if os.path.getsize(full) > MAX_FILE_BYTES:
                continue
            with open(full, "rb") as f:
                data = f.read()
            budget -= len(data)
        except OSError:
            continue
        if b"\0" in data:
            continue  # binary
        hit = find_secret(data.decode("utf-8", "replace"))
        if hit:
            return "Blocked by guard_secrets: possible %s in new file %s. %s" % (hit[0], name, HINT)
    return None


def check_bash(tool_input, cwd):
    command = tool_input.get("command") or ""
    if "git" not in command:
        return
    here = cwd
    pending_adds = []  # (git cwd, args) of `git add` earlier in this command
    for tokens in _split_segments(command):
        if tokens and tokens[0] == "cd" and len(tokens) > 1:
            here = os.path.join(here or os.getcwd(), os.path.expanduser(tokens[1]))
            continue
        parsed = _parse_git(tokens)
        if not parsed:
            continue
        cdir, sub, args = parsed
        gitcwd = os.path.join(here or os.getcwd(), cdir) if cdir else here
        if sub == "add":
            for arg in args:
                if not arg.startswith("-") and is_secret_file(arg):
                    block("Blocked by guard_secrets: 'git add' of secrets file '%s'. Keep it untracked (.gitignore)." % os.path.basename(arg))
            pending_adds.append((gitcwd, args))
        elif sub == "commit":
            # Staged file names (-M so a rename shows its new name; -z so
            # empty, binary and non-ASCII paths are all listed). Deletions are
            # left out (--diff-filter=d): removing a secrets file is the fix.
            problem = _check_names(
                _git_names(gitcwd, ["diff", "--cached", "--name-only", "-z", "-M", "--diff-filter=d"]), "staged")
            diff = None if problem else _git_diff(gitcwd, ["--cached"])
            problem = problem or (scan_diff(diff) if diff else None)
            # `git commit -a` also commits unstaged changes to tracked files.
            if not problem and any(a == "--all" or re.match(r"^-[A-Za-z]*a[A-Za-z]*$", a) for a in args):
                problem = _check_names(_git_names(gitcwd, ["diff", "--name-only", "-z", "--diff-filter=d"]), "changed")
                diff = None if problem else _git_diff(gitcwd, [])
                problem = problem or (scan_diff(diff) if diff else None)
            for add_cwd, add_args in pending_adds:
                if problem:
                    break
                problem = scan_pending_add(add_cwd, add_args)
            if problem:
                block(problem)


# ---------------------------------------------------------------------------
def main():
    try:
        data = json.loads(sys.stdin.read())
        if not isinstance(data, dict):
            return 0
        tool_name = data.get("tool_name") or ""
        tool_input = data.get("tool_input") or {}
        if not isinstance(tool_input, dict):
            return 0
        cwd = data.get("cwd") if isinstance(data.get("cwd"), str) else None
        if tool_name in ("Write", "Edit", "MultiEdit"):
            check_edit(tool_name, tool_input)
        elif tool_name == "Bash":
            check_bash(tool_input, cwd)
        return 0
    except Blocked as b:
        sys.stderr.write(str(b) + "\n")
        return 2
    except Exception:
        return 0  # fail open: a hook bug must never block all work


if __name__ == "__main__":
    sys.exit(main())
