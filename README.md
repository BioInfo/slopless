<p align="center">
  <img src="banner.jpg" alt="Slopless" width="100%">
</p>

<p align="center">
  <a href="https://github.com/BioInfo/slopless"><img src="https://img.shields.io/github/stars/BioInfo/slopless?style=flat&color=yellow" alt="Stars"></a>
  <a href="https://github.com/BioInfo/slopless/network/members"><img src="https://img.shields.io/github/forks/BioInfo/slopless?style=flat&color=blue" alt="Forks"></a>
  <a href="https://github.com/BioInfo/slopless/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-green" alt="License"></a>
  <a href="https://github.com/BioInfo/slopless/actions/workflows/test.yml"><img src="https://github.com/BioInfo/slopless/actions/workflows/test.yml/badge.svg" alt="Tests"></a>
  <a href="PRINCIPLES.md"><img src="https://img.shields.io/badge/principles-80-informational" alt="Principles"></a>
  <a href="#the-mods"><img src="https://img.shields.io/badge/Claude_Code-2.1.287%2B_mods-blueviolet" alt="Mods"></a>
</p>

<p align="center">
  <a href="#quick-start">Quick Start</a> &bull;
  <a href="#the-anti-slop-system">Anti-Slop</a> &bull;
  <a href="#the-method">The Method</a> &bull;
  <a href="#the-config">The Config</a> &bull;
  <a href="#the-hooks">The Hooks</a> &bull;
  <a href="#the-mods">The Mods</a> &bull;
  <a href="#read-this-before-you-copy-anything">Read First</a>
</p>

---

A linter for AI-sounding prose, plus the Claude Code rules, hooks and plugins I use every day. They're for anyone who wants the model to write like a person and wants it stopped before it runs an expensive command by mistake.

The quickest thing to try is **slopcheck**, a linter for prose that reads as machine-written. Here's a draft of the kind a model hands back:

> Great question! In today's fast-paced world, caching is a crucial part of any robust system. It's not just about speed. It's about reliability.
>
> Here's why this matters: the cache serves as a buffer between the app and the database, and it fundamentally changes how requests flow.

slopcheck's report on it:

```
$ python3 slopcheck/slopcheck.py draft.md
8 hit(s) in 1 file(s).
draft.md:1: [S06] forced-contrast: "opening, It's not just about speed. It's about" -> say what it is; drop the half you do not mean
draft.md:1: [W02] intensifier: "crucial" -> cut the adjective; give the number or the effect
draft.md:1: [W02] intensifier: "robust" -> cut the adjective; give the number or the effect
draft.md:1: [W06] stock-opening: "In today's fast-paced world" -> open on the point or the ask
draft.md:1: [W13] sycophancy: "Great question" -> delete it
draft.md:3: [W11] importance-stamp: "this matters" -> name what it does or what it costs
draft.md:3: [W24] copula-dodge: "serves as a" -> is / has
draft.md:3: [W27] heres-announcer: "Here's why" -> delete the frame and state the claim
```

Install it as a plugin and it checks every Markdown file the model writes, so the model fixes those lines before you read them. The `slop-check` skill comes with it: ask "does this sound like AI?" and you get each flagged line back with a rewrite.

```
/plugin marketplace add BioInfo/slopless
/plugin install slopcheck@slopless
```

The rest of the repo:

- **The writing rules.** `rules/writing-voice.md` is the prose version of what slopcheck checks, for the model to follow while it writes.
- **The method.** 80 numbered principles for working with an agent that can be confidently wrong. Each one comes from a specific mistake. You can cite them in a review or a design doc without using any of the tools.
- **The config.** Rules, hooks, guard mods, settings and a statusline, the files you copy into `~/.claude/`. Every guard has tests for what it must block and what it must let through.

## Read this before you copy anything

Copy less of this than you expect to.

In July 2026 Anthropic [removed over 80% of Claude Code's own system prompt](https://claude.dev/blog/the-new-rules-of-context-engineering-for-claude-5-generation-models/) for Opus 5 and Fable 5, with no measurable loss on their coding evals. They found they had been overconstraining the model, and that on this generation the constraints did more harm than good. They now say to let the model use judgement, design interfaces instead of writing examples, and load context as it's needed.

In April 2026 Anthropic [added one line to that same system prompt](https://www.anthropic.com/engineering/april-23-postmortem), a length limit (*"keep final responses to ≤100 words unless the task requires more detail"*). Together with other prompt changes it hurt coding quality, one evaluation showed a 3% drop on both Opus 4.6 and 4.7, and they reverted it four days later.

Every rule you load costs something, so I'd do this:

- Prefer a hook to a rule, because a hook runs every time.
- Prefer a skill to a paragraph in `CLAUDE.md`, because a skill loads only when it's relevant.
- Spend your `CLAUDE.md` budget on **gotchas a reader couldn't infer from the repo**.
- Audit for contradictions. If your system prompt, skills and `CLAUDE.md` disagree, the model spends reasoning sorting that out before it starts.
- Run `/doctor` in a Claude Code session. Anthropic built it to trim these files.

## Quick Start

```bash
git clone https://github.com/BioInfo/slopless.git
cd slopless

# Pick what you need.
mkdir -p ~/.claude/rules ~/.claude/hooks
cp rules/writing-voice.md ~/.claude/rules/     # anti-slop writing rules
python3 slopcheck/slopcheck.py --selftest      # the linter runs standalone too
cp rules/code-style.md ~/.claude/rules/        # loads only when source files are in play
cp hooks/block-rm-rf.py hooks/block-kill-pgid.py hooks/exec_unwrap.py ~/.claude/hooks/  # hard guards
cp hooks/format-gate.py hooks/websearch-year.py ~/.claude/hooks/  # optional
cp statusline.py ~/.claude/statusline.py
```

The guard mods install from inside Claude Code (2.1.287 or later):

```
/plugin marketplace add BioInfo/slopless
/plugin install secrets-guard@slopless
```

`settings.json` is there for reference. It grants `Bash(*)`, `Write(*)` and `Edit(*)` with `defaultMode: acceptEdits`. That suits a personal machine and is a poor fit for a managed work laptop, so read the `permissions` block before you use any of it.

| Piece | Needs |
|---|---|
| `rules/`, `METHOD.md`, `PREFLIGHT.md` | any Claude Code version |
| `slopcheck/` | Python 3.10+, standard library only |
| `hooks/` | Python 3.10+, standard library only; tested on Linux and macOS |
| `mods/` | Claude Code 2.1.287+ |
| `statusline.py` | Python 3.10+, standard library only |

## The Anti-Slop System

`rules/writing-voice.md` is what the model reads before it writes. `slopcheck/` checks what it wrote anyway.

**The rules file** covers banned words and phrases in twelve categories: LLM verbs (`delve`, `leverage`, `utilize`), hollow intensifiers (`crucial`, `robust`, `seamless`), abstract poetry (`tapestry`, `journey`, `landscape`), stock openings, performed reactions, faux-depth closers, mechanical transitions and the rest. It also covers structure: forced contrasts, rhetorical questions, lists of three, paragraphs all the same length and sentences built to match. Some rules come from research on detecting AI text: vary sentence length, back each claim with something concrete, and pick words by connotation. Fill in the voice section with your own; the banned lists and anti-patterns aren't personal.

**slopcheck** has 50 rule families:

| Group | Catches | For example |
|---|---|---|
| Words and phrases (32) | stock phrasing models reach for | `delve`, `crucial`, `serves as a`, `Here's why`, `Great question` |
| Structure (16) | sentence and paragraph shapes | `not X, it's Y`, rule of three, three sentences of the same length, a last line that restates the paragraph |
| Dashes (2, off by default) | em and en dashes | turn on with `--dashes` |

It skips code, quoted text, blockquotes, frontmatter and URLs, so quoting a phrase to talk about it doesn't count. Every family has a sentence it must catch and one it must leave alone, and `--selftest` fails if either goes wrong. CI runs it on every push.

```bash
python3 slopcheck/slopcheck.py draft.md          # report; exit 1 on any hit
python3 slopcheck/slopcheck.py --max 3 draft.md  # allow up to 3
python3 slopcheck/slopcheck.py --json draft.md   # for scripts
python3 slopcheck/slopcheck.py --list            # every rule and its fix
```

As a `PostToolUse` hook on Write and Edit, it reads the file the model just wrote and hands any hits back to the model as context. It never blocks a write, and it stays silent on code files and on its own errors. Standalone, it's one Python file with no dependencies.

## The Method

| File | What it is |
|---|---|
| `PRINCIPLES.md` | All 80 principles, one line each. The reference card. |
| `METHOD.md` | The full canon, grouped into ten sections, with the reasoning. |
| `PREFLIGHT.md` | The checklists. What to run before you act, before you believe a result, before a claim leaves the session, before you publish. |

Most of the principles come down to this one:

> **An instrument that cannot fail certifies whatever you point it at.**

Nearly every expensive mistake here was a check like that. A dry run printed nothing and exited zero. A freshness check read a timestamp its own producer wrote. A scan found zero and had never been tried on a known hit.

The other one I use most is about written rules:

> **Passive text loses to habit. A principle with no artifact has no enforcement.**

Where a principle can be code, I made it a hook.

## The Config

```
PRINCIPLES.md          # 80 principles, one line each
METHOD.md              # the full canon
PREFLIGHT.md           # the checklists
CLAUDE.md              # an example global CLAUDE.md
CHANGELOG.md           # what changed in each release
slopcheck/
  slopcheck.py         # the linter: one file, standard library only
  test_slopcheck.py    # CLI, hook and exemption tests
  .claude-plugin       # makes it installable with /plugin
  hooks                # PostToolUse wiring for the plugin
  skills               # slop-check: flagged lines back with rewrites
rules/
  writing-voice.md     # anti-AI-slop writing rules (100+ banned patterns)
  subagent-models.md   # the subagent output cap and what to do about it
  quality-gates.md     # verify before presenting, incremental over full
  operational.md       # API errors, liveness, shell traps that exit 0
  code-style.md        # path-scoped: no drive-by reformatting, edit the hunk
hooks/
  block-rm-rf.py       # hard deny on rm -rf
  block-kill-pgid.py   # hard deny on the kill -9 -$PGID footgun
  exec_unwrap.py       # shared: unwraps ssh / sh -c so guards see the payload
  test_public_guards.py # controls for both guards, in both directions
  format-gate.py       # runs a formatter only where the repo opted in
  websearch-year.py    # adds the current year to a search with no time anchor
mods/                  # guard mods, Claude Code 2.1.287+
  secrets-guard        # denies writes of secret files and credential-shaped content
  read-first           # recovers from "File has not been read yet"
  rollback-notice      # says a denied Bash call ran nothing; refuses commit -F /tmp
  delegation-drift     # counts inline calls since the last subagent; refuses poll loops
settings.json          # reference only, read the permissions block
statusline.py          # one line: git, model, context, usage limits, cost, cache
.claude-plugin/
  marketplace.json     # makes slopcheck and the mods installable with /plugin
.github/
  workflows            # CI: hook and slopcheck tests on Linux and macOS
  ISSUE_TEMPLATE       # false positive and missed slop reports
```

## The Hooks

The first two are hard denies on `PreToolUse`, because you can't undo either mistake.

**`block-rm-rf.py`** denies `rm -rf` however the flags are written: `-rf`, `-fr`, `-Rf`, `-r -f`, `--recursive --force`. It also catches it after a `&&`, `;` or `|`, inside a loop or an `if`, and through `xargs` or `find -exec`.

**`block-kill-pgid.py`** denies `kill -9 -<pgid>`. On an orphaned process the PGID resolves to `1`, and `sudo kill -9 -1` kills every process on the machine. It matches `kill` only, because matching `pkill` would fire on every ordinary `pkill -f`.

**`exec_unwrap.py`** unwraps a command so the guards can read what's inside it, because a `PreToolUse` hook that reads only the outer command misses the payload in `ssh host "rm -rf /data"` or `sh -c 'kill -9 -1'`. This one gets past ssh flags and through one wrapper inside another.

**`test_public_guards.py`** runs 68 checks, on commands the guards must deny and commands they must allow, then replays the Bash commands from your own Claude Code session transcripts through both guards. The replay shows what they'd wrongly block in your work.

```bash
python3 hooks/test_public_guards.py          # full, includes the traffic sweep
python3 hooks/test_public_guards.py --quick  # directed checks only
```

The full run prints up to five of your own commands that tripped each guard. They come from your session transcripts, so read them before pasting the output into an issue.

Wire them in `settings.json` under `hooks.PreToolUse` with matcher `Bash`.

**`format-gate.py`** (`PostToolUse`, matcher `Edit|MultiEdit|Write`) runs a formatter only where the repo opted in: a `.prettierrc`, a `prettier` key in `package.json`, a ruff config. It stops looking at the repo root, so a stray config in your home directory cannot opt every repo in. Without that check, a three-line change can turn into a whole-file diff because a formatter ran at its defaults over a project with different ones. `python3 hooks/format-gate.py --selftest` runs its controls.

**`websearch-year.py`** (`PreToolUse`, matcher `WebSearch`) appends the current year to a query that names no year and no word like "latest", so a search for a library's docs does not come back with the version from two years ago. It returns the documented `updatedInput` field and carries every other input field over. A common version of this hook returns `modifiedToolInput`, which isn't a hooks API field, so it does nothing and gives no error. `python3 hooks/websearch-year.py --selftest` runs its controls.

## The Mods

A hook sees one tool call and can allow it or deny it. A mod is a plugin of TypeScript function hooks (Claude Code 2.1.287 and later) that wraps the call, so it can run the tool, read the result, and change what the model sees next. Each mod here ships with its own tests, and the build runs them against the published copy.

A mod is code that runs with your permissions and is not sandboxed. Read the four here before you install them; together they are under 300 lines.

**`secrets-guard`** denies Edit, Write and NotebookEdit on secret locations (dotenv files, private keys, `~/.ssh`, `~/.aws`, `~/.gnupg`, the `pass` store) and on any content carrying a credential shape, including a password inside a URL. It also denies Bash writes to those paths and Bash reads that would print them. The allow cases came from real traffic the first version blocked: a `jq` path `.env.FLAG` and a stray `2>/dev/null` are not writes to a dotenv file.

**`read-first`** handles the engine's "File has not been read yet" error. On Edit it reads the file and retries once, which is safe because `old_string` must match exactly. On Write it does not retry: it returns the head of the file with the error and lets the model decide, because a Write would replace content the model never saw. It has not yet been seen to fire in live use.

**`rollback-notice`** tells the model that a denied Bash call ran nothing. When a `PreToolUse` gate denies a call, the heredoc that was meant to write a file didn't run either, and the model tends to re-run only the half it cared about. That once cost me a commit. This mod adds the reminder to the denied result, and refuses `git commit -F` from the shared `/tmp`, where a concurrent session's stale file once became a commit message.

**`delegation-drift`** counts main-thread Bash, Edit and Write calls since the last subagent dispatch and nudges at every tenth. It also refuses a foreground `until`/`while ... sleep` poll loop, since the harness already notifies you when background work finishes.

```bash
claude plugin test mods/secrets-guard           # run one mod's tests
claude --plugin-dir mods/secrets-guard          # try it for one session
```

To load them every session, export `CLAUDE_CODE_PLUGIN_DIRS` as a colon-separated list of the mod directories.

## Model Routing

If every response stops at the same output-token count, check your settings files for a cap. A managed-settings file outranks every other scope. A higher-precedence settings file I had forgotten about set `CLAUDE_CODE_MAX_OUTPUT_TOKENS` to 8,000 and capped the main loop and every subagent. `rules/subagent-models.md` says where to look.

Keep each write small either way, because a response that hits the cap while it's still thinking returns nothing. Write in chunks of roughly 4K tokens, have agents append to files as they go, and never ask a subagent to echo a large file back in its reply.

| Model | Best for |
|-------|----------|
| Haiku | File search, monitoring, lookups |
| Sonnet | Code generation, batch edits, analysis |
| Opus | Architecture decisions, complex planning |

## The Statusline

```
slopless ⎇ main* │ Opus · high │ ctx ▰▱▱▱▱▱▱▱ 18% 180.2k/1M ⟲500k │ 5h 24% ↻2h15m │ 7d 67% ↻3d11h │ $4.37 · $5.8/h │ cache 91% ♨50m
```

One line: directory and git state, model and effort, context used against the window and the auto-compact point, the 5-hour and 7-day usage limits with time to reset, cost and burn rate, and prompt-cache hit rate. It reads only fields documented on the [statusline page](https://code.claude.com/docs/en/statusline), needs no `jq`, drops segments from the right on a narrow terminal, and prints just the directory if the input is malformed.

## How this repo is built

A script builds it from my live `~/.claude`. The build fails if it finds anything private, if a guard or a mod fails its tests, or if the file map above doesn't match the tree. `CLAUDE.md`, `rules/`, `settings.json`, `statusline.py` and `format-gate.py` are adapted by hand, and the script flags each one for review when the file it came from changes.

## Contributing

Found a word or pattern that should be banned, or a slopcheck hit that reads fine? Open an issue with the [missed slop](https://github.com/BioInfo/slopless/issues/new?template=missed-slop.yml) or [false positive](https://github.com/BioInfo/slopless/issues/new?template=false-positive.yml) template, or send a PR with a test case.

## Related

[Claudelicious](https://github.com/BioInfo/claudelicious) is the companion repo: why each piece of a Claude Code harness exists and how the pieces fit together.

## License

[MIT](LICENSE)

---

<p align="center">
  <sub>Built by <a href="https://x.com/builderleader">@builderleader</a></sub>
</p>
