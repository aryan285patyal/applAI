# Pipeline improvement ideas (beyond IMPROVEMENTS.md)

Backlog of ideas for the scraping/filtering/scoring pipeline, on top of what `IMPROVEMENTS.md`
already recommended (candidate_facts gating, Pass A/B/C, few-shot-over-LoRA). Nothing here is
built — this is a prioritized idea list for future sessions. See `CLAUDE.md` for what's
actually implemented today.

## High leverage

- **Automate scraping.** Steps 1 & 3 are still manual Claude-Chrome copy/paste (per
  `README.md`). Build the `knownSites/<site>/listing_extractor.js` + `jd_extractor.js` DOM
  tools from `plan_v3.md` (Playwright or a saved JS snippet run via Claude Chrome once, then
  reused). This is the single biggest unlock for running scans on a schedule instead of by hand.
- **`seen_jobs.json` cross-scan dedup.** Right now every `scan_<date>/` is independent — the
  same posting can be re-scored on every run. Implement the `plan_v3.md` state machine
  (`discovered → rule_passed → described → shortlisted → generated → applied`) keyed by
  `jobReqId` so only genuinely new postings flow through the expensive passes.
- **Speed-to-apply signal.** `IMPROVEMENTS.md` §6 notes on-campus jobs are often first-come;
  a better score sent a week late loses to a worse one sent same-day. Add a `postedHoursAgo` /
  `urgency` field computed in the rule filter, and surface a "apply today" flag on freshly
  posted Tier-1/2 jobs — this is a scoring feature, not just a UI one.
- **Effort-vs-reward field.** Also from §6: adjust `fitScore` by how many applicants a
  low-barrier role likely draws, so a long-shot research role at fitScore 60 isn't weighted the
  same as an easy Tier-3 role at fitScore 60 that's actually easier to win. Feed this from the
  eventual `outcomes.json` once it has data.
- **Outcomes feedback loop (`FeedBack/outcomes.json`).** Nothing logs `applied` /
  `interview` / `rejected` / `offer` yet. This blocks both the effort-vs-reward signal above and
  any future few-shot recalibration of the rubric — start logging from the very first real
  application, even before anything consumes the data.

## Scoring quality

- **Cheap re-rank pass.** `IMPROVEMENTS.md` §4 suggests NOT stuffing all JDs into one prompt for
  relative calibration (blows local-model context), but a final pass that sees only
  `{title, fitScore, one-line reason}` across the whole shortlist and reorders is cheap (tiny
  context) and gives calibration you don't get from independently-scored jobs.
- **Move every hard gate to Python, not just license/FWS.** `pass_a_extract.py::gate_check()`
  currently special-cases driver's license and work-study by string-matching the requirement
  text; genuinely deterministic gates (campus, posting age) are already script-side in
  `filter_jobs.py`, but any newly-discovered hard-gate pattern should extend `gate_check()`
  rather than being left to Pass A/B judgment.
- **More candidate_facts fields**, per `IMPROVEMENTS.md` §3 — only add ones a JD could actually
  gate on: prior paid/customer-service experience, weekly hours cap, transport radius/commute.
  Do **not** pad the skills list further — it's already saturated for on-campus roles.
- **Hybrid profile format.** §2's recommendation: keep `myProfile.md` as the human doc, generate
  a machine-readable `profile_index.json` (structured front-matter: skills, availability, work
  auth, gate facts + short prose evidence) that Pass B/C read instead of the whole raw file.
  Strips the `[NEEDS INPUT]` / `[CONFIRMED]` meta-commentary that wastes a quantized model's
  attention today.
- **Systematic model divergence tracking.** The Opus-vs-local comparison in `IMPROVEMENTS.md`
  was a one-off manual exercise. Turn it into a recurring, cheap spot-check: periodically score
  a small sample with a stronger model and log the delta, so scorer drift/regressions are caught
  continuously instead of by hand every few weeks.

## RAG / context scaling

- **Chunk the profile (and eventually resumes/READMEs/past applications) into a local vector
  store**, retrieving only the relevant chunks per job instead of re-reading the whole profile
  every pass. Already flagged as "not started, nothing depends on it yet" in `gui_env.py`'s
  Usage view copy — worth prioritizing once `myProfile.md` grows past what fits comfortably in
  context, or once the resume generator needs project-level detail beyond the skills section.

## Engineering hygiene

- **Wrap the scripts in a real CLI** (`typer`, per `todo.md`'s own "deliberately not in v1"
  list) — `stealth run passA --scan jobs/scan_2026-07-22 --model ...` instead of four separate
  `uv run python scripts/...` invocations with positional args.
- **Validate config with pydantic**, not raw `json.loads(...)` dict access, for
  `config/filters.json` and `config/candidate_facts.json` — catches typos/missing keys at
  startup instead of a `KeyError` mid-run.
- **Add tests.** There is currently no test directory at all. `filter_jobs.py::parse_date`,
  `pass_a_extract.py::gate_check`, and `pass_b_coverage.py::required_coverage` are pure
  functions with no LLM dependency and are the highest-value, cheapest things to unit test —
  a regression in the gate logic silently drops jobs with no signal.
- **Archive/prune old `jobs/scan_*` folders.** This directory only grows; decide a retention
  policy (e.g. keep raw JSON, drop generated PDFs after N months) before it becomes unwieldy.
- **Guard against accidentally committing personal data.** `myProfile.md`,
  `config/candidate_facts.json`, `IMPROVEMENTS.md`, and `jobs/` are gitignored, but a
  `git add -f` or a copy-paste into a tracked file would leak them silently. A pre-commit hook
  that greps staged diffs for obviously personal strings (email, phone) would be cheap insurance.
