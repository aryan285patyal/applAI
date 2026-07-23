from datetime import datetime
import json
from pathlib import Path
import sys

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
    (scan / "filter_script_passed_jobs.json").write_text(json.dumps(
        {**meta, "totalCaptured": len(survivors), "jobs": survivors}, indent=2))
    (scan / "filter_script_rejected_jobs.json").write_text(json.dumps(
        {"jobs": rejects}, indent=2))
    print(f"{len(survivors)} kept -> filter_script_passed_jobs.json | "
          f"{len(rejects)} rejected -> filter_script_rejected_jobs.json")

if __name__ == "__main__":
    main(sys.argv[1])