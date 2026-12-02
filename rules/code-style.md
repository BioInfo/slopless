---
paths:
  - "**/*.{py,pyi}"
  - "**/*.{js,jsx,ts,tsx,mjs,cjs}"
  - "**/*.{go,rs,java,kt,swift,rb,php,c,h,cpp,hpp,cs}"
  - "**/*.{sh,bash,zsh}"
  - "**/*.{sql,tf,tfvars}"
---

# Code Style

Write code as if a reviewer who has never seen the repo will read the diff.

## The one that gets a PR rejected

**Never reformat a line you were not asked to change.** No re-wrapping, no quote-style swaps, no import reordering, no trailing-comma sweeps, no renaming on the way past. If a file's existing style disagrees with your preference, the file wins. Formatters are enforced by `hooks/format-gate.py`, which runs one only where the project opted in; this rule covers the judgement the hook cannot.

**A diff should read as one change.** If you cannot describe it in a single sentence without "and also", split it.

## Before you write it: the ladder

Read the code the change touches first, then stop at the first rung that holds: **(1)** does this need to exist at all · **(2)** already in this repo, so reuse it · **(3)** stdlib · **(4)** a native platform feature (`<input type="date">` over a picker lib, a DB constraint over app code) · **(5)** a dependency already installed · **(6)** one line · **(7)** only then, the minimum that works. Validation at trust boundaries, data-loss handling, security and accessibility are never on the ladder.

**A deliberate shortcut with a known limit gets a comment naming the limit and the upgrade trigger** (`# ceiling: global lock; per-account locks if throughput matters`). Without the trigger, a deferral quietly becomes permanent.

**Non-trivial logic (a branch, a parser, a money or security path) leaves one runnable check behind** if the repo has none covering it: the smallest assert or test that fails when the logic breaks. Trivial one-liners need none.

## Edit size

**Edit the hunk, not the file.** Use `Edit` with a tight `old_string`; reach for `Write` only for a genuinely new file or a rewrite that was the actual request.

**Delete dead code rather than commenting it out.** Git holds the history.

**Do not add a dependency without saying so.** Name it, say what it replaces, and say why the standard library will not do.

## Moving code between modules

**★ A RE-EXPORT IS A SEPARATE BINDING, SO A MOVE ORPHANS EVERY TEST PATCH AIMED AT THE NAME.** `monkeypatch.setattr(oldmod, "thing", fake)` rebinds only the old module's name. Move the reader and the patch still applies, still raises nothing, and stops reaching. **`ruff --select F821,F401` cannot see this: both modules are valid and every name resolves.**

**Before moving code out of a module, scan the test tree for the patch targets the move orphans.** Parse, do not grep - collect every `monkeypatch.setattr(<mod>, "<name>")` under `tests/` and intersect it with the names the moved range **defines and also reads**, plus the names it **reads from outside**. Repoint each orphan in the same commit as the move, and pin one with a control that asserts both directions.

## What a reviewer will flag

The four GitClear signals that moved most for AI-written code; check them before handing work over.

- **Duplication.** Before pasting a block you already wrote, extract it or call the existing one.
- **Error masking.** A bare `except: pass`, a `catch {}`, or `|| true` on a check turns a failure into a wrong answer.
- **Reuse.** Search for the helper before writing a second one.
- **Legacy.** Touching old code is normal work, not a special event.

## Comments

**Comment the trap, not the code.** Match the density of the file you are in.

**No section-banner comments, no changelog comments, no "// Step 1" narration.** If a function needs a map to read, it is too long.

## Before you hand it over

1. Run the project's own tests. Name the command and paste the result rather than asserting it passed.
2. Read your own `git diff`. Every line in it should be a line you meant to change.
3. If the diff contains formatting you did not intend, revert those lines before anything else.

Verification is not optional (`rules/quality-gates.md`, P38).

## Two calibrations

**A reviewer asked to find gaps will find some.** Fix what affects correctness or the stated requirement; leave the rest.

**Clean code does not make the agent more correct, it makes it cheaper:** fewer tokens and file revisits, the same pass rate.

## A repo's daily commands go in its own `AGENTS.md`, with quiet flags

**When you learn a repo's build/test/lint command, write it into that repo's `AGENTS.md` the same session, in the exact form you would type it, quiet flags included** (`npx vitest run <file> --reporter=dot`, `uv run pytest -q <path>`, `npm run lint -- --quiet`). **Do not invent one:** a wrong command in an `AGENTS.md` is worse than none, so verify it runs before you record it.
