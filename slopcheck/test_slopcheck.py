#!/usr/bin/env python3
"""Tests for slopcheck.py. Run: python3 slopcheck/test_slopcheck.py"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "slopcheck.py")
sys.path.insert(0, HERE)
import slopcheck  # noqa: E402

DIRTY = "We delve into the logs. Honestly, the result is transformative.\n"
CLEAN = "We read the logs. The build took six minutes.\n"


def run(args, stdin=""):
    return subprocess.run([sys.executable, SCRIPT, *args], input=stdin,
                          capture_output=True, text=True, timeout=60)


class SelfTest(unittest.TestCase):
    def test_selftest_passes(self):
        r = run(["--selftest"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("SELFTEST PASS", r.stdout)

    def test_every_family_has_both_controls(self):
        for f in slopcheck.ALL_FAMILIES:
            self.assertTrue(f.pos and f.neg, f.id)


class ExitCodes(unittest.TestCase):
    def test_clean_stdin_exits_0(self):
        r = run([], CLEAN)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(r.stdout, "")

    def test_dirty_stdin_exits_1(self):
        r = run(["-"], DIRTY)
        self.assertEqual(r.returncode, 1)
        self.assertIn("<stdin>:1: [W01] llm-verb:", r.stdout)
        self.assertIn('"delve" ->', r.stdout)

    def test_max_raises_threshold(self):
        self.assertEqual(run(["--max", "50"], DIRTY).returncode, 0)
        self.assertEqual(run(["--max", "1"], DIRTY).returncode, 1)

    def test_usage_errors_exit_2(self):
        self.assertEqual(run(["--bogus-flag"], CLEAN).returncode, 2)
        self.assertEqual(run(["--max", "x"], CLEAN).returncode, 2)
        self.assertEqual(run(["/nonexistent/path/file.md"]).returncode, 2)

    def test_list(self):
        r = run(["--list"])
        self.assertEqual(r.returncode, 0)
        for f in slopcheck.ALL_FAMILIES:
            self.assertIn(f.id, r.stdout)

    def test_file_argument(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "draft.md")
            with open(p, "w") as fh:
                fh.write("Title\n\n" + DIRTY)
            r = run([p])
            self.assertEqual(r.returncode, 1)
            self.assertIn(f"{p}:3: [W01]", r.stdout)


class JsonShape(unittest.TestCase):
    def test_json(self):
        r = run(["--json"], DIRTY)
        self.assertEqual(r.returncode, 1)
        data = json.loads(r.stdout)
        self.assertEqual(set(data), {"version", "total", "max", "files"})
        self.assertEqual(data["files"][0]["path"], "<stdin>")
        hits = data["files"][0]["hits"]
        self.assertEqual(data["total"], len(hits))
        for h in hits:
            self.assertEqual(set(h), {"line", "id", "name", "match", "fix"})
        self.assertTrue({"W01", "W02", "W08"} <= {h["id"] for h in hits})


class Options(unittest.TestCase):
    def test_dashes_off_by_default(self):
        text = "The build — finally — passed.\n"
        self.assertEqual(run([], text).returncode, 0)
        r = run(["--dashes"], text)
        self.assertEqual(r.returncode, 1)
        self.assertIn("[D01]", r.stdout)

    def test_no_structure(self):
        text = "It was small, fast, and clean.\n"
        self.assertIn("[S03]", run([], text).stdout)
        self.assertEqual(run(["--no-structure"], text).returncode, 0)


class Exemptions(unittest.TestCase):
    def ids(self, text):
        return {h["id"] for h in slopcheck.scan(text)}

    def test_prose_control(self):
        self.assertIn("W01", self.ids("We delve into it.\n"))

    def test_fenced_code(self):
        self.assertNotIn("W01", self.ids("Intro.\n\n```\nWe delve into it.\n```\n"))

    def test_longer_fence_holds_a_shorter_one(self):
        self.assertNotIn("W01", self.ids("````md\n```py\nWe delve into it.\n```\n````\n"))

    def test_text_after_a_fence_is_scanned(self):
        for block in ("```\ncode\n```", "```\n```", "````md\n```\ncode\n```\n````", "```code``` runs."):
            self.assertIn("W01", self.ids(block + "\n\nWe delve into it.\n"), block)

    def test_byte_order_mark_before_frontmatter(self):
        self.assertNotIn("W01", self.ids("\ufeff---\ntitle: We delve into it\n---\n\nBody.\n"))

    def test_curly_apostrophes_match_like_straight_ones(self):
        for text in ("You're absolutely right, that broke.\n", "Let's dive in now.\n",
                     "It's not just about speed. It's about reliability.\n"):
            self.assertTrue(self.ids(text), text)
            self.assertEqual(self.ids(text), self.ids(text.replace("'", "’")))

    def test_inline_code(self):
        self.assertNotIn("W01", self.ids("Run `delve --all` now.\n"))

    def test_blockquote(self):
        self.assertNotIn("W01", self.ids("> We delve into it.\n"))

    def test_quoted_text(self):
        self.assertNotIn("W01", self.ids('The phrase "we delve into it" is common.\n'))

    def test_frontmatter(self):
        self.assertNotIn("W01", self.ids("---\ntitle: We delve into it\n---\n\nBody.\n"))

    def test_url(self):
        self.assertNotIn("W01", self.ids("See https://example.com/delve-guide for more.\n"))

    def test_line_numbers_survive_blanking(self):
        text = "---\ntitle: x\n---\n\n```\ncode\n```\n\nWe delve into it.\n"
        hits = [h for h in slopcheck.scan(text) if h["id"] == "W01"]
        self.assertEqual([h["line"] for h in hits], [9])


class HookMode(unittest.TestCase):
    def payload(self, path, tool="Write"):
        return json.dumps({"hook_event_name": "PostToolUse", "tool_name": tool,
                           "tool_input": {"file_path": path, "content": "x"}})

    def test_hook_reports_on_markdown(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "post.md")
            with open(p, "w") as fh:
                fh.write(DIRTY)
            for tool in ("Write", "Edit", "MultiEdit"):
                r = run(["--hook"], self.payload(p, tool))
                self.assertEqual(r.returncode, 0)
                out = json.loads(r.stdout)
                hso = out["hookSpecificOutput"]
                self.assertEqual(hso["hookEventName"], "PostToolUse")
                self.assertIn("[W01] llm-verb", hso["additionalContext"])

    def test_hook_caps_hits(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "post.md")
            with open(p, "w") as fh:
                fh.write("We delve into it.\n" * 40)
            ctx = json.loads(run(["--hook"], self.payload(p)).stdout)["hookSpecificOutput"]["additionalContext"]
            shown = [l for l in ctx.splitlines() if l.startswith("post.md:")]
            self.assertEqual(len(shown), slopcheck.HOOK_MAX_HITS)
            self.assertRegex(ctx, r"\(\+\d+ more")

    def test_hook_silent_on_clean_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "post.md")
            with open(p, "w") as fh:
                fh.write(CLEAN)
            r = run(["--hook"], self.payload(p))
            self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_hook_silent_on_python_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "tool.py")
            with open(p, "w") as fh:
                fh.write("# We delve into it.\n")
            r = run(["--hook"], self.payload(p))
            self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_hook_silent_on_other_tools(self):
        r = run(["--hook"], json.dumps({"tool_name": "Bash", "tool_input": {"command": "ls"}}))
        self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_hook_silent_on_malformed_stdin(self):
        for bad in ("", "not json", "{", "[1, 2]", '{"tool_name": "Write", "tool_input": 5}',
                    '{"tool_name": "Write", "tool_input": {"file_path": 7}}'):
            r = run(["--hook"], bad)
            self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""), repr(bad))

    def test_hook_silent_on_missing_file(self):
        r = run(["--hook"], self.payload("/nonexistent/dir/post.md"))
        self.assertEqual((r.returncode, r.stdout), (0, ""))


if __name__ == "__main__":
    unittest.main(verbosity=1)
