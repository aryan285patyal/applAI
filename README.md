# Stealth Pipeline — v1

Local job-fit pipeline: scrape ASU student jobs → rule-filter → scrape JDs → grounded
multi-pass scoring against `myProfile.md`, all on a local Ollama model.

## Pipeline & file map (one folder per scan under `jobs/scan_<date>/`)

| Step | Runner | Reads | Writes |
|------|--------|-------|--------|
| 1. Scrape listing | Claude Chrome (manual) | — | `all_jobs.json` |
| 2. Rule filter | `scripts/filter_jobs.py` | `all_jobs.json`, `config/filters.json` | `filter_script_passed_jobs.json`, `filter_script_rejected_jobs.json` |
| 3. Scrape JDs | Claude Chrome (manual) | `filter_script_passed_jobs.json` | `all_job_descriptions.json` |
| 4. **Pass A** — extract requirements | `scripts/pass_a_extract.py` | passed jobs + JDs + `config/candidate_facts.json` | `filter_A_passed_jobs.json`, `filter_A_rejected_jobs.json` |
| 5. **Pass B** — evidence coverage | `scripts/pass_b_coverage.py` | `filter_A_passed_jobs.json` + `myProfile.md` | `filter_B_passed_jobs.json`, `filter_B_rejected_jobs.json` |
| 6. **Pass C** — final scoring | `scripts/score_jobs.py` | `filter_B_passed_jobs.json` + `myProfile.md` | `filtered_jobs.json` |

`filtered_jobs.json` is the final shortlist, sorted by `fitScore`.

## What Pass A and Pass B do

- **Pass A** asks the model to list every JD requirement and tag each `required|preferred`
  and `hard|soft`. It then deterministically drops a job only when a **required + hard** gate
  is one the candidate definitively fails (from `config/candidate_facts.json`). Unknown facts
  are never a drop reason — they're recorded in `gateFlags` for manual review.
- **Pass B** takes those requirements and, for each, forces the model to return
  `met | partial | missing` **plus a quote from the profile as evidence**. That evidence
  requirement is what stops a small model from lazily defaulting every job to the same score.
  It computes `requiredCoverage = (met + 0.5*partial) / (#required)`; jobs below
  `minRequiredCoverage` in `filters.json` (default `0.0` = keep all) go to the reject file.
- **Pass C** scores tier + fitScore **from the coverage table**, not the raw JD cold.

## Setup

Personal files are gitignored — copy the templates and fill in your own, then create a scan
folder for today:

```bash
cp myProfile.example.md myProfile.md
cp config/candidate_facts.example.json config/candidate_facts.json
mkdir -p jobs/scan_$(date +%F)
uv sync   # installs ollama + pydantic into .venv
```

## Running

```bash
uv run python scripts/filter_jobs.py     jobs/scan_2026-07-22
uv run python scripts/pass_a_extract.py  jobs/scan_2026-07-22
uv run python scripts/pass_b_coverage.py jobs/scan_2026-07-22
uv run python scripts/score_jobs.py      jobs/scan_2026-07-22
```

Every project file (`myProfile.md`, `config/*.json`, `bullets*.json`) is resolved from the
repo root by `scripts/paths.py`, so these work from any directory — a relative scan path is
taken as-is when it resolves against the cwd, and against the repo root otherwise.

## GUI

`gui/app.py` is a Textual TUI, so it needs a terminal — it cannot run under `pythonw.exe`.

```bash
uv run python gui/app.py     # or: python gui/app.py
```

Or double-click **`applai.cmd`** in the repo root, which `cd`s to the repo root and runs the
same thing in a terminal window. It's a pointer to the source, not a build: edit `gui/*.py` or
`scripts/*.py`, relaunch, and the changes are live. Don't freeze it into an `.exe` — that
would copy the source and reintroduce a rebuild step for every edit.

For a desktop icon, make a shortcut to Windows Terminal pointing at it:

```powershell
$s = (New-Object -ComObject WScript.Shell).CreateShortcut("$env:USERPROFILE\Desktop\applAI.lnk")
$s.TargetPath = "$env:LOCALAPPDATA\Microsoft\WindowsApps\wt.exe"
$s.Arguments  = '--title applAI -d "<path to>\v1" cmd /c applai.cmd'
$s.WorkingDirectory = "<path to>\v1"
$s.Save()
```

Pick models per stage with env vars (see `scripts/llm.py`):

```bash
EXTRACT_MODEL=qwen3.5:9b COVERAGE_MODEL=qwen3.5:27b-q4_K_M SCORE_MODEL=qwen3.5:27b-q4_K_M \
  uv run python scripts/pass_b_coverage.py jobs/scan_2026-07-22
```

Set `PIPELINE_MOCK=1` to run the whole chain with deterministic stub output (no GPU / no
Ollama) — useful only for testing the file wiring, not for real scores.

## Suggested local models (July 2026)

Structured output is grammar-constrained, so JSON is always valid; the model only affects the
*accuracy of the content* inside it. Use a small model for extraction, your best model for
scoring.

| Your VRAM | Pass A (extract) | Pass B / C (coverage + score) |
|-----------|------------------|-------------------------------|
| 8 GB  | Phi-4-mini / Qwen3 8B | Phi-4 14B (Q4) |
| 12 GB | Qwen3 8B | Qwen3 14B or Phi-4 14B (Q4_K_M) |
| 16 GB | Qwen3 14B | Gemma 3 27B or Qwen3 32B (Q4_K_M) |
| 24 GB | Qwen3 14B | Qwen3 32B / Qwen3.6 27B (Q4_K_M) — best quality |

Keep `OLLAMA_FLASH_ATTENTION=1` and `OLLAMA_KV_CACHE_TYPE=q8_0` set to avoid OOM on the
bigger models.
