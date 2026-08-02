"""Pass A — extract & classify the requirements of each job, then apply hard gates.

Input:  <scan>/filter_script_passed_jobs.json   (survivors of the rule filter)
        <scan>/all_job_descriptions.json        (the scraped JD text)
        config/candidate_facts.json             (deterministic gate facts)
Output: <scan>/filter_A_passed_jobs.json        (jobs + their extracted requirements)
        <scan>/filter_A_rejected_jobs.json       (jobs dropped by a hard gate / no JD)

What it does:
  1. For each job, ask the local model to list every requirement in the JD and tag each
     one:  kind = required | preferred,  gate = hard | soft.
  2. Deterministically FAIL a job only when a REQUIRED + HARD gate is one the candidate
     definitively cannot meet (from candidate_facts.json). Unknown facts are never a
     reason to drop — they're flagged for manual review instead.

Run:  uv run python scripts/pass_a_extract.py jobs/scan_2026-07-22
"""

from datetime import datetime
import json
import sys

from pydantic import BaseModel

import llm  # scripts/llm.py
import paths  # project files resolved from the repo root, not the cwd
from progress import banner, Bar


class Requirement(BaseModel):
    text: str          # the requirement, in a few words
    kind: str          # "required" or "preferred"
    gate: str          # "hard" (objective have/don't-have) or "soft" (skill/experience)


class ExtractedRequirements(BaseModel):
    requirements: list[Requirement]


PROMPT = (
    "You are analyzing ONE job description. List every distinct requirement or "
    "qualification it states. For each requirement set two labels:\n"
    "- kind: 'required' if the posting treats it as needed/must-have; 'preferred' if it is "
    "a plus / nice-to-have / preferred / 'a plus'.\n"
    "- gate: 'hard' if it is an objective yes/no credential the applicant either has or does "
    "not (valid driver's license, work authorization, Federal Work-Study eligibility, a "
    "certification that must be held BEFORE hire, a required degree). 'soft' for any skill, "
    "experience, or trait that can be partially met or learned.\n"
    "IMPORTANT: if a certification/skill is 'obtained after hire' or 'will train', it is NOT "
    "a hard gate -> mark gate='soft'.\n"
    "Return JSON only."
)


def extract_mock(jd: dict) -> ExtractedRequirements:
    """Deterministic stand-in for the model, built from the JD's own requiredSkills."""
    reqs = []
    for s in jd.get("requiredSkills", []) or []:
        low = s.lower()
        kind = "preferred" if ("a plus" in low or "preferred" in low) else "required"
        after_hire = "after hire" in low or "will train" in low
        hard = (not after_hire) and any(
            k in low for k in ("license", "work-study", "work study", "authorization", "degree")
        )
        reqs.append(Requirement(text=s, kind=kind, gate="hard" if hard else "soft"))
    return ExtractedRequirements(requirements=reqs)


def gate_check(requirements, facts):
    """Return (passed, flags). Only fail on a KNOWN, definitive hard-gate miss."""
    flags = []
    for r in requirements:
        if r.kind != "required" or r.gate != "hard":
            continue
        t = r.text.lower()
        if "driver" in t or "license" in t:
            lic = facts.get("drivers_license", "unknown")
            if lic == "none":
                return False, [f"hard gate: needs a driver's license ('{r.text}')"]
            if lic == "unknown":
                flags.append(f"unverified gate: driver's license required ('{r.text}')")
        elif "work-study" in t or "work study" in t:
            if not facts.get("federal_work_study_eligible", False):
                return False, [f"hard gate: requires Federal Work-Study eligibility ('{r.text}')"]
        else:
            flags.append(f"manual-check hard gate: '{r.text}'")
    return True, flags


def main(scan_folder):
    scan = paths.resolve_scan(scan_folder)
    facts = json.loads(paths.CANDIDATE_FACTS.read_text())
    jobs = json.loads((scan / "filter_script_passed_jobs.json").read_text())["jobs"]
    jds = json.loads((scan / "all_job_descriptions.json").read_text())

    model = "MOCK" if llm.MOCK else llm.EXTRACT_MODEL
    banner("STEP 4/6 · Pass A — extracting & classifying JD requirements", model, len(jobs))
    bar = Bar(len(jobs))

    passed, rejected = [], []
    for job in jobs:
        jid = job["jobReqId"]
        bar.start_item(job["title"])
        jd = jds.get(jid, {})
        text = jd.get("descriptionText", "")
        if not text:
            rejected.append({**job, "rejectedBy": "passA:no_jd", "detail": "no job description"})
            bar.finish_item("no JD · DROPPED")
            continue

        prompt = (f"{PROMPT}\n\nJOB TITLE: {job['title']}\nJOB DESCRIPTION:\n{text}\n"
                  f"KNOWN REQUIRED SKILLS: {jd.get('requiredSkills')}")
        if llm.MOCK:
            extracted = extract_mock(jd)
        else:
            extracted = llm.structured_validated(llm.EXTRACT_MODEL, prompt, ExtractedRequirements)

        reqs = extracted.requirements
        ok, flags = gate_check(reqs, facts)
        record = {**job,
                  "descriptionText": text,
                  "requirements": [r.model_dump() for r in reqs],
                  "gateFlags": flags}
        if ok:
            passed.append(record)
            n_req = sum(1 for r in reqs if r.kind == "required")
            bar.finish_item(f"{len(reqs)} reqs / {n_req} required / {len(flags)} flags · PASS")
        else:
            rejected.append({**job, "rejectedBy": "passA:hard_gate", "detail": flags[0],
                             "requirements": [r.model_dump() for r in reqs]})
            bar.finish_item(f"DROPPED · {flags[0]}")

    (scan / "filter_A_passed_jobs.json").write_text(json.dumps(
        {"stage": "passA_extract", "model": model,
         "generatedOn": datetime.now().isoformat(timespec="seconds"),
         "totalIn": len(jobs), "totalPassed": len(passed),
         "jobs": passed}, indent=2))
    (scan / "filter_A_rejected_jobs.json").write_text(json.dumps(
        {"stage": "passA_extract", "jobs": rejected}, indent=2))
    print(f"\nPass A: {len(passed)} passed -> filter_A_passed_jobs.json | "
          f"{len(rejected)} rejected -> filter_A_rejected_jobs.json")


if __name__ == "__main__":
    main(sys.argv[1])
