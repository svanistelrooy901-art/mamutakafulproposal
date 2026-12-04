"""Regression tests for gaps found in testing feat/safety-hooks @ ebc0737.
All of these FAIL on ebc0737 and should pass once guard_secrets.py is fixed.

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
class CommitDetectionBugs(unittest.TestCase):
    def setUp(self):
        self.repo = tempfile.mkdtemp()
        self.git("init", "-q")

    def tearDown(self):
        shutil.rmtree(self.repo)

    def git(self, *args):
        subprocess.run(["git", "-C", self.repo, "-c", "user.name=t", "-c", "user.email=t@t"] + list(args),
                       check=True, capture_output=True)

    def bash(self, command, cwd=None):
        return run_hook({"tool_name": "Bash", "cwd": cwd or self.repo, "tool_input": {"command": command}})

    def test_multiline_command_commit_blocks(self):
        # shlex treats a newline as plain whitespace, so the "\n" separator never
        # fires and `git commit` on line 2 is not seen.
        with open(os.path.join(self.repo, "a.py"), "w") as f:
            f.write("KEY = '" + BREVO + "'\n")
        self.git("add", "a.py")
        self.assertEqual(self.bash("git status\ngit commit -m x")[0], 2)
        self.assertEqual(self.bash("git add a.py\n\ngit commit -m x")[0], 2)

    def test_subshell_commit_blocks(self):
        with open(os.path.join(self.repo, "a.py"), "w") as f:
            f.write("KEY = '" + BREVO + "'\n")
        self.git("add", "a.py")
        parent, name = os.path.split(self.repo)
        self.assertEqual(self.bash("(cd " + name + " && git commit -m x)", cwd=parent)[0], 2)

    def staged_name_blocks(self, name, data=b"A=1\n"):
        path = os.path.join(self.repo, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
        self.git("add", "-f", name)
        code, _ = self.bash("git commit -m x")
        self.assertEqual(code, 2, name)

    def test_empty_secrets_file_blocks(self):
        self.staged_name_blocks(".env", b"")  # no '+++' line in the diff

    def test_binary_key_file_blocks(self):
        self.staged_name_blocks("server.key", b"\x00\x01binary")  # "Binary files ... differ"

    def test_non_ascii_path_secrets_file_blocks(self):
        self.staged_name_blocks("café/.env")  # git quotes the path: +++ "b/caf\303\251/.env"

    def test_pure_rename_to_env_blocks(self):
        with open(os.path.join(self.repo, "notes.txt"), "w") as f:
            f.write("A=1\n")
        self.git("add", "notes.txt")
        self.git("commit", "-q", "-m", "seed")
        self.git("mv", "notes.txt", ".env")  # rename only: no '+++' line
        self.assertEqual(self.bash("git commit -m x")[0], 2)


class LockfileFalsePositive(unittest.TestCase):
    def test_base64_integrity_hash_is_not_a_threads_or_meta_token(self):
        # npm sha512 integrity values are base64; about 1 in 14k contains a
        # 60+ alnum run starting with TH/EAA right after '-', '/' or '+'.
        for head in ("T" + "H", "EA" + "A"):
            line = '"integrity": "sha512-Zm9v/' + head + "aB3" * 22 + '+x=="\n'
            with self.subTest(head):
                out = run_hook({"tool_name": "Write",
                                "tool_input": {"file_path": "package-lock.json", "content": line}})
                self.assertEqual(out, (0, ""))


if __name__ == "__main__":
    unittest.main()
