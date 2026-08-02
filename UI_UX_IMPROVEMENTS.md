# GUI / UX improvement ideas (Textual TUI, `GUI` branch)

Backlog for `gui/app.py` / `gui/gui_env.py` / `gui/runner.py`. Nothing here is built unless
noted — this is on top of the already-tracked placeholders in `gui/MODEL_VIEW_PLAN.md`
(live resource monitor, model dropdowns from Ollama, GPU controls).

## Navigation & workflow

- **Number-key tab jump** (`1`-`8`) in addition to arrow keys — faster than arrowing across the
  sidebar every time, especially once there are more views.
- **Command palette** — Textual ships one (`ctrl+p`) for free; wire it to actions like "run Pass
  A", "jump to latest scan", "open myProfile" instead of only mouse/arrow navigation.
- **Remember last view + last scan folder across restarts.** Today `latest_scan_dir()` always
  picks the most recent `scan_*` folder and the app always opens on the same default view —
  fine for a single active scan, annoying if you want to revisit an older one without hunting
  through the file browser modal every time.
- **Decouple live-run state from the visible tab.** `RunnableView`'s `_live` / `_live_order`
  state (in `app.py`) appears to live on the view instance itself — confirm whether switching
  away from Pass A mid-run and back preserves the streaming detail, or whether it's lost. If
  it's lost, move run execution to a background worker keyed by pass, independent of which tab
  is focused, so a long Pass B run isn't at risk of feeling "stuck" if you tab away.

## Data visibility

- **Job detail drill-down.** The Pass A/B/Score results tables already have every field needed
  (full JD text, per-requirement kind/gate, coverage status + evidence quote) but it's rendered
  as static truncated text. A modal (reusing the existing `FileBrowserModal` pattern) that opens
  on row-click and shows one job's full requirement/evidence trail would make debugging a
  surprising score much faster than grepping the JSON by hand.
- **Sortable/filterable results tables.** `ruled_table()` builds a Rich `Table` rendered into a
  `Static` widget — good for looks, but static text can't be sorted or searched. Consider
  swapping to Textual's `DataTable` widget (already imported in `app.py`) for the main results
  views so you can sort by fitScore/tier or filter by title substring interactively.
- **Multi-scan comparison view.** The Opus-vs-local table in `IMPROVEMENTS.md` was built by
  hand in Markdown. A built-in "compare two scans" view (pick scan A / scan B, diff
  `filtered_jobs.json` by `jobReqId`, show score/rank delta) would turn that one-off exercise
  into a reusable tool for catching scorer regressions.
- **fitScore distribution front and center.** `SCORE_HIST_BUCKETS` already computes a histogram
  in `load_score_data()` — surface it as a small inline sparkline/bar at the top of the Score
  view so "how good was this batch overall" is visible before scrolling into the ranked table.

## Feedback & error handling

- **Toast notifications** (`self.notify()`, built into Textual) for pass completion and errors,
  rather than relying solely on the status pill — easy to miss if you're not looking at that
  exact pane when a long run finishes.
- **Persistent, scrollable error log.** Parse errors currently show as a truncated one-line
  string per job (`detail: f"parse error: {str(e)[:60]}"` in `runner.py`). Across a batch of 15+
  jobs a handful of failures can get overwritten/lost in the live results view — keep an
  append-only error pane per run.

## Onboarding

- **First-run wizard.** `myProfile.md` / `config/candidate_facts.json` missing today just reads
  as empty text silently (`profile_p.read_text(...) if profile_p.exists() else ""` in
  `runner.py`) — a new user gets confusing blank scores with no explanation. Detect missing
  files on launch and offer to copy the `.example.*` templates + walk through the key gate
  facts (license, work-study, hours) inline.

## Visual / theming

- **Dark theme toggle.** `gui_env.py` is Solarized **light** only (`APP_BG = BASE3`). Given this
  is a late-night job-hunt tool, a dark variant (swap `BASE3`/`BASE2` roles for `BASE03`/`BASE02`
  — Solarized already defines both halves of the palette) would be a small, high-value addition.
- **ASCII fallback for block/braille characters.** Progress bars and any future sparklines use
  `█`/`░`/braille spinner frames (`SPINNER_FRAMES` in `gui_env.py`). Verify behavior over
  SSH/older terminals and provide a plain-ASCII fallback mode if glyphs don't render.
- **Small-terminal layout testing.** `CELL_MIN_HEIGHT`/`CELL_MAX_HEIGHT` and the equal-slot math
  in `app.py` handle resizing, but verify readability below ~80 columns — the 4-column Model
  view assignment grid in particular is likely to feel cramped.

## Once dependent features exist

- **"New since last scan" badge** on job rows once `seen_jobs.json` dedup ships (see
  `PIPELINE_IMPROVEMENTS.md`) — highlight genuinely new postings instead of showing the full
  list every time.
- **Quick actions once resume generation exists**: "open resume/cover-letter folder for this
  job", "copy shortlist to clipboard" from the Score view.
