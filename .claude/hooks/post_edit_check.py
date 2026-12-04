#!/usr/bin/env python3
"""Claude Code PostToolUse hook: cheap syntax check right after a file edit.

By file extension (Python 3 standard library only):
- .json            -> must parse as JSON (known comment-allowed files such as
                      tsconfig.json / wrangler.json are skipped)
- .py              -> must compile (built-in compile(), writes no .pyc files)
- .js / .mjs / .cjs -> `node --check`, only if node is on PATH
- anything else (including .ts) -> skipped

Exit 2 with a short stderr message (file + first error line) so Claude fixes
it straight away. Missing files, unknown types and any hook error exit 0.
"""
import json
import os
import shutil
import subprocess
import sys

# JSON files that tools allow to contain comments (JSONC): don't flag those.
JSONC_NAMES = ("tsconfig", "jsconfig", "devcontainer", "wrangler")
JSONC_DIRS = (".vscode",)


def _is_jsonc(path):
    name = os.path.basename(path)
    parts = os.path.normpath(path).split(os.sep)
    return name.startswith(JSONC_NAMES) or any(d in parts for d in JSONC_DIRS)


def check_json(path):
    if _is_jsonc(path):
        return None
    try:
        with open(path, encoding="utf-8-sig") as f:
            json.load(f)
    except json.JSONDecodeError as e:
        return "line %d col %d: %s" % (e.lineno, e.colno, e.msg)
    except UnicodeDecodeError:
        return None
    return None


def check_py(path):
    with open(path, "rb") as f:
        source = f.read()
    try:
        compile(source, path, "exec", dont_inherit=True)
    except SyntaxError as e:
        return "line %s: %s" % (e.lineno, e.msg)
    except ValueError:
        return None
    return None


def check_js(path):
    node = shutil.which("node")
    if not node:
        return None
    try:
        out = subprocess.run([node, "--check", path], capture_output=True, timeout=8)
    except Exception:
        return None
    if out.returncode == 0:
        return None
    lines = [l.strip() for l in out.stderr.decode("utf-8", "replace").splitlines() if l.strip()]
    # node prints "<file>:<line>", the code, a caret, then "SyntaxError: ...".
    where = lines[0] if lines and lines[0].startswith(path + ":") else ""
    error = next((l for l in lines if "Error" in l), lines[0] if lines else "syntax error")
    line_no = where[len(path) + 1:] if where else ""
    return ("line %s: %s" % (line_no, error) if line_no else error)[:300]


CHECKS = {
    ".json": check_json,
    ".py": check_py,
    ".js": check_js,
    ".mjs": check_js,
    ".cjs": check_js,
}


def main():
    try:
        data = json.loads(sys.stdin.read())
        tool_input = data.get("tool_input") or {}
        path = tool_input.get("file_path") or ""
        if not path:
            return 0
        if not os.path.isabs(path) and isinstance(data.get("cwd"), str):
            path = os.path.join(data["cwd"], path)
        check = CHECKS.get(os.path.splitext(path)[1].lower())
        if not check or not os.path.isfile(path):
            return 0
        problem = check(path)
        if problem:
            sys.stderr.write("Syntax check failed for %s: %s. Please fix it.\n" % (path, problem))
            return 2
        return 0
    except Exception:
        return 0  # fail open


if __name__ == "__main__":
    sys.exit(main())
