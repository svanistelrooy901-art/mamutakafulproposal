"""Tests for the safety hooks. Run from the repo root:

    python3 -m unittest discover -s .claude/hooks -p 'test_*.py'

Every fake secret below is built by joining pieces at runtime, so this file
never contains a literal secret pattern and does not trip guard_secrets.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
GUARD = os.path.join(HERE, "guard_secrets.py")
POST = os.path.join(HERE, "post_edit_check.py")
SETTINGS = os.path.join(HERE, "..", "settings.json")


def run_hook(script, payload, raw=None):
    stdin = raw if raw is not None else json.dumps(payload)
    out = subprocess.run(
        [sys.executable, script], input=stdin, capture_output=True, text=True, timeout=30
    )
    return out.returncode, out.stderr


def write(content, path="src/app.ts"):
    return run_hook(GUARD, {"tool_name": "Write", "tool_input": {"file_path": path, "content": content}})


# Fake secrets, assembled at runtime.
RAND = "Ab1" * 22  # 66 chars, mixed case + digits
SECRETS = {
    "private key block": "-----BEGIN " + "RSA PRIVATE" + " KEY-----\nMIIE...\n",
    "GitHub ghp": "gh" + "p_" + "A1b2C3d4E5" * 4,
    "GitHub gho": "gh" + "o_" + "Z" * 30,
    "GitHub ghu": "gh" + "u_" + "z9" * 15,
    "GitHub ghs": "gh" + "s_" + "Q" * 24,
    "GitHub fine-grained": "github" + "_pat_" + "11ABCDEFG0_" + "x1" * 20,
    "AWS": "AK" + "IA" + "ABCDEFGHIJ234567",
    "Slack": "xo" + "xb-" + "1234567890-abcdefghij",
    "Brevo": "xkey" + "sib-" + "a1b2c3d4" * 4,
    "Meta": "EA" + "A" + RAND,
    "Threads": "T" + "H" + RAND,
    "Stripe sk": "sk" + "_live_" + "a1B2" * 6,
    "Stripe rk": "rk" + "_live_" + "a1B2" * 6,
    "generic py": "api_" + "key = '" + "q1W2e3R4t5Y6u7I8o9P0a1S2" + "'",
    "generic json": '"apiKey": "' + "q1W2e3R4t5Y6u7I8o9P0a1S2d3" + '"',
    "generic password": 'PASS' + 'WORD="' + "Zz9Yy8Xx7Ww6Vv5Uu4Tt3Ss2" + '"',
    "generic dashed key": "secret: '" + "3f2a9c1e-7b4d-4e0a-9c2b-1d5e8f6a7b3c" + "'",
}


class GuardPatterns(unittest.TestCase):
    def test_each_pattern_blocks_and_never_echoes_value(self):
        for name, secret in SECRETS.items():
            with self.subTest(name):
                if name.startswith("generic"):
                    text = "config:\n  " + secret + "\n"
                else:
                    text = "const x = 1;\nconst cfg = " + json.dumps(secret) + ";\n"
                code, err = write(text)
                self.assertEqual(code, 2, name)
                self.assertIn("guard_secrets", err)
                # The message must not contain the secret or any long chunk of it.
                for piece in (secret, secret[-16:], secret[4:20]):
                    self.assertNotIn(piece, err, name)

    def test_edit_and_multiedit_are_scanned(self):
        secret = SECRETS["GitHub ghp"]
        code, _ = run_hook(GUARD, {"tool_name": "Edit", "tool_input": {
            "file_path": "a.js", "old_string": "x", "new_string": "t = '" + secret + "'"}})
        self.assertEqual(code, 2)
        code, _ = run_hook(GUARD, {"tool_name": "MultiEdit", "tool_input": {
            "file_path": "a.js", "edits": [
                {"old_string": "a", "new_string": "fine"},
                {"old_string": "b", "new_string": SECRETS["Slack"]}]}})
        self.assertEqual(code, 2)
        code, _ = run_hook(GUARD, {"tool_name": "MultiEdit", "tool_input": {
            "file_path": "a.js", "edits": [{"old_string": "a", "new_string": "fine"}]}})
        self.assertEqual(code, 0)

    def test_placeholders_pass(self):
        ok = [
            "THREADS_TOKEN_PRIMARY=mamu0000\n",
            "token: ${{ secrets.THREADS_TOKEN }}\n",
            "const token = process.env.THREADS_TOKEN;\n",
            "api_key = '" + "your_api_key_goes_here_please" + "'\n",
            "secret: '" + "EXAMPLE_SECRET_VALUE_1234567890" + "'\n",
            "password = '" + "xxxxxxxxxxxxxxxxxxxxxxxxxxxxx" + "'\n",
            "token = '" + "placeholder-token-for-tests-only" + "'\n",
            "sk" + "_test_" + "a1B2" * 6 + "\n",  # Stripe test key is fine
        ]
        for text in ok:
            with self.subTest(text):
                self.assertEqual(write(text), (0, ""))

    def test_meta_threads_after_equals_or_quote_still_block(self):
        for name in ("Meta", "Threads"):
            for text in ("TOKEN=" + SECRETS[name] + "\n", "?access_token=" + SECRETS[name] + "&x=1\n",
                         "t = '" + SECRETS[name] + "'\n"):
                with self.subTest(text[:12]):
                    self.assertEqual(write(text)[0], 2)

    def test_base64_edges_pass(self):
        run = "T" + "H" + "aB3" * 22
        # Inside base64 after '/', ending at the string's end (no padding).
        self.assertEqual(write("x = 'Zm9v/" + run + "'\n"), (0, ""))
        # At the start of a base64 string, continuing with '+'.
        self.assertEqual(write("x = '" + run + "+Zm9v=='\n"), (0, ""))

    def test_base64_data_uri_passes(self):
        blob = "iVBORw0KGgo/" + "T" + "H" + "aB3" * 22 + "+Zz=="
        self.assertEqual(write("const img = 'data:image/png;base64," + blob + "';\n"), (0, ""))

    def test_ordinary_code_passes(self):
        ok = [
            # Long camelCase / upper identifiers starting with TH / EAA.
            "const " + "TH" + "isIsAVeryLongIdentifierNameForTheThreadsCollectorConfigurationObject = 1;\n",
            "TH" + "READS_COLLECTOR_DEFAULT_MAXIMUM_NUMBER_OF_POSTS_PER_SCHEDULED_RUN_LIMIT = 5\n",
            "EA" + "AccessibilityHelperForTheDashboardPageThatRendersTheMetricsTableNicely()\n",
            # Base64 fixture data under 60 chars.
            "const png = 'TH" + "Rlc3RkYXRhZm9yZml4dHVyZXMxMjM0NTY3ODkwYWJjZGVmZ2g';\n",
            # Token-ish names with short or non-literal values.
            "const token = await getToken(env);\nconst secret = 'short';\n",
            "password: hashPassword(input),\n",
            "tokenizer = 'ThisIsALongTokenizerName12345678'\n",
            # Readable test fixtures (no digits) are not treated as secrets.
            "password: '" + "local-test-password-only" + "',\n",
            'TOKEN: "' + "fake-admin-token-for-tests-only-here" + '",\n',
            "password: '" + "local-sprint-password-for-ci-01" + "',\n",
            "token = '" + "SomeVeryLongCamelCaseConstantName" + "'\n",  # no digit
            "const url = 'https://graph.threads.net/v1.0/me/threads';\n",
            "",
        ]
        for text in ok:
            with self.subTest(text):
                self.assertEqual(write(text), (0, ""))


class GuardFiles(unittest.TestCase):
    def test_secret_files_blocked(self):
        for path in (".env", "/repo/.env", ".env.local", ".env.production", ".dev.vars",
                     "certs/server.pem", "tls.key", "/home/u/.ssh/id_rsa", "id_rsa.pub",
                     "credentials.json"):
            with self.subTest(path):
                code, err = write("HELLO=1\n", path)
                self.assertEqual(code, 2)
                self.assertIn("secrets file", err)

    def test_template_and_normal_files_allowed(self):
        for path in (".env.example", "/repo/.env.sample", ".env.template", "src/env.ts",
                     "keys.ts", "credentials.example.json", "docs/environment.md"):
            with self.subTest(path):
                self.assertEqual(write("HELLO=1\n", path), (0, ""))

    def test_edit_of_env_blocked(self):
        code, _ = run_hook(GUARD, {"tool_name": "Edit", "tool_input": {
            "file_path": ".env", "old_string": "A=1", "new_string": "A=2"}})
        self.assertEqual(code, 2)


class GuardFailOpen(unittest.TestCase):
    def test_malformed_input_allows(self):
        for raw in ("", "not json", "[1,2]", '{"tool_name": "Write", "tool_input": "oops"}',
                    '{"tool_name": "Bash", "tool_input": {"command": null}}'):
            with self.subTest(raw):
                self.assertEqual(run_hook(GUARD, None, raw=raw), (0, ""))

    def test_other_tools_ignored(self):
        self.assertEqual(run_hook(GUARD, {"tool_name": "Read", "tool_input": {"file_path": ".env"}}), (0, ""))

    def test_git_outside_repo_allows(self):
        d = tempfile.mkdtemp()
        try:
            code, _ = run_hook(GUARD, {"tool_name": "Bash", "cwd": d,
                                       "tool_input": {"command": "git commit -m x"}})
            self.assertEqual(code, 0)
        finally:
            shutil.rmtree(d)


@unittest.skipUnless(shutil.which("git"), "git not installed")
class GuardGit(unittest.TestCase):
    def setUp(self):
        self.repo = tempfile.mkdtemp()
        self.git("init", "-q")

    def tearDown(self):
        shutil.rmtree(self.repo)

    def git(self, *args):
        subprocess.run(["git", "-C", self.repo] + list(args), check=True, capture_output=True)

    def put(self, name, text):
        path = os.path.join(self.repo, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)

    def bash(self, command, cwd=None):
        return run_hook(GUARD, {"tool_name": "Bash", "cwd": cwd or self.repo,
                                "tool_input": {"command": command}})

    def test_commit_with_staged_secret_blocks(self):
        secret = SECRETS["AWS"]
        self.put("config.js", "export const id = '" + secret + "';\n")
        self.git("add", "config.js")
        code, err = self.bash('git commit -m "add config"')
        self.assertEqual(code, 2)
        self.assertIn("config.js", err)
        self.assertNotIn(secret, err)

    def test_commit_clean_passes(self):
        self.put("app.js", "export const token = process.env.TOKEN;\n")
        self.git("add", "app.js")
        self.assertEqual(self.bash('git add app.js && git commit -m "ok"'), (0, ""))

    def test_commit_via_dash_C_and_cd(self):
        self.put("a.py", "KEY = '" + SECRETS["Brevo"] + "'\n")
        self.git("add", "a.py")
        other = tempfile.mkdtemp()
        try:
            self.assertEqual(self.bash("git -C " + self.repo + " commit -m x", cwd=other)[0], 2)
            self.assertEqual(self.bash("cd " + self.repo + " && git commit -m x", cwd=other)[0], 2)
        finally:
            shutil.rmtree(other)

    def test_removed_secret_line_passes(self):
        self.put("a.py", "KEY = '" + SECRETS["Brevo"] + "'\n")
        self.git("add", "a.py")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "seed")
        self.put("a.py", "KEY = None\n")
        self.git("add", "a.py")
        self.assertEqual(self.bash("git commit -m remove")[0], 0)

    def test_commit_all_scans_unstaged_tracked_changes(self):
        self.put("a.py", "KEY = None\n")
        self.git("add", "a.py")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "seed")
        self.put("a.py", "KEY = '" + SECRETS["Stripe sk"] + "'\n")
        self.assertEqual(self.bash("git commit -m x")[0], 0)  # nothing staged
        self.assertEqual(self.bash("git commit -am x")[0], 2)

    def test_staged_secret_file_blocks(self):
        self.put(".dev.vars", "A=1\n")
        self.git("add", "-f", ".dev.vars")
        code, err = self.bash("git commit -m x")
        self.assertEqual(code, 2)
        self.assertIn(".dev.vars", err)

    def test_add_then_commit_in_one_command_blocks(self):
        # The hook runs before `git add`, so nothing is staged yet.
        self.put("seed.txt", "x\n")
        self.git("add", "seed.txt")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "seed")
        self.put("leak.js", "export const k = '" + SECRETS["GitHub ghp"] + "';\n")
        for cmd in ("git add -A && git commit -m x", "git add leak.js && git commit -m x",
                    "git add . && git commit -m x", "git add -- leak.js; git commit -m x"):
            with self.subTest(cmd):
                code, err = self.bash(cmd)
                self.assertEqual(code, 2)
                self.assertIn("leak.js", err)
                self.assertNotIn(SECRETS["GitHub ghp"], err)
        # Adding only a clean file passes even though leak.js sits untracked.
        self.put("ok.js", "export const a = 1;\n")
        self.assertEqual(self.bash("git add ok.js && git commit -m x"), (0, ""))
        # Tracked file changed but not yet staged.
        self.put("seed.txt", "token = '" + "q1W2e3R4t5Y6u7I8o9P0a1S2" + "'\n")
        self.assertEqual(self.bash("git add -u && git commit -m x")[0], 2)
        self.assertEqual(self.bash("git add seed.txt && git commit -m x")[0], 2)

    def test_add_then_commit_new_secrets_file_blocks(self):
        self.put("config/.dev.vars", "A=1\n")
        code, err = self.bash("git add config && git commit -m x")
        self.assertEqual(code, 2)
        self.assertIn(".dev.vars", err)

    def test_add_all_ignores_gitignored_secrets(self):
        self.put(".gitignore", ".env\n")
        self.put(".env", "KEY='" + SECRETS["Brevo"] + "'\n")
        self.put("app.js", "export const a = 1;\n")
        self.assertEqual(self.bash("git add -A && git commit -m x"), (0, ""))
        self.assertEqual(self.bash("git add -f -A && git commit -m x")[0], 2)

    def test_add_update_ignores_untracked(self):
        self.put("seed.txt", "x\n")
        self.git("add", "seed.txt")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "seed")
        self.put("seed.txt", "y\n")
        self.put("leak.js", "k = '" + SECRETS["GitHub ghp"] + "'\n")  # untracked, not added by -u
        self.assertEqual(self.bash("git add -u && git commit -m x"), (0, ""))

    def test_add_all_from_subdir_covers_whole_repo(self):
        self.put("sub/a.txt", "x\n")
        self.put("leak.js", "k = '" + SECRETS["GitHub ghp"] + "'\n")
        self.assertEqual(self.bash("cd sub && git add -A && git commit -m x")[0], 2)

    def test_add_update_of_tracked_secrets_file_blocks(self):
        self.put(".env", "A=1\n")
        self.git("add", "-f", ".env")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "seed")
        self.put(".env", "A=2\n")
        code, err = self.bash("git add -u && git commit -m x")
        self.assertEqual(code, 2)
        self.assertIn(".env", err)

    def test_heredoc_body_is_not_parsed_as_commands(self):
        self.put("leak.js", "k = '" + SECRETS["GitHub ghp"] + "'\n")  # untracked
        cmd = "cat > notes.txt <<'EOF'\ngit add -A\nEOF\ngit commit -m x"
        self.assertEqual(self.bash(cmd), (0, ""))

    def test_heredoc_commit_message_still_scanned(self):
        self.put("a.py", "KEY = '" + SECRETS["Brevo"] + "'\n")
        self.git("add", "a.py")
        cmd = "git commit -F - <<'EOF'\nFix the user's \"odd\" quotes; && | (\nEOF\n"
        self.assertEqual(self.bash(cmd)[0], 2)
        cmd = 'git commit -m "$(cat <<\'EOF\'\nWhat\'s new\n\nmore lines\nEOF\n)"'
        self.assertEqual(self.bash(cmd)[0], 2)
        self.git("reset", "-q")
        self.assertEqual(self.bash(cmd), (0, ""))

    def test_deleting_secrets_file_does_not_hide_other_leaks(self):
        self.put(".env", "A=1\n")
        self.git("add", "-f", ".env")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "seed")
        self.git("rm", "-q", "--cached", ".env")
        self.assertEqual(self.bash("git commit -m untrack"), (0, ""))
        self.put("a.py", "KEY = '" + SECRETS["Brevo"] + "'\n")
        self.git("add", "a.py")
        self.assertEqual(self.bash("git commit -m untrack")[0], 2)

    def test_prescan_budget_fails_open(self):
        sys.path.insert(0, HERE)
        try:
            import guard_secrets as g
        finally:
            sys.path.remove(HERE)
        self.put("leak.js", "k = '" + SECRETS["GitHub ghp"] + "'\n")
        self.assertIsNotNone(g.scan_pending_add(self.repo, ["-A"]))
        old = g.PRESCAN_MAX_BYTES
        try:
            g.PRESCAN_MAX_BYTES = 0
            self.assertIsNone(g.scan_pending_add(self.repo, ["-A"]))
        finally:
            g.PRESCAN_MAX_BYTES = old
        # Budget counts down per file: a clean first file uses it up.
        self.put("a_clean.txt", "x" * 100 + "\n")
        old = g.PRESCAN_MAX_BYTES
        try:
            g.PRESCAN_MAX_BYTES = 50
            self.assertIsNone(g.scan_pending_add(self.repo, ["-A"]))
        finally:
            g.PRESCAN_MAX_BYTES = old
        old = g.PRESCAN_MAX_SECONDS
        try:
            g.PRESCAN_MAX_SECONDS = -1
            self.assertIsNone(g.scan_pending_add(self.repo, ["-A"]))
        finally:
            g.PRESCAN_MAX_SECONDS = old

    def test_heredoc_detection_contexts(self):
        self.put("a.py", "KEY = '" + SECRETS["Brevo"] + "'\n")
        self.git("add", "a.py")
        # Real heredocs (inside $( ) within quotes, <<-, quoted word) are skipped,
        # and the git commit on the line itself is still seen.
        for cmd in ('git commit -m "$(cat <<\'EOF\'\nit\'s "fine"\nEOF\n)"',
                    "git commit -F - <<-\"END\"\n\tmsg ' here\n\tEND",
                    "echo '<<X'\ngit commit -m x",
                    "echo hi # see <<X\ngit commit -m x",
                    'echo "$(date) <<X"\ngit commit -m x'):
            with self.subTest(cmd):
                self.assertEqual(self.bash(cmd)[0], 2)
        # A heredoc body line that looks like a command is not run.
        self.git("reset", "-q")
        self.put("leak.js", "k = '" + SECRETS["GitHub ghp"] + "'\n")
        self.assertEqual(self.bash('x="$(cat <<EOF\ngit add -A\nEOF\n)"\ngit commit -m x'), (0, ""))

    def test_git_add_secret_file_blocks(self):
        for cmd in ("git add .env", "git add -f config/.env.local", "git add server.pem src/a.ts"):
            with self.subTest(cmd):
                self.assertEqual(self.bash(cmd)[0], 2)
        for cmd in ("git add .env.example", "git add src/", "git status", "echo .env"):
            with self.subTest(cmd):
                self.assertEqual(self.bash(cmd), (0, ""))


class PostEditCheck(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.dir)

    def check(self, name, text):
        path = os.path.join(self.dir, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)
        return run_hook(POST, {"tool_name": "Write", "tool_input": {"file_path": path}})

    def test_json(self):
        self.assertEqual(self.check("ok.json", '{"a": [1, 2]}'), (0, ""))
        code, err = self.check("bad.json", '{"a": 1,}')
        self.assertEqual(code, 2)
        self.assertIn("bad.json", err)
        self.assertIn("line 1", err)

    def test_jsonc_files_skipped(self):
        self.assertEqual(self.check("tsconfig.json", '{ // comment\n "a": 1 }')[0], 0)
        self.assertEqual(self.check(".vscode/settings.json", '{ // c\n }')[0], 0)
        self.assertEqual(self.check("wrangler.json", '{ // c\n "name": "x" }')[0], 0)

    def test_python(self):
        self.assertEqual(self.check("ok.py", "def f():\n    return 1\n"), (0, ""))
        code, err = self.check("bad.py", "def f(:\n    return 1\n")
        self.assertEqual(code, 2)
        self.assertIn("bad.py", err)
        self.assertFalse(os.path.exists(os.path.join(self.dir, "__pycache__")))

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_js(self):
        for ext in (".js", ".mjs", ".cjs"):
            with self.subTest(ext):
                self.assertEqual(self.check("ok" + ext, "const a = 1;\n"), (0, ""))
                code, err = self.check("bad" + ext, "const a = ;\n")
                self.assertEqual(code, 2)
                self.assertIn("SyntaxError", err)

    def test_other_types_and_missing_files_skipped(self):
        self.assertEqual(self.check("a.ts", "const a: = ;"), (0, ""))
        self.assertEqual(self.check("a.md", "{{{"), (0, ""))
        missing = {"tool_name": "Write", "tool_input": {"file_path": os.path.join(self.dir, "nope.json")}}
        self.assertEqual(run_hook(POST, missing), (0, ""))

    def test_malformed_input_allows(self):
        for raw in ("", "nope", "[]", '{"tool_input": null}'):
            with self.subTest(raw):
                self.assertEqual(run_hook(POST, None, raw=raw), (0, ""))


class Settings(unittest.TestCase):
    def test_settings_register_both_hooks(self):
        with open(SETTINGS) as f:
            hooks = json.load(f)["hooks"]
        pre = hooks["PreToolUse"][0]
        post = hooks["PostToolUse"][0]
        self.assertEqual(pre["matcher"], "Write|Edit|MultiEdit|Bash")
        self.assertEqual(post["matcher"], "Write|Edit|MultiEdit")
        self.assertIn("guard_secrets.py", pre["hooks"][0]["command"])
        self.assertIn("post_edit_check.py", post["hooks"][0]["command"])
        for h in (pre["hooks"][0], post["hooks"][0]):
            self.assertEqual(h["type"], "command")
            self.assertIn("$CLAUDE_PROJECT_DIR", h["command"])


if __name__ == "__main__":
    unittest.main()
