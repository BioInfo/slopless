---
name: slop-check
description: Scan a draft or file for common AI-writing tells and rewrite the flagged lines. Use when asked to "check this for slop", "does this sound like AI", "slopcheck this", or to make a draft read less machine-written.
---

# slop-check

1. Get the text. For a file, use its path. For a pasted draft, write it to a temporary `.md` file first.
2. Run the checker:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/slopcheck.py" path/to/draft.md
   ```

   Add `--dashes` if the user also wants em and en dashes flagged. `--list` shows every family and its fix.
3. Return a table, one row per hit: line, family id and name, the flagged text, and a concrete rewrite of that sentence. Write the rewrite; do not restate the generic fix.
4. Apply the rewrites (to the file, or in a revised draft), then run the checker again. Repeat until it reports nothing, or only hits the user chose to keep on purpose. Name those kept hits in one line.

Quoted text, blockquotes, code and frontmatter are not scanned, so a hit there means the exemption markup is missing, not that the quote needs editing.
