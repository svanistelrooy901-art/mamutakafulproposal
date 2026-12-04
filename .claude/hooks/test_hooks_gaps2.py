"""Gap tests for safety hooks attempt 2 (found by mutation testing at 857f33e).

Run from the repo root:
    python3 -m unittest discover -s .claude/hooks -p 'test_*.py'

Every fake secret is built at runtime; no literal secret pattern in this file.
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
BREVO = "xkey" + "sib-" + "a1b2c3d4" * 4
RAND = "Ab1" * 22


def run_hook(payload):
    out = subprocess.run([sys.executable, GUARD], input=json.dumps(payload),
                         capture_output=True, text=True, timeout=30)
    return out.returncode, out.stderr


class Base64Lookarounds(unittest.TestCase):
    def test_token_after_dash_inside_base64_string_is_not_flagged(self):
        for head in ("T" + "H", "EA" + "A"):
            line = '"integrity": "sha512-' + head + RAND + '"\n'
            with self.subTest(head):
                self.assertEqual(run_hook({"tool_name": "Write", "tool_input": {
                    "file_path": "package-lock.json", "content": line}}), (0, ""))


@unittest.skipUnless(shutil.which("git"), "git not installed")
class SplitterAndPrescanGaps(unittest.TestCase):
    def setUp(self):
        self.repo = tempfile.mkdtemp()
        self.git("init", "-q")

    def tearDown(self):
        shutil.rmtree(self.repo)

    def git(self, *args):
        subprocess.run(["git", "-C", self.repo, "-c", "user.name=t", "-c", "user.email=t@t"] + list(args),
                       check=True, capture_output=True)

    def put(self, name, data):
        path = os.path.join(self.repo, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data.encode() if isinstance(data, str) else data)

    def bash(self, command):
        return run_hook({"tool_name": "Bash", "cwd": self.repo, "tool_input": {"command": command}})

    def stage_secret(self):
        self.put("a.py", "KEY = '" + BREVO + "'\n")
        self.git("add", "a.py")

    def test_commit_after_a_finished_heredoc_blocks(self):
        self.stage_secret()
        self.assertEqual(self.bash("cat > notes.txt <<EOF\nhello\nEOF\ngit commit -m x")[0], 2)

    def test_commit_after_unbalanced_quote_blocks(self):
        # shlex raises on the open quote; the fallback splitter must still split.
        self.stage_secret()
        self.assertEqual(self.bash("echo 'oops\ngit commit -m x")[0], 2)

    def test_binary_untracked_file_is_skipped(self):
        self.put("blob.bin", b"\x00\x01" + ("K=" + BREVO).encode() + b"\x00")
        self.assertEqual(self.bash("git add -A && git commit -m x"), (0, ""))

    def test_path_after_double_dash_is_scanned(self):
        self.put("-leak.py", "KEY = '" + BREVO + "'\n")
        self.assertEqual(self.bash("git add -- -leak.py && git commit -m x")[0], 2)

    def test_double_dash_limits_scan_to_named_path(self):
        # Only -clean.py is added; a secret in another untracked file is not staged.
        self.put("-clean.py", "x = 1\n")
        self.put("other.py", "KEY = '" + BREVO + "'\n")
        self.assertEqual(self.bash("git add -- -clean.py && git commit -m x"), (0, ""))

    def test_commit_all_with_modified_tracked_secrets_file_blocks(self):
        self.put(".env", "A=1\n")
        self.git("add", "-f", ".env")
        self.git("commit", "-q", "-m", "seed")
        self.put(".env", "A=2\n")
        code, err = self.bash("git commit -am x")
        self.assertEqual(code, 2)
        self.assertIn(".env", err)


if __name__ == "__main__":
    unittest.main()
