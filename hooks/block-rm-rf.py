#!/usr/bin/env python3
"""PreToolUse/Bash hard-deny for `rm -rf` (use `trash`).

Matches `rm` invoked AS A COMMAND (at a command boundary) with recursive+force
flags. Anchoring on command position is the whole point: the old substring
check (`'rm -rf' in command`) hard-DENIED any command that merely *contained*
the text "rm -rf" — `grep "rm -rf"`, `echo "...rm -rf..."`, a heredoc/learnings
note discussing it — none of which delete anything. This version still blocks
real invocations (rm -rf, rm -fr, rm -Rf, sudo rm -rf, `&& rm -rf`, rm -r -f,
rm -v -rf, rm --recursive -f, /bin/rm -rf, find|xargs rm -rf, find -exec rm -rf,
and rm -rf inside a loop or an if) while letting string mentions pass.

FAIL-OPEN on parse error (never wedge Bash). This is the hard-deny layer.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from exec_unwrap import _inside_quotes, unwrap
except Exception:
    # Degrade to the old scope rather than wedging Bash. See exec_unwrap.py.
    def unwrap(c):
        return [c]

    def _inside_quotes(_text, _idx):
        return False

try:
    data = json.load(sys.stdin)
    command = data.get("tool_input", {}).get("command", "") or ""
except Exception:
    sys.exit(0)  # fail-open

# `rm` at a command position: start-of-string, newline, or after ; & | ( { (covers
# && ||), or as the command of `find -exec`. A backtick doesn't count, because it is
# usually a markdown mention. Prefixes that run the next word are allowed: sudo,
# xargs, and the shell keywords of a loop or an if.
RM_CMD = re.compile(
    r"(?:^|[\n;&|({]|(?P<exec>\s-(?:exec|execdir|ok|okdir)\s))\s*"
    r"(?:(?:sudo|xargs|do|then|else|nohup|time|command|exec|env)\s+"
    r"(?:-\S+\s+(?:\d+\s+|\{\}\s+)?)*(?:\w+=\S*\s+)*)*"
    r"(?:/[\w./-]*/|\\)?rm\s+(?P<args>[^\n;&|)`]*)",
    re.I,
)


def is_rm_rf(text):
    """True if any `rm` call in text has both a recursive and a force flag."""
    text = text.replace("\\\n", " ")
    for m in RM_CMD.finditer(text):
        if m.group("exec") and _inside_quotes(text, m.start("exec")):
            continue  # a mention of find -exec, not a call
        recursive = force = False
        for tok in m.group("args").split():
            tok = tok.replace('"', "").replace("'", "").lower()
            if tok == "--" or tok.startswith("#"):
                break
            if tok.startswith("--"):
                recursive = recursive or tok == "--recursive"
                force = force or tok == "--force"
                continue
            flags = re.match(r"-[a-z]+", tok)
            if flags:
                recursive = recursive or "r" in flags.group(0)
                force = force or "f" in flags.group(0)
        if recursive and force:
            return True
    return False


# A heredoc BODY feeding a non-executing command (cat, tee, git commit -F -) is data:
# a report quoting `rm -rf` on its own line hard-denied the write. Bodies feeding a
# shell / ssh / interpreter run, so they are kept. Same shape as block-kill-pgid.py.
_HEREDOC = re.compile(
    r"^(?P<head>[^\n]*?)<<-?\s*(?P<q>['\"]?)(?P<tag>\w+)(?P=q)(?P<rest>[^\n]*)\n"
    r"(?P<body>.*?)^\s*(?P=tag)\s*$",
    re.S | re.M,
)
_EXECUTOR = re.compile(
    r"\b(?:ba|z|da|k|c)?sh\b|\bssh\b|\bpython3?\b|\bperl\b|\bnode\b|\bruby\b|\beval\b|\bexe\b"
)


def strip_prose_heredocs(text):
    def repl(m):
        if _EXECUTOR.search(m.group("head")) or _EXECUTOR.search(m.group("rest")):
            return m.group(0)
        return m.group("head") + "<<" + m.group("tag") + m.group("rest") + "\n" + m.group("tag")
    try:
        return _HEREDOC.sub(repl, text)
    except Exception:
        return text


command = strip_prose_heredocs(command)

if any(is_rm_rf(c) for c in unwrap(command)):
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": (
                "rm -rf is not allowed. Use the `trash` command instead for "
                "safe deletion."
            ),
        }
    }))
    sys.exit(2)

sys.exit(0)
