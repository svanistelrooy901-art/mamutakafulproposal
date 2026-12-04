"""Gap tests for the heredoc scanner in guard_secrets.py (found by mutation
testing at abc47d8).

Run from the repo root:
    python3 -m unittest discover -s .claude/hooks -p 'test_*.py'

A secret is staged in every test, so `git commit` seen as a real command
blocks (exit 2). Text inside a heredoc body is data, so a `git commit` line
there must NOT be treated as a command (exit 0). Fake secrets are built at
runtime; no literal secret pattern in this file.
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


@unittest.skipUnless(shutil.which("git"), "git not installed")
class HeredocScannerGaps(unittest.TestCase):
    def setUp(self):
        self.repo = tempfile.mkdtemp()
        subprocess.run(["git", "-C", self.repo, "init", "-q"], check=True, capture_output=True)
        with open(os.path.join(self.repo, "a.py"), "w") as f:
            f.write("KEY = '" + BREVO + "'\n")
        subprocess.run(["git", "-C", self.repo, "add", "a.py"], check=True, capture_output=True)

    def tearDown(self):
        shutil.rmtree(self.repo)

    def code(self, command):
        out = subprocess.run([sys.executable, GUARD], input=json.dumps(
            {"tool_name": "Bash", "cwd": self.repo, "tool_input": {"command": command}}),
            capture_output=True, text=True, timeout=30)
        return out.returncode

    # A real heredoc must be found, so its body is not parsed as commands.
    def test_heredoc_after_escaped_quote(self):
        self.assertEqual(self.code('echo \\"x <<EOF\ngit commit -m x\nEOF'), 0)

    def test_heredoc_after_arithmetic_on_same_line(self):
        self.assertEqual(self.code("echo $((1<<2)); cat > n.md <<EOF\ngit commit -m x\nEOF"), 0)

    def test_heredoc_after_hash_inside_a_word(self):
        self.assertEqual(self.code("echo a#b <<EOF\ngit commit -m x\nEOF"), 0)

    def test_dash_heredoc_with_tabs(self):
        self.assertEqual(self.code("cat > n.md <<-EOF\n\tgit commit -m x\n\tEOF"), 0)

    def test_heredoc_inside_quoted_command_substitution(self):
        # Body has an odd quote; if the heredoc is missed, the fallback
        # splitter exposes the body's `git commit` line.
        self.assertEqual(self.code("x=\"$(cat <<'EOF'\nit\"s\ngit commit -m x\nEOF\n)\""), 0)

    def test_heredoc_after_nested_subshell_in_substitution(self):
        self.assertEqual(self.code("x=\"$( (true); cat <<'EOF'\nit\"s\ngit commit -m x\nEOF\n)\""), 0)

    # `<<` inside a quote that spans lines is not a heredoc.
    def test_quote_context_carries_across_lines(self):
        self.assertEqual(self.code('echo "line one\nsee <<END marker\n"\ngit commit -m x'), 2)


if __name__ == "__main__":
    unittest.main()
