"""Regression tests for problems found testing feat/safety-hooks @ 857f33e.
These FAIL on 857f33e and should pass once guard_secrets.py is fixed.

Run from the repo root:
    python3 -m unittest discover -s .claude/hooks -p 'test_*.py'

Fake secrets are built at runtime; no literal secret pattern in this file.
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


def run_hook(payload):
    out = subprocess.run([sys.executable, GUARD], input=json.dumps(payload),
                         capture_output=True, text=True, timeout=30)
    return out.returncode, out.stderr


@unittest.skipUnless(shutil.which("git"), "git not installed")
class RemovingASecretsFileIsAllowed(unittest.TestCase):
    """Untracking or deleting a committed .env is the fix, so it must not be blocked."""

    def setUp(self):
        self.repo = tempfile.mkdtemp()
        self.git("init", "-q")
        with open(os.path.join(self.repo, ".env"), "w") as f:
            f.write("A=1\n")
        self.git("add", "-f", ".env")
        self.git("commit", "-q", "-m", "oops")

    def tearDown(self):
        shutil.rmtree(self.repo)

    def git(self, *args):
        subprocess.run(["git", "-C", self.repo, "-c", "user.name=t", "-c", "user.email=t@t"] + list(args),
                       check=True, capture_output=True)

    def bash(self, command):
        return run_hook({"tool_name": "Bash", "cwd": self.repo, "tool_input": {"command": command}})

    def test_rm_cached_then_commit(self):
        self.git("rm", "--cached", "-q", ".env")
        self.assertEqual(self.bash("git commit -m 'stop tracking .env'"), (0, ""))

    def test_rm_cached_and_commit_in_one_command(self):
        self.assertEqual(self.bash("git rm --cached .env && git commit -m untrack"), (0, ""))

    def test_deleted_file_add_all_then_commit(self):
        os.remove(os.path.join(self.repo, ".env"))
        self.assertEqual(self.bash("git add -A && git commit -m rm"), (0, ""))

    def test_deleted_file_commit_all(self):
        os.remove(os.path.join(self.repo, ".env"))
        self.assertEqual(self.bash("git commit -am rm"), (0, ""))


@unittest.skipUnless(shutil.which("git"), "git not installed")
class HeredocStripperFalseMatches(unittest.TestCase):
    """`<<` that does not start a heredoc must not swallow the following lines."""

    def setUp(self):
        self.repo = tempfile.mkdtemp()
        subprocess.run(["git", "-C", self.repo, "init", "-q"], check=True, capture_output=True)
        with open(os.path.join(self.repo, "a.py"), "w") as f:
            f.write("KEY = '" + BREVO + "'\n")
        subprocess.run(["git", "-C", self.repo, "add", "a.py"], check=True, capture_output=True)

    def tearDown(self):
        shutil.rmtree(self.repo)

    def bash(self, command):
        return run_hook({"tool_name": "Bash", "cwd": self.repo, "tool_input": {"command": command}})

    def test_here_string(self):
        self.assertEqual(self.bash('cat <<< "hi"\ngit commit -m x')[0], 2)

    def test_quoted_text(self):
        self.assertEqual(self.bash('echo "use <<END here"\ngit commit -m x')[0], 2)

    def test_arithmetic_shift(self):
        self.assertEqual(self.bash("echo $((1<<N))\ngit commit -m x")[0], 2)


if __name__ == "__main__":
    unittest.main()
