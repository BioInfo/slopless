"""
Shared executor unwrapping for PreToolUse/Bash guards.

WHY THIS MODULE EXISTS
----------------------
Every Bash guard in this setup anchors its pattern on a command boundary
(`^`, `\n`, `;`, `&`, `|`, `(`). None of those match a command name that follows
a quote, so `ssh devbox "kill -9 -1234"` matched nothing and was allowed.

Another guard in the same setup had this exact hole: its pattern was run
against two real commands and matched
neither. **The fix was never propagated to the two HARD guards**, and they are
the ones where a miss is unrecoverable. Measured before this module:

    ssh devbox "kill -9 -1234"          -> ALLOWED by block-kill-pgid.py
    ssh devbox "rm -rf /data"           -> ALLOWED by block-rm-rf.py
    ssh -J bastion vm-1 "sudo kill -9 -1" -> ALLOWED by both
    sh -c "kill -9 -1234"            -> ALLOWED by both
    kill -9 -1234                    -> denied (the local form, the only one covered)

The incident that bought canon P44 happened on a remote GPU machine. From a
laptop session, the only way to reach that machine is an ssh wrapper, so the
guard written to prevent that incident did not cover the transport that caused
it.

WHY PEEL EXECUTORS RATHER THAN WIDEN THE BOUNDARY
-------------------------------------------------
The first repair in that guard widened the boundary to admit any
quote, and its own control caught that as too blunt: `echo 'rm -rf /x'` names a
dangerous command as DATA and must stay allowed. An executor actually runs what
it quotes; `echo` and `printf` do not. That distinction is the discriminator,
and it is what keeps the deny and allow directions both honest.

CONTRACT
--------
`unwrap(cmd)` returns `[cmd]` plus every inner command an executor would really
run. A caller scans all of them. It never raises; on any internal error it
returns `[cmd]`, which is exactly today's behaviour, so a fault here degrades a
guard to its old scope rather than wedging Bash.
"""
import re

# A command position: the start, or after a separator, plus the prefixes that run
# the next word as a command (`sudo sh -c`, `do ssh`).
_START = (
    r"""(?:^|[\n;&|(])\s*"""
    r"""(?:(?:sudo|do|then|else|nohup|time|command|exec)\s+(?:-\S+\s+)*)*"""
    r"""(?:/[\w./-]*/)?"""
)
_QUOTED = r"""(?:"((?:[^"\\]|\\.)*)"|'((?:[^'\\]|\\.)*)')"""
# ssh flags that take a value (`-p 22`, `-J bastion`, `-o Name=x`), then the rest.
# The two forms exclude each other, so a long flag list cannot backtrack.
_SSH_VALUE = r"""-[A-Za-z]*[BbcDEeFIiJLlmOopQRSWw]\s"""
_SSH_FLAGS = (
    r"""(?:(?:""" + _SSH_VALUE + r"""+(?:"[^"]*"|'[^']*'|[^\s"']\S*)"""
    r"""|(?!""" + _SSH_VALUE + r""")-\S+)\s+)*"""
)
_SH_FLAGS = r"""(?:(?:[-+]o\s+\S+|(?![-+]o\s|-[a-z]*c\s)[-+]\S+)\s+)*"""

EXEC_RX = re.compile(
    # The remote command, quoted or bare: `ssh host "cmd"`, `ssh host cmd args`.
    _START + r"""(?:ssh|exe\s+ssh)\s+""" + _SSH_FLAGS + r"""[^\s"'-]\S*\s+""" + _SSH_FLAGS
    + r"""(?:""" + _QUOTED + r"""|([^\s"'-][^\n;&|]*))"""
    + r"""|""" + _START + r"""(?:ba|z|da|k|c)?sh\s+""" + _SH_FLAGS + r"""-[a-z]*c\s+""" + _QUOTED,
    re.S,
)
MAX_DEPTH = 5  # ceiling on executors nested inside executors


def _inside_quotes(text, idx):
    """True if position idx sits inside a quoted string.

    Copied in shape from block-kill-pgid.py, which already used it to tell a
    mention from an invocation. It is needed here for the same reason and it was
    missing on the first cut of this module: the boundary class includes `(`, so
    a Python tuple in a heredoc, `(KILL, 'ssh devbox "kill -9 -1"')`, looked like a
    command boundary and the payload got peeled and denied.

    Caught within minutes of shipping, by the guard refusing to let this
    project's own write-up be written. A gate that blocks the documentation of
    the incident it guards is over-firing, and an over-firing gate gets muted.
    """
    single = double = 0
    i = 0
    while i < idx:
        c = text[i]
        if c == "\\":
            i += 2
            continue
        if c == "'" and double % 2 == 0:
            single += 1
        elif c == '"' and single % 2 == 0:
            double += 1
        i += 1
    return (single % 2 == 1) or (double % 2 == 1)


def unwrap(cmd):
    """[cmd] plus every inner command an executor would actually run.

    The inner capture is escape-aware. A non-greedy `(.+?)` with a backreference
    stops at the first ESCAPED quote, which silently truncated the payload in an
    earlier guard until its own control caught it.

    A match that itself sits inside a quoted string is data, not an executor.
    `ssh h "rm -rf /x"` peels; `echo "ssh h \\"rm -rf /x\\""` and a Python literal
    holding the same text do not.
    """
    return _unwrap(cmd, MAX_DEPTH)


def _unwrap(cmd, depth):
    out = [cmd]
    try:
        for m in EXEC_RX.finditer(cmd):
            start = m.start()
            # Skip the leading boundary character the pattern consumed.
            while start < len(cmd) and cmd[start] in "\n;&|( \t":
                start += 1
            if _inside_quotes(cmd, start):
                continue
            inner = next((g for g in m.groups() if g), None)
            if inner:
                inner = inner.replace('\\"', '"').replace("\\'", "'")
                # An executor can hold another one: ssh host "sh -c '...'".
                out += _unwrap(inner, depth - 1) if depth > 1 else [inner]
    except Exception:
        return [cmd]
    return out
