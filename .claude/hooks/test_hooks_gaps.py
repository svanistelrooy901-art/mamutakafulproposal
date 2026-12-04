"""Gap tests for the safety hooks (found by mutation testing).

Run from the repo root:
    python3 -m unittest discover -s .claude/hooks -p 'test_*.py'

Every fake secret is built by joining pieces at runtime, so this file never
contains a literal secret pattern.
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

BREVO = "xkey" + "sib-" + "a1b2c3d4" * 4


def run_hook(script, payload):
    out = subprocess.run([sys.executable, script], input=json.dumps(payload),
                         capture_output=True, text=True, timeout=30)
    return out.returncode, out.stderr


def write(content, path="src/app.ts"):
    return run_hook(GUARD, {"tool_name": "Write", "tool_input": {"file_path": path, "content": content}})


class GuardPrecisionGaps(unittest.TestCase):
    def test_mamu0000_inside_a_matching_value_is_allowed(self):
        # Without the allowlist this matches the generic rule and is blocked.
        value = "mamu0000" + "Q1w2E3r4T5y6U7i8"
        self.assertEqual(write("token = '" + value + "'\n"), (0, ""))
        # Same shape without mamu0000 is blocked (proves the rule fires).
        self.assertEqual(write("token = '" + "Zz9Yx8Wv" + "Q1w2E3r4T5y6U7i8" + "'\n")[0], 2)

    def test_short_generated_value_is_allowed(self):
        # Generic rule needs 24+ characters.
        self.assertEqual(write("secret: '" + "a1B2c3D4e5F6g7H8i9J0" + "'\n"), (0, ""))


@unittest.skipUnless(shutil.which("git"), "git not installed")
class GuardGitGaps(unittest.TestCase):
    def setUp(self):
        self.repo = tempfile.mkdtemp()
        self.git("init", "-q")

    def tearDown(self):
        shutil.rmtree(self.repo)

    def git(self, *args):
        subprocess.run(["git", "-C", self.repo, "-c", "user.name=t", "-c", "user.email=t@t"] + list(args),
                       check=True, capture_output=True)

    def put(self, name, text):
        path = os.path.join(self.repo, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)

    def bash(self, command):
        return run_hook(GUARD, {"tool_name": "Bash", "cwd": self.repo, "tool_input": {"command": command}})

    def stage_secret(self):
        self.put("a.py", "KEY = '" + BREVO + "'\n")
        self.git("add", "a.py")

    def test_commit_after_shell_separators_blocks(self):
        self.stage_secret()
        for cmd in ("git status && git commit -m x", "true || git commit -m x",
                    "git status | cat; git commit -m x", "git status & git commit -m x"):
            with self.subTest(cmd):
                self.assertEqual(self.bash(cmd)[0], 2)

    def test_git_global_options_and_prefixes_block(self):
        self.stage_secret()
        git_path = shutil.which("git")
        for cmd in ("git -c user.name=t commit -m x",
                    "GIT_AUTHOR_NAME=a git commit -m x",
                    git_path + " commit -m x"):
            with self.subTest(cmd):
                self.assertEqual(self.bash(cmd)[0], 2)

    def test_commit_long_all_scans_unstaged(self):
        self.put("a.py", "KEY = None\n")
        self.git("add", "a.py")
        self.git("commit", "-q", "-m", "seed")
        self.put("a.py", "KEY = '" + BREVO + "'\n")
        self.assertEqual(self.bash("git commit --all -m x")[0], 2)

    def test_secrets_file_after_another_file_is_caught(self):
        # a.py sorts first and has a hunk; the secrets file comes second.
        self.put("a.py", "x = 1\n")
        self.put("z/.env.local", "A=1\n")
        self.git("add", "a.py")
        self.git("add", "-f", "z/.env.local")
        code, err = self.bash("git commit -m x")
        self.assertEqual(code, 2)
        self.assertIn(".env.local", err)


class PostEditGaps(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.dir)

    def put(self, name, data):
        with open(os.path.join(self.dir, name), "wb") as f:
            f.write(data)

    def test_relative_path_uses_cwd(self):
        self.put("bad.json", b'{"a": 1,}')
        code, err = run_hook(POST, {"cwd": self.dir, "tool_name": "Write",
                                    "tool_input": {"file_path": "bad.json"}})
        self.assertEqual(code, 2)
        self.assertIn("bad.json", err)

    def test_upper_case_extension_checked(self):
        self.put("BAD.JSON", b'{"a": 1,}')
        code, _ = run_hook(POST, {"tool_name": "Write",
                                  "tool_input": {"file_path": os.path.join(self.dir, "BAD.JSON")}})
        self.assertEqual(code, 2)

    def test_json_with_bom_passes(self):
        self.put("bom.json", b'\xef\xbb\xbf{"a": 1}')
        self.assertEqual(run_hook(POST, {"tool_name": "Write",
                                         "tool_input": {"file_path": os.path.join(self.dir, "bom.json")}}), (0, ""))


if __name__ == "__main__":
    unittest.main()
