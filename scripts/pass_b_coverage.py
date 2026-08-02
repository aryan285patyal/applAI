"""Pass B — evidence-grounded coverage: does the profile actually meet each requirement?

Input:  <scan>/filter_A_passed_jobs.json   (jobs + their extracted requirements)
        myProfile.md                        (the candidate profile)
        config/filters.json                 (minRequiredCoverage threshold)
Output: <scan>/filter_B_passed_jobs.json   (jobs + a per-requirement coverage table)
        <scan>/filter_B_rejected_jobs.json  (jobs below the coverage threshold)

For every requirement from Pass A, the model must return status = met | partial | missing
AND quote the supporting line from the profile (or "none"). Forcing an evidence quote is
what stops a small model from lazily defaulting every job to the same score. We then compute
requiredCoverage = (met + 0.5*partial) / (# required requirements) and, optionally, drop jobs
below `minRequiredCoverage` (default 0.0 = keep everything, just annotate).

Run:  uv run python scripts/pass_b_coverage.py jobs/scan_2026-07-22
"""

from datetime import datetime
import json
import sys

from pydantic import BaseModel

import llm
import paths  # project files resolved from the repo root, not the cwd
from progress import banner, Bar


class Coverage(BaseModel):
    requirement: str   # echo the requirement text
    status: str        # "met" | "partial" | "missing"
    evidence: str      # a short quote from the profile, or "none"


class CoverageReport(BaseModel):
    coverage: list[Coverage]


PROMPT = (
    "You decide how well ONE candidate's profile meets a list of job requirements.\n"
    "For EACH requirement return:\n"
    "- status: 'met' if the profile clearly shows it; 'partial' if related/transferable but "
    "not direct; 'missing' if there is no evidence.\n"
    "- evidence: a SHORT direct quote from the profile that supports 'met'/'partial', or the "
    "word 'none' for 'missing'. Never invent evidence that is not in the profile.\n"
    "Judge honestly — transferable skills count as 'partial', not 'met'. Return JSON only."
)


def coverage_mock(profile: str, requirements: list[dict]) -> CoverageReport:
    """Naive keyword-overlap stand-in for the model."""
    plow = profile.lower()
    out = []
    for r in requirements:
        toks = [w.strip("(),.").lower() for w in r["text"].split() if len(w) > 4]
        hits = sum(1 for w in toks if w in plow)
        status = "met" if hits >= 2 else "partial" if hits == 1 else "missing"
        out.append(Coverage(requirement=r["text"], status=status,
                            evidence="mock-overlap" if hits else "none"))
    return CoverageReport(coverage=out)


def required_coverage(requirements, report):
    """(met + 0.5*partial) / (# required). None if the job has no 'required' items."""
    kind = {r["text"]: r["kind"] for r in requirements}
    req = [c for c in report.coverage if kind.get(c.requirement) == "required"]
    if not req:
        return None
    met = sum(1 for c in req if c.status == "met")
    partial = sum(1 for c in req if c.status == "partial")
    return round((met + 0.5 * partial) / len(req), 2)


def main(scan_folder):
    scan = paths.resolve_scan(scan_folder)
    profile = paths.PROFILE.read_text(encoding="utf-8")
    filters = json.loads(paths.FILTERS.read_text())
    threshold = float(filters.get("minRequiredCoverage", 0.0))
    jobs = json.loads((scan / "filter_A_passed_jobs.json").read_text())["jobs"]

    model = "MOCK" if llm.MOCK else llm.COVERAGE_MODEL
    banner("STEP 5/6 · Pass B — matching profile evidence to requirements", model, len(jobs))
    bar = Bar(len(jobs))

    passed, rejected = [], []
    for job in jobs:
        jid = job["jobReqId"]
        bar.start_item(job["title"])
        reqs = job.get("requirements", [])
        req_lines = "\n".join(f"- {r['text']} [{r['kind']}]" for r in reqs)
        prompt = (f"{PROMPT}\n\nCANDIDATE PROFILE:\n{profile}\n\n"
                  f"JOB TITLE: {job['title']}\nREQUIREMENTS:\n{req_lines}")
        if llm.MOCK:
            report = coverage_mock(profile, reqs)
        else:
            report = llm.structured_validated(llm.COVERAGE_MODEL, prompt, CoverageReport,
                                              num_predict=1536)

        cov = required_coverage(reqs, report)
        record = {**job,
                  "coverage": [c.model_dump() for c in report.coverage],
                  "requiredCoverage": cov}
        met = sum(1 for c in report.coverage if c.status == "met")
        partial = sum(1 for c in report.coverage if c.status == "partial")

        if cov is None or cov >= threshold:
            passed.append(record)
            bar.finish_item(f"cov={cov} · met {met} / partial {partial} · PASS")
        else:
            rejected.append({**record, "rejectedBy": "passB:low_coverage",
                             "detail": f"requiredCoverage {cov} < {threshold}"})
            bar.finish_item(f"cov={cov} < {threshold} · DROPPED")

    (scan / "filter_B_passed_jobs.json").write_text(json.dumps(
        {"stage": "passB_coverage", "model": model,
         "generatedOn": datetime.now().isoformat(timespec="seconds"),
         "minRequiredCoverage": threshold,
         "totalIn": len(jobs), "totalPassed": len(passed),
         "jobs": passed}, indent=2))
    (scan / "filter_B_rejected_jobs.json").write_text(json.dumps(
        {"stage": "passB_coverage", "jobs": rejected}, indent=2))
    print(f"\nPass B: {len(passed)} passed -> filter_B_passed_jobs.json | "
          f"{len(rejected)} rejected -> filter_B_rejected_jobs.json")


if __name__ == "__main__":
    main(sys.argv[1])
