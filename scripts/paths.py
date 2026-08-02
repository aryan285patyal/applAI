"""paths.py — the project's own files, anchored to the repo root instead of the cwd.

The pass scripts used to open "myProfile.md", "config/filters.json", "bullets.json" and friends
as bare relative paths, which silently bound every one of them to whatever directory the
process happened to start in. That is correct for the documented flow (`cd v1` then
`uv run python scripts/...`) and wrong for everything else: a desktop shortcut, a scheduled
task, an IDE run-config, or the GUI launched from another folder.

The failure mode is silent, not loud, which is why this is worth centralizing:
  * extract_bullets.py would WRITE bullets_checking.json next to the launcher while
    gui/app.py::load_bullets_data kept READING the real one from the project root — the run
    reports success and the pending-review list never changes.
  * _find_chunk_text() would return "" instead of the source section, so a regenerate has no
    text to work from and refine's fabricated-number guardrail loses the numbers it is meant
    to allow.

ROOT is derived from this file's own location (scripts/ -> project root), so every consumer
agrees on it no matter how the process was started. gui/app.py::project_root() and
gui/runner.py::_ROOT compute the same thing from gui/; they bootstrap sys.path and so must
keep their own copies.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

CONFIG_DIR = ROOT / "config"
FILTERS = CONFIG_DIR / "filters.json"
CANDIDATE_FACTS = CONFIG_DIR / "candidate_facts.json"

PROFILE = ROOT / "myProfile.md"
BULLETS_CONFIRMED = ROOT / "bullets.json"
BULLETS_CHECKING = ROOT / "bullets_checking.json"

JOBS_DIR = ROOT / "jobs"


def resolve_scan(arg: str | Path) -> Path:
    """Resolve a scan-folder CLI argument to a real directory.

    An absolute path, or a relative one that already resolves against the cwd, is honoured as
    given — so `uv run python scripts/pass_a_extract.py jobs/scan_2026-07-22` from the project
    root behaves exactly as before. Anything else is resolved against ROOT, which makes that
    same command work from any directory.
    """
    p = Path(arg)
    if p.is_absolute() or p.exists():
        return p
    return ROOT / p
