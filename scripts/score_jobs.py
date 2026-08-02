"""Pass C — final tier + fit scoring, grounded in the Pass B coverage table.

Input:  <scan>/filter_B_passed_jobs.json   (jobs + descriptionText + requirements + coverage)
        myProfile.md
Output: <scan>/filtered_jobs.json          (final shortlist, sorted by fitScore)

This now scores FROM the coverage table produced in Pass B instead of re-reading the raw JD
cold, so the score is a function of visible met/partial/missing evidence rather than the
model's prior. Falls back to the raw JD if a job somehow has no coverage attached.

Run:  uv run python scripts/score_jobs.py jobs/scan_2026-07-22
"""

from datetime import datetime
import json
import sys

from pydantic import BaseModel

import llm
import paths  # project files resolved from the repo root, not the cwd
from progress import banner, Bar


class FitScore(BaseModel):
    tier: int              # 1 = direct project/skill match, 2 = STEM academic support, 3 = general/easy
    fitScore: int          # 0-100 = likelihood of selection
    reason: str
    matchedSkills: list[str]
    missingSkills: list[str]


RUBRIC = (
    "You are scoring how well a candidate fits a job, using the requirement-coverage table "
    "already computed for you.\n"
    "Tier 1 = the candidate has direct project or skill evidence for this role.\n"
    "Tier 2 = a STEM academic-support role the candidate has the grades for.\n"
    "Tier 3 = a general role that is easy to land.\n"
    "fitScore is 0-100 = honest likelihood of being SELECTED. Weigh both how well the "
    "candidate covers the REQUIRED items and how competitive/desirable the role is (easy, "
    "low-barrier, high-availability roles are easier to actually land). Do not inflate.\n"
    "Keep 'reason' to at most 40 words. At most 6 matchedSkills and 6 missingSkills."
)


def coverage_block(job):
    lines = []
    for c in job.get("coverage", []):
        ev = f' — "{c["evidence"]}"' if c.get("evidence") and c["evidence"] != "none" else ""
        lines.append(f'  [{c["status"]}] {c["requirement"]}{ev}')
    body = "\n".join(lines) if lines else "  (no coverage table available)"
    return f"REQUIREMENT COVERAGE (from prior analysis):\n{body}\nrequiredCoverage: {job.get('requiredCoverage')}"


def score_mock(job):
    cov = job.get("requiredCoverage")
    base = 0.35 if cov is None else cov
    matched = [c["requirement"] for c in job.get("coverage", []) if c["status"] == "met"][:6]
    missing = [c["requirement"] for c in job.get("coverage", []) if c["status"] == "missing"][:6]
    return FitScore(tier=3, fitScore=int(round(base * 80)),
                    reason="mock score derived from requiredCoverage",
                    matchedSkills=matched, missingSkills=missing)


def main(scan_folder):
    scan = paths.resolve_scan(scan_folder)
    profile = paths.PROFILE.read_text(encoding="utf-8")
    jobs = json.loads((scan / "filter_B_passed_jobs.json").read_text())["jobs"]

    model = "MOCK" if llm.MOCK else llm.SCORE_MODEL
    banner("STEP 6/6 · Pass C — scoring tier + fit from the coverage table", model, len(jobs))
    bar = Bar(len(jobs))

    scored, unscored = [], []
    for job in jobs:
        jid = job["jobReqId"]
        bar.start_item(job["title"])
        jd = job.get("descriptionText", "")
        prompt = (f"{RUBRIC}\n\nCANDIDATE PROFILE:\n{profile}\n\n"
                  f"JOB TITLE: {job['title']}\nJOB DESCRIPTION:\n{jd}\n\n{coverage_block(job)}")
        try:
            s = score_mock(job) if llm.MOCK else llm.structured_validated(
                llm.SCORE_MODEL, prompt, FitScore, num_predict=1024)
        except Exception as e:
            unscored.append({"jobReqId": jid, "title": job["title"], "reason": f"scoring failed: {e}"})
            bar.finish_item(f"FAILED · {str(e)[:24]}")
            continue
        scored.append({"jobReqId": jid, "title": job["title"],
                       "requiredCoverage": job.get("requiredCoverage"), **s.model_dump()})
        bar.finish_item(f"tier {s.tier} · fit {s.fitScore} · cov {job.get('requiredCoverage')}")

    scored.sort(key=lambda x: x["fitScore"], reverse=True)
    (scan / "filtered_jobs.json").write_text(json.dumps(
        {"scoredOn": datetime.now().isoformat(timespec="seconds"),
         "model": model, "totalShortlisted": len(scored),
         "totalUnscored": len(unscored), "jobs": scored, "unscored": unscored}, indent=2))
    print(f"\n{len(scored)} jobs scored, {len(unscored)} unscored -> filtered_jobs.json")


if __name__ == "__main__":
    main(sys.argv[1])
