# Stealth Pipeline — todo v1 (MVP)

The goal of v1 is to run ONE slice of the pipeline end to end, mostly by hand, so you
understand every moving part before automating anything. No Playwright, no dedup, no
templates, no PDF. Just: scrape → rule-filter → get JDs → score.

## What v1 does (the whole flow)

```
[Claude Chrome, manual]  scrape listing page   ->  all_jobs.json
[Python script]          rule-filter           ->  new_jobs.json  + non_fits.json
[Claude Chrome, manual]  scrape each JD         ->  all_job_descriptions.json
[Ollama, Python script]  semantic fit-scoring   ->  filtered_jobs.json
```

Two steps are you pasting a prompt into Claude Chrome and saving its JSON reply to a file.
Two steps are Python scripts you run yourself. Nothing else.

**Prerequisites:** Ollama is installed. At least one chat model finished downloading — you
can build and test everything below with `qwen3.5:9b` (smallest, done first) and switch the
scorer to `qwen3.5:27b-q4_K_M` later. You do NOT need all three models to start.

---

## Phase 0 — Learn the tools first (30-45 min, no building yet)

Do a little reading before touching anything, so the commands below aren't magic.

- [ ] **uv** — the Python project/dependency manager you'll use for everything.
      Search: `uv astral getting started`, then skim the "Working on projects" page.
      You only need to understand five commands: `uv init`, `uv add`, `uv remove`,
      `uv run`, `uv sync`.
- [ ] **Ollama CLI** — Search: `ollama cli commands cheat sheet`. You need `ollama list`,
      `ollama ps`, `ollama run`, `ollama pull`.
- [ ] **Ollama structured outputs** — this is THE concept that makes the whole thing
      reliable. Search: `ollama structured outputs format json` and read Ollama's own blog
      post on it. Takeaway: you can hand Ollama a JSON schema and it forces the model to
      reply with matching JSON.
- [ ] **Ollama Python library** — Search: `ollama python library chat`. Skim the README.
- [ ] **Pydantic (you already know this)** — you'll only use two methods:
      `.model_json_schema()` (to give Ollama the schema) and `.model_validate_json()`
      (to turn the reply back into a typed object).

You don't need to read about LangChain / LlamaIndex / agents. This pipeline is plain
Python; frameworks would only get in the way at this stage.

---

## Phase 1 — Environment setup

### 1a. Install / verify uv
- [ ] Check if you already have it: run `uv --version`. If it prints a version, skip to 1b.
- [ ] If not, install it. On Windows (PowerShell):
      ```powershell
      powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
      ```
      Search if it errors: `install uv windows powershell`.
- [ ] Close and reopen your terminal, then confirm: `uv --version`.

### 1b. Create the project
- [ ] Pick a home for the project, then:
      ```
      uv init stealth
      cd stealth
      ```
      Search if confused about what `uv init` created: `uv init project structure`.
- [ ] Delete the sample `main.py` uv created — you won't use it.

### 1c. Add the two dependencies v1 needs
- [ ] ```
      uv add ollama pydantic
      ```
      That's all v1 needs. (`typer`, `sqlmodel`, `playwright`, PDF tools come in later
      versions.) Search: `uv add vs pip install` if you want to understand what happened
      to `pyproject.toml` and the lockfile.

### 1d. Confirm Ollama works from the command line
- [ ] `ollama list` — you should see your downloaded models. If empty, wait for downloads.
- [ ] Test one interactively: `ollama run qwen3.5:9b` then type `hi`, confirm it replies,
      then type `/bye` to exit.
- [ ] While you're here, set these environment variables (System Settings > Environment
      Variables on Windows) so the bigger models don't OOM later — you can do this now or
      before you switch to the 27B:
      ```
      OLLAMA_FLASH_ATTENTION = 1
      OLLAMA_KV_CACHE_TYPE   = q8_0
      ```
      Restart Ollama (or reboot) after setting them. Search: `ollama environment variables windows`.

### 1e. Confirm Ollama works from Python (the "hello world" of this whole project)
- [ ] Create a throwaway file `scratch.py`:
      ```python
      from ollama import chat
      r = chat(
          model="qwen3.5:9b",
          messages=[{"role": "user", "content": "Reply with only the word: ok"}],
          think=False,
      )
      print(r.message.content)
      ```
- [ ] Run it: `uv run python scratch.py`. You should see `ok`.
      - If `think=False` throws an error, your ollama package is old — run `uv add ollama`
        again to update, or remove the `think=False` line and add `/no_think` to the end of
        the content string instead.
- [ ] Once it prints `ok`, delete `scratch.py`. The plumbing works. Everything else is
      variations on this call.

---

## Phase 2 — Create the v1 folder structure

Inside `stealth/`, create these by hand:

```
stealth/
├── pyproject.toml          (already made by uv)
├── myProfile.md            <- YOU paste your profile here
├── config/
│   └── filters.json        <- rule-filter settings
├── scripts/
│   ├── filter_jobs.py
│   └── score_jobs.py
└── jobs/
    └── scan_2026-07-22/    <- one folder per scan, name it with today's date
```

- [ ] Create the `config/`, `scripts/`, and `jobs/scan_<today>/` folders.
- [ ] Copy your existing `my_profile.md` into the project root as `myProfile.md`. The scorer
      reads this as plain text — no special format needed for v1.
- [ ] Create `config/filters.json` with:
      ```json
      {
        "maxPostingAgeDays": 30,
        "allowedCampuses": ["Tempe", "Polytechnic", "Downtown Phoenix", "Online"],
        "titleBlocklist": ["custodian", "grounds", "groundskeeper", "dining", "cashier", "kitchen"]
      }
      ```
      Adjust the campus list and blocklist to your real preferences.

---

## Phase 3 — Step 1: Scrape the listing (manual, Claude Chrome)

- [ ] Open the job listings page in Chrome (e.g. your ASU Workday student-jobs search),
      logged in, with results showing.
- [ ] Open Claude in the Chrome extension and paste this prompt EXACTLY:

> You are looking at a job listings page in my current browser tab. Extract every job
> posting in the list. If the list is paginated, page through ALL pages until there are no
> more results. Return ONLY one valid JSON object — no prose, no explanation, no markdown
> code fences — in exactly this shape:
>
> {
>   "source": "<short name of this job board>",
>   "sourceUrl": "<the current page URL>",
>   "scannedOn": "<current date and time, ISO 8601>",
>   "totalCaptured": <number of items in the jobs array>,
>   "jobs": [
>     {
>       "jobReqId": "<the requisition / job ID>",
>       "title": "<job title>",
>       "detailUrl": "<absolute URL to THIS job's detail page>",
>       "campus": "<campus / location, or null>",
>       "remoteType": "<remote, hybrid, onsite, or null>",
>       "department": "<hiring department or org, or null>",
>       "postingDate": "<posting date exactly as shown>"
>     }
>   ]
> }
>
> Rules: capture ALL jobs across ALL pages, not just the first screen. Use null for any
> field that isn't shown — never guess or invent a value. detailUrl must be the real,
> specific link for that one posting. Output must be valid JSON and nothing else.

- [ ] Copy Claude's JSON reply. Paste it into `jobs/scan_<today>/all_jobs.json`.
- [ ] Sanity check by eye: does `totalCaptured` match the number of jobs? Do a couple of
      `detailUrl`s actually open the right posting? For your FIRST run, deliberately use a
      page with only ~10-15 jobs so this is fast to verify.

---

## Phase 4 — Step 2: Rule-filter script (Python)

This reads `all_jobs.json`, drops stale / wrong-campus / blocklisted-title jobs into
`non_fits.json`, and writes the survivors to `new_jobs.json`. No seen-jobs matching in v1.

- [ ] Create `scripts/filter_jobs.py`:
      ```python
      import json, sys
      from datetime import datetime
      from pathlib import Path

      def parse_date(s):
          if not s:
              return None
          for fmt in ("%m/%d/%Y", "%Y-%m-%d", "%Y-%m-%dT%H:%M:%S"):
              try:
                  return datetime.strptime(s[:19], fmt)
              except ValueError:
                  continue
          return None

      def main(scan_folder):
          scan = Path(scan_folder)
          filters = json.loads(Path("config/filters.json").read_text())
          data = json.loads((scan / "all_jobs.json").read_text())

          survivors, rejects = [], []
          now = datetime.now()
          for job in data["jobs"]:
              title = (job.get("title") or "").lower()
              campus = job.get("campus")
              pdate = parse_date(job.get("postingDate"))

              if pdate and (now - pdate).days > filters["maxPostingAgeDays"]:
                  rejects.append({**job, "rejectedBy": "rule:stale",
                                  "detail": f"posted {job.get('postingDate')}"})
              elif campus and campus not in filters["allowedCampuses"]:
                  rejects.append({**job, "rejectedBy": "rule:campus",
                                  "detail": f"campus {campus}"})
              elif any(bad in title for bad in filters["titleBlocklist"]):
                  hit = next(bad for bad in filters["titleBlocklist"] if bad in title)
                  rejects.append({**job, "rejectedBy": "rule:titleblock",
                                  "detail": f"matched '{hit}'"})
              else:
                  survivors.append(job)

          meta = {k: v for k, v in data.items() if k != "jobs"}
          (scan / "new_jobs.json").write_text(json.dumps(
              {**meta, "totalCaptured": len(survivors), "jobs": survivors}, indent=2))
          (scan / "non_fits.json").write_text(json.dumps(
              {"jobs": rejects}, indent=2))
          print(f"{len(survivors)} kept -> new_jobs.json | {len(rejects)} rejected -> non_fits.json")

      if __name__ == "__main__":
          main(sys.argv[1])
      ```
- [ ] Run it (from the `stealth/` folder):
      ```
      uv run python scripts/filter_jobs.py jobs/scan_2026-07-22
      ```
      (use your actual scan-folder name)
- [ ] Verify: open `non_fits.json` and confirm each rejection makes sense (right reason in
      `rejectedBy`). Open `new_jobs.json` and confirm the survivors are the ones you'd
      actually consider. This file is the debugging window into your rules — tune
      `filters.json` and re-run until the split looks right.

---

## Phase 5 — Step 3: Scrape the job descriptions (manual, Claude Chrome)

Now get the full text for only the survivors in `new_jobs.json`. Start with just a few.

- [ ] Open Claude in the Chrome extension and paste this prompt, then paste your
      `new_jobs.json` `jobs` array where indicated:

> I will give you a JSON list of jobs, each with a jobReqId and a detailUrl. For each job,
> open its detailUrl in the browser and read the full job description. Return ONLY one valid
> JSON object — no prose, no code fences — keyed by jobReqId, in exactly this shape:
>
> {
>   "<jobReqId>": {
>     "descriptionText": "<the full job description text>",
>     "requiredSkills": ["<skill>", "..."],
>     "hoursPerWeek": "<or null>",
>     "pay": "<or null>",
>     "requiresCoverLetter": <true, false, or null>
>   }
> }
>
> Rules: actually visit each detailUrl and extract the real description text. Use null when
> something isn't stated — never invent. Output valid JSON and nothing else.
>
> Here is the job list:
> <paste the "jobs" array from new_jobs.json here>

- [ ] Copy Claude's JSON reply into `jobs/scan_<today>/all_job_descriptions.json`.
- [ ] Verify one entry against the live page so you trust the extraction.

---

## Phase 6 — Step 4: Semantic fit-scoring (Ollama, Python)

This is the payoff step. For each survivor, it feeds your profile + the JD to a local model
and gets back a typed score. This uses the structured-output technique from Phase 0.

- [ ] Create `scripts/score_jobs.py`:
      ```python
      import json, sys
      from datetime import datetime
      from pathlib import Path
      from ollama import chat
      from pydantic import BaseModel

      MODEL = "qwen3.5:9b"   # test the plumbing with 9b; switch to "qwen3.5:27b-q4_K_M" for real runs

      class FitScore(BaseModel):
          tier: int              # 1 = direct project/skill match, 2 = STEM academic support, 3 = general/easy
          fitScore: int          # 0-100 = likelihood of selection
          reason: str
          matchedSkills: list[str]
          missingSkills: list[str]

      RUBRIC = (
          "You are scoring how well a candidate fits a job.\n"
          "Tier 1 = the candidate has direct project or skill evidence for this role.\n"
          "Tier 2 = a STEM academic-support role the candidate has the grades for.\n"
          "Tier 3 = a general role that is easy to land.\n"
          "fitScore is 0-100 = honest likelihood of being selected. Do not inflate scores."
      )

      def main(scan_folder):
          scan = Path(scan_folder)
          profile = Path("myProfile.md").read_text(encoding="utf-8")
          jobs = json.loads((scan / "new_jobs.json").read_text())["jobs"]
          jds = json.loads((scan / "all_job_descriptions.json").read_text())

          scored = []
          for job in jobs:
              jid = job["jobReqId"]
              jd = jds.get(jid, {}).get("descriptionText", "")
              if not jd:
                  print(f"  ! no JD for {jid}, skipping")
                  continue
              prompt = (f"{RUBRIC}\n\nCANDIDATE PROFILE:\n{profile}\n\n"
                        f"JOB TITLE: {job['title']}\nJOB DESCRIPTION:\n{jd}")
              resp = chat(
                  model=MODEL,
                  messages=[{"role": "user", "content": prompt}],
                  format=FitScore.model_json_schema(),
                  options={"temperature": 0.2},
                  think=False,
              )
              s = FitScore.model_validate_json(resp.message.content)
              scored.append({"jobReqId": jid, "title": job["title"], **s.model_dump()})
              print(f"  {jid}  tier {s.tier}  fit {s.fitScore}  {job['title']}")

          scored.sort(key=lambda x: x["fitScore"], reverse=True)
          (scan / "filtered_jobs.json").write_text(json.dumps(
              {"scoredOn": datetime.now().isoformat(timespec="seconds"),
               "model": MODEL, "totalShortlisted": len(scored), "jobs": scored}, indent=2))
          print(f"\n{len(scored)} jobs scored -> filtered_jobs.json")

      if __name__ == "__main__":
          main(sys.argv[1])
      ```
- [ ] Run it with the SMALL model first to confirm it works end to end:
      ```
      uv run python scripts/score_jobs.py jobs/scan_2026-07-22
      ```
      The first call is slow (model loads into VRAM); later calls are faster.
- [ ] Open `filtered_jobs.json`. Read the `reason` for the top and bottom job — do the
      scores and reasons make sense against your actual background?
- [ ] Once the flow is solid, change `MODEL` to `"qwen3.5:27b-q4_K_M"` and re-run for the
      real, higher-quality scores. (Make sure that model finished downloading and your KV
      cache env vars from step 1d are set, or it may OOM.)

---

## Definition of done for v1

You're done when, starting from a listing page, you can produce a `filtered_jobs.json` whose
top entries are jobs you'd genuinely want to apply to, having run exactly two scripts and
pasted two Claude Chrome replies. That's the whole loop proven.

## Deliberately NOT in v1 (saved for later versions)

- `seen_jobs.json` dedup across scans (v2)
- Wrapping the scripts in a `typer` CLI with `--limit` / `--stage` / `--dry-run` (v2)
- Reusable JS DOM extractors in `knownSites/` + headless Playwright (v3)
- `bullets.json`, templates, resume/cover-letter generation, PDF rendering (v3)
- `Scorer.md` rubric + `outcomes.json` feedback loop (v4)

Get v1 working and trustworthy first. Every later version just swaps one manual step for an
automated one, or adds a stage on the end — the file contracts stay the same.
