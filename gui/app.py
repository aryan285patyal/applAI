"""applAI terminal GUI (Textual).

Left: a VS-Code-explorer-style task selector (1/8 width, full height, 8 equal bordered cells,
arrow-key + mouse selection). Right (7/8): a per-task view. The "Model" task shows a full
three-section view; the other tasks show a placeholder for now.

Everything about sizing and color comes from gui_env.py — this file only wires it together.
Sizes are proportional (fr fractions) and, where cells must be identical, equalized to whole
rows/cols at runtime and recomputed on resize.

Run:  uv run python gui/app.py      (or:  python gui/app.py)
Keys: ↑/↓ move selection · click a cell to select it · q quits.
"""

from collections import Counter
import re
from datetime import datetime
import json
from pathlib import Path

from rich import box
from rich.table import Table as RichTable

from textual.app import App, ComposeResult
from textual import work
from textual.containers import Horizontal, Vertical, Container, VerticalScroll
from textual.message import Message
from textual.reactive import reactive
from textual.screen import ModalScreen
from textual.widgets import (
    Static, ContentSwitcher, DirectoryTree, Input, Button, Collapsible, DataTable,
)

try:                       # works whether run as `python gui/app.py` or `python -m gui.app`
    import gui_env as env
    import runner
except ModuleNotFoundError:
    from gui import gui_env as env
    from gui import runner


def equal_slots(total: int, n: int, gap: int, minimum: int) -> int:
    """Size of one of `n` identical slots that share `total`, separated/edged by `gap`."""
    return max((total - gap * (n + 1)) // n, minimum)


def distribute_gaps(total: int, ngaps: int) -> list[int]:
    """Split `total` rows into `ngaps` near-equal gaps, spreading the remainder evenly so
    every gap is within 1 of the others (edges included)."""
    if ngaps <= 0:
        return []
    base = total // ngaps
    rem = total - base * ngaps
    return [base + ((i + 1) * rem) // ngaps - (i * rem) // ngaps for i in range(ngaps)]


def build_css() -> str:
    """Assemble the whole stylesheet from gui_env values (so every knob is in one file)."""
    return f"""
    Screen {{
        background: {env.APP_BG};
        layout: horizontal;
    }}

    /* ── left task selector ─────────────────────────────────────────────── */
    #sidebar {{
        width: {env.SIDEBAR_FR}fr;
        height: 100%;
        background: {env.SIDEBAR_BG};
        border-right: {env.SIDEBAR_BORDER_STYLE} {env.SIDEBAR_BORDER};
    }}
    TaskCell {{
        width: 100%;
        padding: {env.CELL_PAD};
        content-align: center middle;
        text-align: center;
        color: {env.CELL_TEXT};
        background: {env.CELL_BG};
        border: {env.CELL_BORDER_STYLE} {env.CELL_BORDER};
    }}
    TaskCell:hover {{ text-style: bold; }}
    TaskCell.-selected {{ color: {env.SELECTED_TEXT}; background: {env.SELECTED_BG}; text-style: bold; }}
    TaskCell.runall {{ color: {env.RUNALL_TEXT}; background: {env.RUNALL_BG}; text-style: bold; }}
    TaskCell.runall.-selected {{ color: {env.RUNALL_SEL_TEXT}; background: {env.RUNALL_SEL_BG}; }}

    /* ── right pane ─────────────────────────────────────────────────────── */
    #main {{
        width: {env.MAIN_FR}fr;
        height: 100%;
        background: {env.MAIN_BG};
        color: {env.MAIN_TEXT};
        border: {env.MAIN_BORDER_STYLE} {env.MAIN_BORDER};
    }}
    #main-switcher {{ width: 100%; height: 100%; }}
    #view-generic {{
        width: 100%; height: 100%;
        padding: {env.MAIN_PAD_Y} {env.MAIN_PAD_X};
        content-align: center middle; text-align: center;
        color: {env.MAIN_TEXT};
    }}

    /* ── model view: whole page scrolls; 3 evenly-divided bordered sections ── */
    ModelView {{
        width: 100%; height: 100%;
        padding: {env.MODEL_SECTION_GAP} {env.MODEL_OUTER_PAD_X} 0 {env.MODEL_OUTER_PAD_X};
        scrollbar-size-vertical: 1;
        scrollbar-background: {env.MODEL_SECTION_BG};
        scrollbar-color: {env.MODEL_SECTION_BORDER};
        scrollbar-color-hover: {env.MODEL_TITLE_COLOR};
        scrollbar-color-active: {env.MODEL_TITLE_COLOR};
    }}
    .model-section {{
        width: 100%;
        margin-bottom: {env.MODEL_SECTION_GAP};
        background: {env.MODEL_SECTION_BG};
        border: {env.MODEL_SECTION_BORDER_STYLE} {env.MODEL_SECTION_BORDER};
        border-title-color: {env.MODEL_TITLE_COLOR};
        border-title-align: center;
    }}                                             /* section heights set evenly at runtime */
    .section-placeholder {{
        width: 100%; height: 100%;
        content-align: center middle; text-align: center;
        color: {env.MODEL_PLACEHOLDER_TEXT};
    }}

    /* ── section 3: locked header row + field grid (no inner scroll) ─────── */
    #assign-header {{ width: 100%; height: auto; }}
    #assign-row {{ width: 100%; height: 1fr; }}
    AssignColumn {{ height: 100%; }}               /* width set at runtime for identical columns */
    AssignCell {{
        width: 100%;                               /* height set at runtime for identical cells  */
        margin-bottom: {env.ASSIGN_ROW_GAP};
        padding: {env.ASSIGN_PAD};
        content-align: center middle;
        text-align: center;
        background: {env.ASSIGN_FIELD_BG};
        color: {env.ASSIGN_FIELD_TEXT};
        border: {env.ASSIGN_BORDER_STYLE} {env.ASSIGN_CELL_BORDER};
    }}
    AssignCell.chosen {{ color: {env.ASSIGN_CHOSEN_TEXT}; text-style: bold; }}

    HeaderCell {{
        layout: horizontal;
        background: {env.ASSIGN_HEADER_BG};
        border: {env.ASSIGN_BORDER_STYLE} {env.ASSIGN_CELL_BORDER};
    }}
    .header-title {{
        width: {env.ASSIGN_TITLE_FR}fr; height: 100%;
        content-align: center middle; text-align: center;
        color: {env.ASSIGN_HEADER_TEXT}; text-style: bold;
    }}
    DButton {{
        width: {env.ASSIGN_DBTN_FR}fr; height: 100%;
        content-align: center middle; text-align: center;
        background: {env.ASSIGN_DBTN_BG}; color: {env.ASSIGN_DBTN_TEXT}; text-style: bold;
    }}
    DButton:hover {{ background: {env.ASSIGN_DBTN_BG_HOVER}; color: {env.ASSIGN_DBTN_TEXT_HOVER}; }}

    /* ── file-browser modal: dim scrim + a box centered over the model view ── */
    FileBrowserModal {{ background: {env.FB_SCRIM_COLOR} {env.FB_SCRIM_OPACITY}; }}
    #fb-scrim {{ width: 100%; height: 100%; }}
    #fb-left-spacer {{ width: {env.SIDEBAR_FR}fr; height: 100%; }}
    #fb-center {{ width: {env.MAIN_FR}fr; height: 100%; align: center middle; }}
    #fb-dialog {{
        width: {env.FB_WIDTH_PCT}%;
        height: {env.FB_HEIGHT_PCT}%;
        background: {env.FB_DIALOG_BG};
        border: {env.FB_BORDER_STYLE} {env.FB_BORDER};
        border-title-color: {env.FB_TITLE_COLOR};
        border-title-align: center;
        padding: {env.FB_PAD};
    }}
    #fb-pathbar {{ height: auto; width: 100%; }}
    #fb-path {{ width: 1fr; background: {env.FB_INPUT_BG}; color: {env.FB_INPUT_TEXT}; }}
    #fb-ok {{ width: auto; min-width: 8; margin-left: 1; background: {env.FB_OK_BG}; color: {env.FB_OK_TEXT}; }}
    #fb-tree {{
        height: 1fr; width: 100%;
        margin: 1 0;
        background: {env.FB_TREE_BG};
        color: {env.FB_TREE_TEXT};
        border: {env.FB_TREE_BORDER_STYLE} {env.FB_TREE_BORDER};
    }}
    #fb-name {{ width: 100%; background: {env.FB_NAME_BG}; color: {env.FB_NAME_TEXT}; margin-bottom: 1; }}
    #fb-actions {{ height: auto; width: 100%; align-horizontal: center; }}
    #fb-select {{ min-width: 14; margin: 0 1; background: {env.FB_SELECT_BG}; color: {env.FB_SELECT_TEXT}; }}
    #fb-cancel {{ min-width: 14; margin: 0 1; background: {env.FB_CANCEL_BG}; color: {env.FB_CANCEL_TEXT}; }}

    /* ── Pass A / Pass B views (scrolling stack of bordered sections) ───── */
    PassAView, PassBView, ScoreView, FiltersView, ProfileView, UsageView {{
        width: 100%; height: 100%;
        padding: {env.PASSA_SECTION_GAP} {env.PASSA_OUTER_PAD_X} 0 {env.PASSA_OUTER_PAD_X};
        scrollbar-size-vertical: 1;
        scrollbar-background: {env.PASSA_SECTION_BG};
        scrollbar-color: {env.PASSA_SECTION_BORDER};
        scrollbar-color-hover: {env.PASSA_TITLE_COLOR};
        scrollbar-color-active: {env.PASSA_TITLE_COLOR};
    }}
    .passa-section {{
        width: 100%; height: auto;
        margin-bottom: {env.PASSA_SECTION_GAP};
        padding: 1;
        background: {env.PASSA_SECTION_BG};
        border: {env.PASSA_SECTION_BORDER_STYLE} {env.PASSA_SECTION_BORDER};
        border-title-color: {env.PASSA_TITLE_COLOR};
        border-title-align: center;
    }}

    #pa-config-row, #pb-config-row, #sc-config-row {{ width: 100%; height: auto; }}
    .pa-chip {{ width: 1fr; height: auto; margin-right: 1; }}
    .pa-chip-label {{ color: {env.PASSA_CHIP_LABEL}; }}
    .pa-chip > AssignCell {{ height: 3; }}     /* editable cell — same widget as the model grid */
    #pa-status, #pb-status, #sc-status, #bl-status {{ width: auto; min-width: 11; content-align: center middle; text-align: center; text-style: bold; }}

    .pa-head {{ width: 100%; height: 1; }}
    .pa-head-label {{ width: 1fr; color: {env.MAIN_TEXT}; }}
    .pa-head-count {{ width: auto; text-align: right; text-style: bold; }}
    #pa-bar, #pb-bar, #sc-bar, #bl-bar {{ width: 100%; height: {env.PASSA_BAR_HEIGHT}; background: {env.PASSA_BAR_TRACK}; margin: 1 0; }}
    #pa-bar-fill, #pb-bar-fill, #sc-bar-fill, #bl-bar-fill {{ height: 100%; width: 0%; background: {env.PASSA_BAR_FILL}; }}
    #pa-cards, #pb-cards, #sc-cards, #bl-cards {{ width: 100%; height: auto; margin-bottom: 1; }}
    .pa-card {{ width: 1fr; height: auto; margin-right: 1; padding: 0 1; background: {env.PASSA_CARD_BG}; }}
    .pa-card-label {{ color: {env.PASSA_CARD_LABEL}; }}
    .pa-card-value {{ text-style: bold; color: {env.PASSA_METRIC_COLOR}; }}
    .pa-card-value.pa-in {{ color: {env.PASSA_IN_COLOR}; }}
    .pa-card-value.pa-out {{ color: {env.PASSA_OUT_COLOR}; }}
    .pa-subtle {{ color: {env.PASSA_CHIP_LABEL}; }}
    #pa-inout, #pb-inout, #sc-inout, #bl-inout {{ width: 100%; height: {env.PASSA_INOUT_HEIGHT}; }}
    #pa-inout-in, #pb-inout-in, #sc-inout-in, #bl-inout-in {{ background: {env.PASSA_IN_BG}; color: {env.PASSA_INOUT_TEXT}; content-align: center middle; text-align: center; }}
    #pa-inout-out, #pb-inout-out, #sc-inout-out, #bl-inout-out {{ background: {env.PASSA_OUT_BG}; color: {env.PASSA_INOUT_TEXT}; content-align: center middle; text-align: center; }}

    #pa-run-head, #pb-run-head, #sc-run-head, #bl-run-head {{ width: 100%; height: auto; }}
    #pa-run-btn, #pb-run-btn, #sc-run-btn, #bl-run-btn {{ min-width: 18; margin-right: 2; background: {env.PASSA_RUN_BTN_BG}; color: {env.PASSA_RUN_BTN_TEXT}; }}
    #pa-run-status, #pb-run-status, #sc-run-status, #bl-run-status {{ width: 1fr; content-align: left middle; color: {env.MAIN_TEXT}; }}
    .pa-mono {{ width: 100%; height: auto; background: {env.PASSA_RUN_MONO_BG}; color: {env.PASSA_RUN_MONO_TEXT}; padding: 0 1; margin-bottom: 1; }}
    .run-scroll {{
        width: 100%; height: {env.RUN_PANEL_HEIGHT};
        overflow-x: hidden;
        scrollbar-size-vertical: 1;
        scrollbar-background: {env.PASSA_SECTION_BG};
        scrollbar-color: {env.PASSA_SECTION_BORDER};
        scrollbar-color-hover: {env.PASSA_TITLE_COLOR};
        scrollbar-color-active: {env.PASSA_TITLE_COLOR};
    }}

    #pf-scroll {{
        width: 100%; height: {env.PROFILE_VIEW_HEIGHT};
        overflow-x: hidden; scrollbar-size-vertical: 1;
        scrollbar-background: {env.PASSA_SECTION_BG};
        scrollbar-color: {env.PASSA_SECTION_BORDER};
        scrollbar-color-hover: {env.PASSA_TITLE_COLOR};
    }}
    #pf-prompt-scroll {{
        width: 100%; height: {env.PROFILE_JSON_PROMPT_HEIGHT};
        overflow-x: hidden; scrollbar-size-vertical: 1;
        scrollbar-background: {env.PASSA_SECTION_BG};
        scrollbar-color: {env.PASSA_SECTION_BORDER};
        scrollbar-color-hover: {env.PASSA_TITLE_COLOR};
    }}
    #pf-json-row {{ width: 100%; height: auto; margin-bottom: 1; }}
    #pf-stats {{ width: 100%; height: auto; margin-bottom: 1; }}
    #pf-rag-body, #pf-skills-body {{ width: 100%; height: auto; color: {env.USAGE_TEXT_COLOR}; }}
    UsageView Static {{ width: 100%; height: auto; color: {env.USAGE_TEXT_COLOR}; }}

    .fl-actions {{ width: 100%; height: auto; align-horizontal: right; margin-top: 1; }}
    .fl-btn {{ min-width: 18; margin-left: 1; background: {env.FILTERS_BTN_BG}; color: {env.FILTERS_BTN_TEXT}; }}
    .fl-add {{ min-width: 18; margin-left: 1; background: {env.FILTERS_ADD_BG}; color: {env.FILTERS_ADD_TEXT}; }}
    #fl-funnel-body, #fl-a-body, #fl-b-body, #fl-s-body {{ width: 100%; height: auto; }}

    .pa-table {{
        width: 100%; height: auto;   /* full table; the page scrolls */
        border: round {env.PASSA_TABLE_BORDER};
        background: {env.PASSA_TABLE_BG}; color: {env.PASSA_TABLE_TEXT};
    }}
    .pa-table > .datatable--header {{ background: {env.PASSA_TABLE_HEADER_BG}; color: {env.PASSA_TABLE_HEADER_TEXT}; text-style: bold; }}
    .pa-table > .datatable--odd-row {{ background: {env.PASSA_TABLE_ROW_ODD}; }}
    .pa-table > .datatable--even-row {{ background: {env.PASSA_TABLE_ROW_EVEN}; }}
    .pa-table > .datatable--cursor {{ background: {env.PASSA_TABLE_CURSOR_BG}; color: {env.PASSA_TABLE_CURSOR_TEXT}; }}

    /* ── bullet review rows (MyProfile tab) ──────────────────────────────── */
    #bl-pending-list {{ width: 100%; height: {env.BULLET_LIST_HEIGHT}; overflow-x: hidden; scrollbar-size-vertical: 1; }}
    .bullet-row {{ width: 100%; height: auto; margin-bottom: 1; padding: 1; background: {env.BULLET_ROW_BG}; border: round {env.BULLET_ROW_BORDER}; }}
    .bullet-text {{ width: 1fr; color: {env.BULLET_TEXT_COLOR}; }}
    .bullet-btn {{ width: {env.BULLET_BTN_WIDTH}; min-width: {env.BULLET_BTN_WIDTH}; height: 3; margin-left: 1; text-style: bold; color: {env.BULLET_BTN_TEXT}; }}
    .bullet-tick {{ background: {env.BULLET_TICK_BG}; }}
    .bullet-redo {{ background: {env.BULLET_REDO_BG}; }}
    .bullet-cross {{ background: {env.BULLET_CROSS_BG}; }}
    .bullet-edit-panel {{ width: 100%; height: auto; margin-top: 1; padding: 1; background: {env.BULLET_EDIT_BG}; border: round {env.BULLET_EDIT_BORDER}; }}
    .bullet-edit-actions {{ width: 100%; height: auto; margin-top: 1; }}
    .bullet-edit-btn {{ min-width: 16; margin-right: 1; }}
    """


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────
def project_root() -> Path:
    return Path(__file__).resolve().parent.parent


def browser_root() -> str:
    """The default folder the tree opens on (FILE_BROWSER_ROOT, resolved from project root)."""
    root = project_root() / env.FILE_BROWSER_ROOT
    return str(root if root.exists() else project_root())


def default_scan_dir() -> Path:
    """The scan folder the defaults point at: today's jobs/scan_<date> if it exists,
    otherwise the most recent existing scan (so the D button targets real data)."""
    base = project_root() / env.FILE_BROWSER_ROOT
    today = base / datetime.now().strftime(env.SCAN_DIR_FMT)
    if today.exists():
        return today
    scans = sorted(base.glob("scan_*")) if base.exists() else []
    return scans[-1] if scans else today


def col_label(key: str) -> str:
    for k, label in env.ASSIGN_COLS:
        if k == key:
            return label
    return key


def ruled_table(cols, col_colors, grid_color, header_color, title) -> RichTable:
    """A Rich table with ruled lines so every cell border is visible."""
    t = RichTable(box=box.SQUARE, show_lines=True, expand=True, pad_edge=False,
                  border_style=grid_color, title=title,
                  title_style=f"bold {header_color}",
                  header_style=f"bold {header_color}")
    for name, color in zip(cols, col_colors):
        t.add_column(name, style=color, overflow="fold")
    return t


def latest_scan_dir() -> Path:
    """The most recent jobs/scan_* folder (falls back to the jobs root)."""
    base = project_root() / env.FILE_BROWSER_ROOT
    scans = sorted(base.glob("scan_*")) if base.exists() else []
    return scans[-1] if scans else base


def load_passa_data() -> dict:
    """Read the Pass A inputs/outputs from the latest scan folder for the view. Everything is
    optional — missing files just mean empty tables / idle status."""
    scan = latest_scan_dir()

    def read(name: str) -> dict:
        p = scan / name
        if not p.exists():
            return {}
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return {}

    to_scan = read("filter_script_passed_jobs.json").get("jobs", [])
    passed = read("filter_A_passed_jobs.json").get("jobs", [])
    rejected = read("filter_A_rejected_jobs.json").get("jobs", [])

    dropped, flagged = Counter(), Counter()
    for j in rejected:
        rb, detail = j.get("rejectedBy", ""), (j.get("detail", "") or "").lower()
        if "no_jd" in rb or "no job description" in detail:
            dropped["missing JD"] += 1
        elif "driver" in detail or "license" in detail:
            dropped["driver's license"] += 1
        elif "work-study" in detail or "work study" in detail:
            dropped["federal work-study"] += 1
        else:
            dropped["other hard gate"] += 1
    for j in passed:
        for f in j.get("gateFlags", []):
            fl = f.lower()
            if "driver" in fl or "license" in fl:
                flagged["driver's license"] += 1
            elif "work-study" in fl or "work study" in fl:
                flagged["federal work-study"] += 1
            else:
                flagged["manual check"] += 1

    gates: dict[str, list[int]] = {}
    for k, v in dropped.items():
        gates.setdefault(k, [0, 0])[0] = v
    for k, v in flagged.items():
        gates.setdefault(k, [0, 0])[1] = v

    return {"scan": scan.name, "to_scan": to_scan, "passed": passed,
            "rejected": rejected, "gates": gates}


def load_passb_data() -> dict:
    """Read the Pass B inputs/outputs (evidence coverage) from the latest scan folder."""
    scan = latest_scan_dir()

    def read(name: str) -> dict:
        p = scan / name
        if not p.exists():
            return {}
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return {}

    to_scan = read("filter_A_passed_jobs.json").get("jobs", [])
    passed = read("filter_B_passed_jobs.json").get("jobs", [])
    rejected = read("filter_B_rejected_jobs.json").get("jobs", [])

    status = Counter()          # met / partial / missing across every requirement
    covs: list[float] = []
    for j in passed + rejected:
        for c in j.get("coverage", []):
            status[c.get("status", "missing")] += 1
        cov = j.get("requiredCoverage")
        if isinstance(cov, (int, float)):
            covs.append(float(cov))

    hist = []
    for lo, hi in env.PASSB_HIST_BUCKETS:
        hist.append((f"{int(lo*100)}-{min(int(hi*100),100)}%",
                     sum(1 for c in covs if lo <= c < hi)))

    return {"scan": scan.name, "to_scan": to_scan, "passed": passed, "rejected": rejected,
            "status": status, "covs": covs, "hist": hist,
            "avg_cov": (sum(covs) / len(covs)) if covs else None}


def load_profile_data() -> dict:
    """Read myProfile.md plus every signal we can use to rate each skill's relevance.
    Read-only — nothing here writes the profile."""
    root = project_root()
    p = root / "myProfile.md"
    text = p.read_text(encoding="utf-8") if p.exists() else ""

    sections = [ln.strip("# ").strip() for ln in text.splitlines() if ln.startswith("## ")]
    gaps = text.count("[NEEDS INPUT]")
    confirmed = text.count("[CONFIRMED]")

    # ── skills: parse the "Technical Skills" block into individual skill tokens ──
    skills: list[str] = []
    in_block = False
    for ln in text.splitlines():
        if ln.startswith("## "):
            in_block = "technical skills" in ln.lower()
            continue
        if in_block and ln.strip().startswith("-"):
            body = ln.strip().lstrip("- ").strip()
            if ":" in body:
                body = body.split(":", 1)[1]
            body = re.sub(r"\([^)]*\)", "", body)      # drop parentheticals BEFORE splitting,
            body = re.sub(r"\[[^\]]*\]", "", body)      # so commas inside them don't fragment
            for tok in re.split(r"[,;]", body):
                tok = tok.strip(" .·()")
                if "(" in tok or ")" in tok:            # leftover from an unbalanced pair
                    tok = tok.replace("(", "").replace(")", "").strip()
                if 2 <= len(tok) <= 34 and not tok.lower().startswith("your strongest"):
                    skills.append(tok)
    seen, uniq = set(), []
    for s in skills:
        k = s.lower()
        if k not in seen:
            seen.add(k)
            uniq.append(s)
    skills = uniq[:env.PROFILE_SKILL_MAX]

    # ── proof: which project / section mentions the skill ──
    proj_blocks = []
    cur_name, cur_txt = None, []
    for ln in text.splitlines():
        if ln.startswith("### "):
            if cur_name:
                proj_blocks.append((cur_name, "\n".join(cur_txt)))
            cur_name = ln[4:].split("[")[0].strip()
            cur_txt = []
        elif cur_name:
            cur_txt.append(ln)
    if cur_name:
        proj_blocks.append((cur_name, "\n".join(cur_txt)))

    # ── relevance: how often the skill shows up in scan results ──
    scan = latest_scan_dir()

    def read(name: str) -> dict:
        f = scan / name
        try:
            return json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            return {}

    scored = read("filtered_jobs.json").get("jobs", [])
    b_jobs = read("filter_B_passed_jobs.json").get("jobs", [])
    a_jobs = read("filter_A_passed_jobs.json").get("jobs", [])

    rows = []
    for sk in skills:
        low = sk.lower()
        proof = next((n for n, body in proj_blocks if low in body.lower()), "")
        if not proof:
            proof = "listed in skills"
        matched = sum(1 for j in scored
                      for m in (j.get("matchedSkills") or []) if low in str(m).lower())
        covered = sum(1 for j in b_jobs for c in j.get("coverage", [])
                      if c.get("status") in ("met", "partial") and low in c.get("requirement", "").lower())
        asked = sum(1 for j in a_jobs for r in j.get("requirements", [])
                    if low in r.get("text", "").lower())
        rows.append({"skill": sk, "proof": proof, "matched": matched,
                     "score": matched * 2 + covered + asked})

    rows.sort(key=lambda r: (-r["score"], r["skill"].lower()))
    return {"text": text, "path": str(p), "exists": p.exists(),
            "sections": sections, "gaps": gaps, "confirmed": confirmed,
            "words": len(text.split()), "skills": rows, "scan": scan.name,
            "n_scored": len(scored)}


def load_bullets_data() -> dict:
    """Read bullets_checking.json (pending review + stale-confirmed flags) and bullets.json
    (the confirmed evidence bank) fresh from the project root. Read-only — mutations go
    through runner.confirm_bullet / remove_bullet / regenerate_bullet / refine_bullet /
    save_manual_edit, which is what the row buttons call."""
    root = project_root()

    def read(name: str) -> dict:
        p = root / name
        if not p.exists():
            return {}
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return {}

    checking = read("bullets_checking.json")
    confirmed = read("bullets.json")
    return {
        "pending": checking.get("bullets", []),
        "staleConfirmed": set(checking.get("staleConfirmed", [])),
        "confirmed": confirmed.get("bullets", []),
        "generatedOn": checking.get("generatedOn"),
        "totalChunks": checking.get("totalChunks"),
        "cachedChunks": checking.get("cachedChunks"),
        "extractedChunks": checking.get("extractedChunks"),
    }


def load_filters_data() -> dict:
    """Read every filter's configuration AND what it actually cost, from the latest scan.
    Read-only: nothing here writes config."""
    scan = latest_scan_dir()
    root = project_root()

    def read(p: Path) -> dict:
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return {}

    filters = read(root / "config" / "filters.json")
    facts = read(root / "config" / "candidate_facts.json")

    all_jobs = read(scan / "all_jobs.json").get("jobs", [])
    rule_pass = read(scan / "filter_script_passed_jobs.json").get("jobs", [])
    rule_rej = read(scan / "filter_script_rejected_jobs.json").get("jobs", [])
    a_pass = read(scan / "filter_A_passed_jobs.json").get("jobs", [])
    a_rej = read(scan / "filter_A_rejected_jobs.json").get("jobs", [])
    b_pass = read(scan / "filter_B_passed_jobs.json").get("jobs", [])
    b_rej = read(scan / "filter_B_rejected_jobs.json").get("jobs", [])
    scored_doc = read(scan / "filtered_jobs.json")
    scored = scored_doc.get("jobs", [])
    unscored = scored_doc.get("unscored", [])

    rule_hits = Counter(j.get("rejectedBy", "") for j in rule_rej)
    gate_hits = Counter()
    for j in a_rej:
        rb, detail = j.get("rejectedBy", ""), (j.get("detail", "") or "").lower()
        if "no_jd" in rb:
            gate_hits["jd"] += 1
        elif "license" in detail or "driver" in detail:
            gate_hits["license"] += 1
        elif "work-study" in detail or "work study" in detail:
            gate_hits["fws"] += 1
        else:
            gate_hits["other"] += 1
    flag_hits = Counter()
    for j in a_pass:
        for f in j.get("gateFlags", []):
            fl = f.lower()
            flag_hits["license" if ("license" in fl or "driver" in fl) else "other"] += 1

    cov_status = Counter()
    for j in b_pass + b_rej:
        for c in j.get("coverage", []):
            cov_status[c.get("status", "missing")] += 1
    covs = [j.get("requiredCoverage") for j in b_pass + b_rej
            if isinstance(j.get("requiredCoverage"), (int, float))]

    fits = [j.get("fitScore") for j in scored if isinstance(j.get("fitScore"), (int, float))]
    tiers = Counter(j.get("tier") for j in scored if isinstance(j.get("tier"), int))

    return {"scan": scan.name, "filters": filters, "facts": facts,
            "counts": {"all": len(all_jobs), "rule_pass": len(rule_pass), "rule_rej": len(rule_rej),
                       "a_pass": len(a_pass), "a_rej": len(a_rej),
                       "b_pass": len(b_pass), "b_rej": len(b_rej),
                       "scored": len(scored), "unscored": len(unscored)},
            "rule_hits": rule_hits, "gate_hits": gate_hits, "flag_hits": flag_hits,
            "cov_status": cov_status, "covs": covs, "fits": fits, "tiers": tiers}


def load_score_data() -> dict:
    """Read the Score pass inputs/outputs (tier + fitScore shortlist)."""
    scan = latest_scan_dir()

    def read(name: str) -> dict:
        p = scan / name
        if not p.exists():
            return {}
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return {}

    to_scan = read("filter_B_passed_jobs.json").get("jobs", [])
    out = read("filtered_jobs.json")
    scored = out.get("jobs", [])
    unscored = out.get("unscored", [])

    tiers = Counter(j.get("tier") for j in scored if isinstance(j.get("tier"), int))
    fits = [j.get("fitScore") for j in scored if isinstance(j.get("fitScore"), (int, float))]
    hist = []
    for lo, hi in env.SCORE_HIST_BUCKETS:
        hist.append((f"{lo}-{min(hi, 100)}", sum(1 for f in fits if lo <= f < hi)))

    return {"scan": scan.name, "to_scan": to_scan, "scored": scored, "unscored": unscored,
            "tiers": tiers, "fits": fits, "hist": hist,
            "avg_fit": (sum(fits) / len(fits)) if fits else None,
            "top_fit": max(fits) if fits else None,
            "model": out.get("model")}


# ─────────────────────────────────────────────────────────────────────────────
# Left selector
# ─────────────────────────────────────────────────────────────────────────────
class TaskCell(Static):
    """One clickable cell in the task selector."""

    class Selected(Message):
        def __init__(self, index: int) -> None:
            self.index = index
            super().__init__()

    def __init__(self, key: str, label: str, index: int, is_runall: bool) -> None:
        super().__init__(label, id=f"cell-{key}")
        self.key_ = key
        self.index = index
        if is_runall:
            self.add_class("runall")

    def on_click(self) -> None:
        self.post_message(self.Selected(self.index))


# ─────────────────────────────────────────────────────────────────────────────
# Model view (right pane): three sections; section 3 = per-pass assignment grid
# ─────────────────────────────────────────────────────────────────────────────
class AssignCell(Static):
    """A field cell (model / input / output). Input/Output cells open the file browser."""

    class OpenFileBrowser(Message):
        def __init__(self, cell: "AssignCell") -> None:
            self.cell = cell
            super().__init__()

    def __init__(self, text: str, col_key: str, field_key: str, prefix: str = "acell") -> None:
        super().__init__(text, id=f"{prefix}-{col_key}-{field_key}")
        self.add_class("field")
        self.col_key = col_key
        self.field_key = field_key
        self._path: str | None = None

    def on_click(self) -> None:
        if self.field_key in ("input", "output"):
            self.post_message(self.OpenFileBrowser(self))


class DButton(Static):
    """The small 'D' button in a header cell that fills a column with default values."""

    class Pressed(Message):
        def __init__(self, key: str) -> None:
            self.key = key
            super().__init__()

    def __init__(self, key: str) -> None:
        super().__init__(env.ASSIGN_DBTN_LABEL, id=f"dbtn-{key}")
        self.key_ = key

    def on_click(self) -> None:
        self.post_message(self.Pressed(self.key_))


class HeaderCell(Horizontal):
    """A locked column header: title (4/5) + the 'D' default button (1/5)."""

    def __init__(self, key: str, label: str) -> None:
        super().__init__(id=f"hcell-{key}")
        self.key_ = key
        self.label_ = label

    def compose(self) -> ComposeResult:
        yield Static(self.label_, classes="header-title")
        yield DButton(self.key_)


class AssignColumn(Vertical):
    def __init__(self, key: str, label: str) -> None:
        super().__init__(id=f"col-{key}")
        self.key_ = key
        self.label_ = label

    def compose(self) -> ComposeResult:
        for rkey, rlabel in env.ASSIGN_FIELD_ROWS:
            yield AssignCell(rlabel, self.key_, rkey)


class ModelView(VerticalScroll):
    _did_settle = False

    def compose(self) -> ComposeResult:
        with Container(id="model-sec1", classes="model-section"):
            yield Static(env.MODEL_SEC1_PLACEHOLDER, classes="section-placeholder")
        with Container(id="model-sec2", classes="model-section"):
            yield Static(env.MODEL_SEC2_PLACEHOLDER, classes="section-placeholder")
        with Container(id="model-sec3", classes="model-section"):
            with Horizontal(id="assign-header"):
                for key, label in env.ASSIGN_COLS:
                    yield HeaderCell(key, label)
            with Horizontal(id="assign-row"):
                for key, label in env.ASSIGN_COLS:
                    yield AssignColumn(key, label)

    def on_mount(self) -> None:
        self.query_one("#model-sec1").border_title = env.MODEL_SEC1_TITLE
        self.query_one("#model-sec2").border_title = env.MODEL_SEC2_TITLE
        self.query_one("#model-sec3").border_title = env.MODEL_SEC3_TITLE
        self._did_settle = False
        self.call_after_refresh(self.relayout)

    def on_resize(self, event) -> None:
        self._did_settle = False
        self.relayout()

    def relayout(self) -> None:
        self._relayout_sections()
        self.relayout_grid()

    def _relayout_sections(self) -> None:
        """Divide the pane evenly among the 3 sections. Each is at least MODEL_SECTION_MIN_H;
        when 3 equal sections don't fit, the whole ModelView scrolls."""
        vp = self.content_size.height
        if vp <= 0:
            return
        gap = env.MODEL_SECTION_GAP
        per = max((vp - gap * 4) // 3, env.MODEL_SECTION_MIN_H)  # top pad + 3 margins = 4 gaps
        for sid in ("#model-sec1", "#model-sec2", "#model-sec3"):
            self.query_one(sid).styles.height = per

    def relayout_grid(self) -> None:
        """Identical column widths + cell heights, header row aligned with the columns."""
        try:
            sec = self.query_one("#model-sec3")
            header = self.query_one("#assign-header")
            row = self.query_one("#assign-row")
        except Exception:
            return
        cols = list(self.query(AssignColumn))
        hcells = list(self.query(HeaderCell))
        if not cols or header.size.width <= 0 or sec.content_size.height <= 0:
            return
        cg, rg = env.ASSIGN_COL_GAP, env.ASSIGN_ROW_GAP
        nc = len(cols)
        nr = 1 + len(env.ASSIGN_FIELD_ROWS)  # header + field rows
        avail = min(header.size.width, row.size.width)
        col_w = equal_slots(avail, nc, cg, env.ASSIGN_COL_MIN_W)
        cell_h = equal_slots(sec.content_size.height, nr, rg, env.ASSIGN_CELL_MIN_H)
        header.styles.padding = (0, 0, 0, cg)
        row.styles.padding = (0, 0, 0, cg)
        for hc in hcells:
            hc.styles.width = col_w
            hc.styles.height = cell_h
            hc.styles.margin = (0, cg, 0, 0)
        for col in cols:
            col.styles.width = col_w
            col.styles.margin = (0, cg, 0, 0)
            for cell in col.query(AssignCell):
                cell.styles.height = cell_h
        if not self._did_settle:
            self._did_settle = True
            self.call_after_refresh(self.relayout_grid)


# ─────────────────────────────────────────────────────────────────────────────
# Pass A view
# ─────────────────────────────────────────────────────────────────────────────
class RunnableView:
    """Shared live-run behaviour for the Pass A / Pass B / Score views.

    Each view has widgets named <PREFIX>-run-status / -job / -prompt / -output plus the
    progress bar and cards, so one implementation drives all three."""

    PREFIX = ""
    PASS_KEY = ""
    _run_total = 0
    _run_kept = 0
    _run_dropped = 0
    _stream_buf = ""
    _live: dict | None = None          # jobReqId -> {"state","detail","index"} during a run
    _live_order: list | None = None
    _current_jid = ""
    _spin_i = 0
    _spin_timer = None

    def _w(self, suffix: str) -> Static:
        return self.query_one(f"#{self.PREFIX}-{suffix}", Static)

    # ── spinner ──────────────────────────────────────────────────────────────
    @property
    def spin(self) -> str:
        return env.SPINNER_FRAMES[self._spin_i % len(env.SPINNER_FRAMES)]

    def _start_spinner(self) -> None:
        if self._spin_timer is None:
            self._spin_timer = self.set_interval(env.SPINNER_INTERVAL, self._tick_spinner)

    def _stop_spinner(self) -> None:
        if self._spin_timer is not None:
            self._spin_timer.stop()
            self._spin_timer = None

    def _tick_spinner(self) -> None:
        self._spin_i += 1
        self._paint_current_job()
        self.render_live_results()

    def _paint_current_job(self, done: bool = False) -> None:
        if not self._current_jid:
            return
        entry = (self._live or {}).get(self._current_jid, {})
        mark = env.MARK_DONE if done else self.spin
        color = env.PASSA_IN_COLOR if done else env.MAIN_ACCENT
        try:
            self._w("run-job").update(
                f"[{color}]{mark}[/] [b]{self._current_jid}[/b] · {entry.get('title','')}  "
                f"[dim]({entry.get('index','?')}/{self._run_total})[/dim]")
        except Exception:
            pass

    # ── auto-following scroll (pins to newest, detaches if the user scrolls up) ──
    def _run_scroll(self):
        try:
            return self.query_one(f"#{self.PREFIX}-run-scroll")
        except Exception:
            return None

    def _follow_scroll(self, write) -> None:
        """Run `write`, keeping the run panel pinned to the bottom only if it already was."""
        sc = self._run_scroll()
        pinned = True
        if sc is not None:
            pinned = sc.scroll_y >= sc.max_scroll_y - env.RUN_FOLLOW_SLACK
        write()
        if sc is not None and pinned:
            self.call_after_refresh(lambda: sc.scroll_end(animate=False))

    # ── events ───────────────────────────────────────────────────────────────
    def apply_event(self, evt: dict) -> None:
        kind = evt.get("type")
        if kind == "start":
            self._run_total = evt["total"] or 1
            self._run_kept = self._run_dropped = 0
            self._live = {}
            self._live_order = []
            self._current_jid = ""
            self._set_status("running", f"{self.spin} running · {evt['total']} jobs · {evt['model']}")
            self._set_progress(0)
            self._start_spinner()
            self.render_live_results()
        elif kind == "job":
            self._stream_buf = ""
            jid = evt["jobReqId"]
            self._current_jid = jid
            if self._live is None:
                self._live, self._live_order = {}, []
            if jid not in self._live:
                self._live_order.append(jid)
            self._live[jid] = {"state": "running", "detail": "", "index": evt["index"],
                               "title": evt.get("title", "")}
            self._paint_current_job()
            self._follow_scroll(lambda: (
                self._w("run-prompt").update(evt["prompt"][-env.RUN_PROMPT_CHARS:]),
                self._w("run-output").update(""),
            ))
            self.render_live_results()
        elif kind == "token":
            self._stream_buf += evt["text"]
            self._follow_scroll(
                lambda: self._w("run-output").update(self._stream_buf[-env.RUN_OUTPUT_CHARS:]))
        elif kind == "result":
            jid = evt["jobReqId"]
            if self._live is not None:
                if jid not in self._live:
                    self._live_order.append(jid)
                    self._live[jid] = {"index": evt["index"], "title": ""}
                self._live[jid].update({"state": "in" if evt["kept"] else "out",
                                        "detail": evt.get("detail", "")})
            if evt["kept"]:
                self._run_kept += 1
            else:
                self._run_dropped += 1
            done = self._run_kept + self._run_dropped
            self._set_progress(int(round(done / self._run_total * 100)))
            self._set_counts(self._run_kept, self._run_dropped, evt.get("tps"))
            self._paint_current_job(done=True)
            mark = env.MARK_DONE if evt["kept"] else env.MARK_FAIL
            color = env.PASSA_IN_COLOR if evt["kept"] else env.PASSA_OUT_COLOR
            self._w("run-status").update(
                f"[{color}]{mark}[/] {jid} · {evt['detail']}  "
                f"[dim]{done}/{self._run_total}[/dim]")
            self.render_live_results()
        elif kind == "done":
            self._stop_spinner()
            self._current_jid = ""
            self._set_status("done",
                             f"[{env.PASSA_IN_COLOR}]{env.MARK_DONE}[/] done · "
                             f"{evt['kept']} kept · {evt['dropped']} dropped")
            self._live = self._live_order = None
            self.refresh_data()
        elif kind == "error":
            self._stop_spinner()
            self._set_status("error", f"[{env.PASSA_OUT_COLOR}]{env.MARK_FAIL}[/] error · {evt['message']}")

    def render_live_results(self) -> None:
        """Redraw the results table from live run state. Views override _fill_live."""
        if self._live is None:
            return
        try:
            self._fill_live()
        except Exception:
            pass

    def _fill_live(self) -> None:      # overridden per view
        pass

    def _live_row_style(self, state: str) -> str:
        return {"running": env.ROW_RUNNING_STYLE,
                "in": env.ROW_IN_STYLE,
                "out": env.ROW_OUT_STYLE}.get(state, env.ROW_PENDING_STYLE)

    def _live_mark(self, state: str) -> str:
        if state == "running":
            return self.spin
        if state == "in":
            return env.MARK_DONE
        if state == "out":
            return env.MARK_FAIL
        return env.MARK_PENDING

    def _set_status(self, state: str, text: str) -> None:
        pill = self._w("status")
        pill.update(f" {state} ")
        bg, fg = env.PASSA_STATUS.get(state, env.PASSA_STATUS["idle"])
        pill.styles.background = bg
        pill.styles.color = fg
        self._w("run-status").update(text)

    def _set_progress(self, pct: int) -> None:
        self._pct = pct
        self._w("progress-count").update(f"{self._run_kept + self._run_dropped} / "
                                         f"{self._run_total} · {pct}%")
        self._draw_bars()

    def _set_counts(self, kept: int, dropped: int, tps) -> None:
        try:
            self._w("card-in-val").update(str(kept))
            self._w("card-out-val").update(str(dropped))
        except Exception:
            pass
        if tps:
            for sfx in ("card-tok-val",):
                try:
                    self._w(sfx).update(f"{tps:.0f}")
                except Exception:
                    pass
        self._in, self._out = kept, dropped
        self._draw_bars()


def bar_markup(n: int, peak: int, color: str) -> str:
    """A block-char bar with a dim dotted track — the 'hackerish' meter look."""
    w = env.PASSA_GATE_BAR_WIDTH
    filled = 0 if peak <= 0 else max(1 if n else 0, round(w * n / peak))
    return (f"[{color}]{env.PASSA_GATE_BAR_CHAR * filled}[/]"
            f"[{env.PASSA_GATE_TRACK_COLOR}]{env.PASSA_GATE_TRACK_CHAR * (w - filled)}[/]")


def _pa_metric(label: str, value: str, value_cls: str, cid: str) -> Container:
    return Container(
        Static(label, classes="pa-card-label"),
        Static(value, classes=f"pa-card-value {value_cls}".strip(), id=f"{cid}-val"),
        classes="pa-card", id=cid,
    )


class PassAView(RunnableView, VerticalScroll):
    PREFIX = "pa"
    PASS_KEY = "passA"
    _pct = 0
    _in = 0
    _out = 0

    def compose(self) -> ComposeResult:
        with Container(id="pa-config", classes="passa-section"):
            with Horizontal(id="pa-config-row"):
                for fkey, flabel in env.ASSIGN_FIELD_ROWS:
                    with Container(classes="pa-chip"):
                        yield Static(fkey, classes="pa-chip-label")
                        yield AssignCell(flabel, "passA", fkey, prefix="pacell")
                yield Static("idle", id="pa-status")

        with Container(id="pa-progress", classes="passa-section"):
            with Horizontal(classes="pa-head"):
                yield Static("progress", classes="pa-head-label")
                yield Static("", id="pa-progress-count", classes="pa-head-count")
            with Container(id="pa-bar"):
                yield Static("", id="pa-bar-fill")
            with Horizontal(id="pa-cards"):
                yield _pa_metric("filtered in", "0", "pa-in", "pa-card-in")
                yield _pa_metric("filtered out", "0", "pa-out", "pa-card-out")
                yield _pa_metric("tok/s", "—", "", "pa-card-tok")
                yield _pa_metric("eta", "—", "", "pa-card-eta")
            yield Static("in vs out", classes="pa-subtle")
            with Horizontal(id="pa-inout"):
                yield Static("", id="pa-inout-in")
                yield Static("", id="pa-inout-out")

        with Container(id="pa-gates", classes="passa-section"):
            yield Static("", id="pa-gates-body")

        with Collapsible(title=env.PASSA_RUN_TITLE, collapsed=True, id="pa-run",
                         classes="passa-section"):
            with Horizontal(id="pa-run-head"):
                yield Button(env.PASSA_RUN_BTN_LABEL, id="pa-run-btn")
                yield Static("idle · press Run to start", id="pa-run-status")
            yield Static("", id="pa-run-job")
            with VerticalScroll(id="pa-run-scroll", classes="run-scroll"):
                yield Static("prompt sent", classes="pa-subtle")
                yield Static(env.PASSA_RUN_IDLE_PROMPT, id="pa-run-prompt", classes="pa-mono")
                yield Static("model output", classes="pa-subtle")
                yield Static(env.PASSA_RUN_IDLE_OUTPUT, id="pa-run-output", classes="pa-mono")

        with Container(id="pa-results", classes="passa-section"):
            yield Static("", id="pa-table-all", classes="pa-table")

    def on_mount(self) -> None:
        for sid, title in (("pa-config", env.PASSA_CONFIG_TITLE),
                           ("pa-progress", env.PASSA_PROGRESS_TITLE),
                           ("pa-gates", env.PASSA_GATES_TITLE),
                           ("pa-results", env.PASSA_RESULTS_TITLE)):
            self.query_one(f"#{sid}").border_title = title
        self.refresh_data()

    def on_resize(self, event) -> None:
        self._draw_bars()

    def _draw_bars(self) -> None:
        """Percent-based widths must be computed in real cells (styles.width coerces '%'/'fr'
        to fixed cells when set programmatically)."""
        try:
            track = self.query_one("#pa-bar")
            row = self.query_one("#pa-inout")
        except Exception:
            return
        tw = track.size.width
        if tw > 0:
            self.query_one("#pa-bar-fill", Static).styles.width = max(0, round(tw * self._pct / 100))
        rw = row.size.width
        if rw > 0:
            total = self._in + self._out
            in_w = rw if total <= 0 else round(rw * self._in / total)
            self.query_one("#pa-inout-in", Static).styles.width = in_w
            self.query_one("#pa-inout-out", Static).styles.width = max(0, rw - in_w)

    def _bar(self, n: int, peak: int, color: str) -> str:
        return bar_markup(n, peak, color)

    def _gate_markup(self, gates: dict) -> str:
        if not gates:
            return f"[{env.PASSA_GATE_OK_COLOR}]▎ no jobs dropped by hard gates[/]"
        peak = max(max(d, f) for d, f in gates.values()) or 1
        lw = env.PASSA_GATE_LABEL_WIDTH
        colw = env.PASSA_GATE_BAR_WIDTH + 3          # bar + space + 2-wide count
        lines = [f"[{env.PASSA_GATE_TRACK_COLOR}]{'gate':<{lw}}  {'dropped':<{colw}}   {'flagged'}[/]"]
        for label, (drop, flag) in sorted(gates.items(), key=lambda kv: -kv[1][0]):
            lines.append(
                f"{label[:lw]:<{lw}}  {self._bar(drop, peak, env.PASSA_GATE_DROPPED_COLOR)} "
                f"[{env.PASSA_GATE_DROPPED_COLOR}]{drop:>2}[/]   "
                f"{self._bar(flag, peak, env.PASSA_GATE_FLAG_COLOR)} "
                f"[{env.PASSA_GATE_FLAG_COLOR}]{flag:>2}[/]"
            )
        return "\n".join(lines)

    def refresh_data(self) -> None:
        d = load_passa_data()
        total = len(d["to_scan"]) or (len(d["passed"]) + len(d["rejected"]))
        in_, out = len(d["passed"]), len(d["rejected"])
        processed = in_ + out
        pct = int(round(processed / total * 100)) if total else 0
        status = "done" if (processed and processed >= total) else ("running" if processed else "idle")

        pill = self.query_one("#pa-status", Static)
        pill.update(f" {status} ")
        bg, fg = env.PASSA_STATUS[status]
        pill.styles.background = bg
        pill.styles.color = fg

        self.query_one("#pa-progress-count", Static).update(f"{processed} / {total} · {pct}%")
        self.query_one("#pa-card-in-val", Static).update(str(in_))
        self.query_one("#pa-card-out-val", Static).update(str(out))
        self.query_one("#pa-inout-in", Static).update(f"in {in_}")
        self.query_one("#pa-inout-out", Static).update(f"out {out}")
        self._pct, self._in, self._out = pct, in_, out
        self._draw_bars()
        self.call_after_refresh(self._draw_bars)

        self.query_one("#pa-gates-body", Static).update(self._gate_markup(d["gates"]))

        self._fill_results(d)

    def _fill_results(self, d: dict) -> None:
        """One ruled table: every job, with the factors that filtered it IN or OUT."""
        sep = env.PASSA_RESULTS_FACTOR_SEP
        tw = env.PASSA_RESULTS_TITLE_WIDTH
        by_id = {j.get("jobReqId"): j for j in d["to_scan"]}
        passed = {j.get("jobReqId"): j for j in d["passed"]}
        rejected = {j.get("jobReqId"): j for j in d["rejected"]}
        order = list(by_id) or list(passed) + list(rejected)

        t = ruled_table(env.PASSA_RESULTS_COLS,
                        [env.PASSA_RESULTS_ID_COLOR, env.PASSA_RESULTS_TITLE_COLOR,
                         env.PASSA_RESULTS_IN_COLOR, env.PASSA_RESULTS_OUT_COLOR],
                        env.PASSA_RESULTS_GRID_COLOR, env.PASSA_RESULTS_HEADER_COLOR,
                        f"{env.PASSA_RESULTS_TABLE_TITLE} ({len(order)})")
        for jid in order:
            src = by_id.get(jid) or passed.get(jid) or rejected.get(jid) or {}
            title = (src.get("title", "") or "")[:tw]
            in_f, out_f = [], []
            if jid in passed:
                p = passed[jid]
                reqs = p.get("requirements", [])
                n_req = sum(1 for r in reqs if r.get("kind") == "required")
                flags = p.get("gateFlags", [])
                in_f = ["JD present", f"{len(reqs)} reqs / {n_req} required",
                        "gates passed" if not flags else f"gates passed ({len(flags)} unverified)"]
            if jid in rejected:
                r = rejected[jid]
                out_f = [(r.get("detail") or "").strip() or r.get("rejectedBy", "rejected")]
            style = env.ROW_IN_STYLE if jid in passed else (
                env.ROW_OUT_STYLE if jid in rejected else env.ROW_PENDING_STYLE)
            mark = env.MARK_DONE if jid in passed else (
                env.MARK_FAIL if jid in rejected else env.MARK_PENDING)
            t.add_row(f"{mark} {jid}", title, sep.join(in_f), sep.join(out_f), style=style)

        self.query_one("#pa-table-all", Static).update(t)

    def _fill_live(self) -> None:
        """Live table during a run: blue while a job is being scanned, then green / red."""
        tw = env.PASSA_RESULTS_TITLE_WIDTH
        pending = [j for j in load_passa_data()["to_scan"]]
        order = self._live_order or []
        seen = set(order)
        t = ruled_table(env.PASSA_RESULTS_COLS,
                        [env.PASSA_RESULTS_ID_COLOR, env.PASSA_RESULTS_TITLE_COLOR,
                         env.PASSA_RESULTS_IN_COLOR, env.PASSA_RESULTS_OUT_COLOR],
                        env.PASSA_RESULTS_GRID_COLOR, env.PASSA_RESULTS_HEADER_COLOR,
                        f"{env.PASSA_RESULTS_TABLE_TITLE} — live")
        for jid in order:
            e = self._live[jid]
            state = e.get("state", "running")
            detail = e.get("detail", "")
            t.add_row(f"{self._live_mark(state)} {jid}", (e.get("title", "") or "")[:tw],
                      detail if state == "in" else ("scanning…" if state == "running" else ""),
                      detail if state == "out" else "",
                      style=self._live_row_style(state))
        for j in pending:
            jid = j.get("jobReqId", "")
            if jid in seen:
                continue
            t.add_row(f"{env.MARK_PENDING} {jid}", (j.get("title", "") or "")[:tw], "", "",
                      style=env.ROW_PENDING_STYLE)
        self.query_one("#pa-table-all", Static).update(t)


class PassBView(RunnableView, VerticalScroll):
    PREFIX = "pb"
    PASS_KEY = "passB"
    """Evidence-coverage view. Mirrors Pass A, but the story is coverage, not gates:
    how much of each job's REQUIRED list the profile actually evidences."""

    _pct = 0
    _in = 0
    _out = 0

    def compose(self) -> ComposeResult:
        with Container(id="pb-config", classes="passa-section"):
            with Horizontal(id="pb-config-row"):
                for fkey, flabel in env.ASSIGN_FIELD_ROWS:
                    with Container(classes="pa-chip"):
                        yield Static(fkey, classes="pa-chip-label")
                        yield AssignCell(flabel, "passB", fkey, prefix="pbcell")
                yield Static("idle", id="pb-status")

        with Container(id="pb-progress", classes="passa-section"):
            with Horizontal(classes="pa-head"):
                yield Static("progress", classes="pa-head-label")
                yield Static("", id="pb-progress-count", classes="pa-head-count")
            with Container(id="pb-bar"):
                yield Static("", id="pb-bar-fill")
            with Horizontal(id="pb-cards"):
                yield _pa_metric("filtered in", "0", "pa-in", "pb-card-in")
                yield _pa_metric("filtered out", "0", "pa-out", "pb-card-out")
                yield _pa_metric("avg coverage", "—", "", "pb-card-cov")
                yield _pa_metric("tok/s", "—", "", "pb-card-tok")
            yield Static("in vs out", classes="pa-subtle")
            with Horizontal(id="pb-inout"):
                yield Static("", id="pb-inout-in")
                yield Static("", id="pb-inout-out")

        with Container(id="pb-ledger", classes="passa-section"):
            yield Static("", id="pb-ledger-body")

        with Collapsible(title=env.PASSB_RUN_TITLE, collapsed=True, id="pb-run",
                         classes="passa-section"):
            with Horizontal(id="pb-run-head"):
                yield Button(env.PASSB_RUN_BTN_LABEL, id="pb-run-btn")
                yield Static("idle · press Run to start", id="pb-run-status")
            yield Static("", id="pb-run-job")
            with VerticalScroll(id="pb-run-scroll", classes="run-scroll"):
                yield Static("prompt sent", classes="pa-subtle")
                yield Static(env.PASSB_RUN_IDLE_PROMPT, id="pb-run-prompt", classes="pa-mono")
                yield Static("model output", classes="pa-subtle")
                yield Static(env.PASSB_RUN_IDLE_OUTPUT, id="pb-run-output", classes="pa-mono")

        with Container(id="pb-results", classes="passa-section"):
            yield Static("", id="pb-table-all", classes="pa-table")

    def on_mount(self) -> None:
        for sid, title in (("pb-config", env.PASSB_CONFIG_TITLE),
                           ("pb-progress", env.PASSB_PROGRESS_TITLE),
                           ("pb-ledger", env.PASSB_LEDGER_TITLE),
                           ("pb-results", env.PASSB_RESULTS_TITLE)):
            self.query_one(f"#{sid}").border_title = title
        self.refresh_data()

    def on_resize(self, event) -> None:
        self._draw_bars()

    def _draw_bars(self) -> None:
        try:
            track = self.query_one("#pb-bar")
            row = self.query_one("#pb-inout")
        except Exception:
            return
        tw = track.size.width
        if tw > 0:
            self.query_one("#pb-bar-fill", Static).styles.width = max(0, round(tw * self._pct / 100))
        rw = row.size.width
        if rw > 0:
            total = self._in + self._out
            in_w = rw if total <= 0 else round(rw * self._in / total)
            self.query_one("#pb-inout-in", Static).styles.width = in_w
            self.query_one("#pb-inout-out", Static).styles.width = max(0, rw - in_w)

    def _ledger_markup(self, d: dict) -> str:
        """Two stacked charts: requirement outcomes, then the coverage distribution."""
        st = d["status"]
        lines = []
        total = sum(st.values())
        if not total:
            lines.append(f"[{env.PASSA_GATE_TRACK_COLOR}]no coverage data yet — run Pass B[/]")
        else:
            peak = max(st.values()) or 1
            lw = env.PASSB_COV_LABEL_WIDTH
            lines.append(f"[{env.PASSA_GATE_TRACK_COLOR}]requirement outcomes ({total} across all jobs)[/]")
            for key, color in (("met", env.PASSB_MET_COLOR),
                               ("partial", env.PASSB_PARTIAL_COLOR),
                               ("missing", env.PASSB_MISSING_COLOR)):
                n = st.get(key, 0)
                pct = round(n / total * 100)
                lines.append(f"{key:<{lw}} {bar_markup(n, peak, color)} [{color}]{n:>3}[/] "
                             f"[{env.PASSA_GATE_TRACK_COLOR}]{pct:>3}%[/]")
        covs = d["covs"]
        if covs:
            lines.append("")
            lines.append(f"[{env.PASSA_GATE_TRACK_COLOR}]required-coverage distribution ({len(covs)} jobs)[/]")
            hpeak = max((n for _, n in d["hist"]), default=1) or 1
            hw = env.PASSB_HIST_LABEL_WIDTH
            for label, n in d["hist"]:
                lines.append(f"{label:<{hw}} {bar_markup(n, hpeak, env.PASSB_HIST_COLOR)} "
                             f"[{env.PASSB_HIST_COLOR}]{n:>3}[/]")
        return "\n".join(lines)

    def _cov_color(self, cov) -> str:
        if not isinstance(cov, (int, float)):
            return env.PASSA_GATE_TRACK_COLOR
        if cov >= env.PASSB_COV_HIGH:
            return env.PASSB_MET_COLOR
        if cov >= env.PASSB_COV_MID:
            return env.PASSB_PARTIAL_COLOR
        return env.PASSB_MISSING_COLOR

    def refresh_data(self) -> None:
        d = load_passb_data()
        total = len(d["to_scan"]) or (len(d["passed"]) + len(d["rejected"]))
        in_, out = len(d["passed"]), len(d["rejected"])
        processed = in_ + out
        pct = int(round(processed / total * 100)) if total else 0
        status = "done" if (processed and processed >= total) else ("running" if processed else "idle")

        pill = self.query_one("#pb-status", Static)
        pill.update(f" {status} ")
        bg, fg = env.PASSA_STATUS[status]
        pill.styles.background = bg
        pill.styles.color = fg

        self.query_one("#pb-progress-count", Static).update(f"{processed} / {total} · {pct}%")
        self.query_one("#pb-card-in-val", Static).update(str(in_))
        self.query_one("#pb-card-out-val", Static).update(str(out))
        avg = d["avg_cov"]
        self.query_one("#pb-card-cov-val", Static).update("—" if avg is None else f"{avg:.2f}")
        self.query_one("#pb-inout-in", Static).update(f"in {in_}")
        self.query_one("#pb-inout-out", Static).update(f"out {out}")
        self._pct, self._in, self._out = pct, in_, out
        self._draw_bars()
        self.call_after_refresh(self._draw_bars)

        self.query_one("#pb-ledger-body", Static).update(self._ledger_markup(d))
        self._fill_results(d)

    def _fill_results(self, d: dict) -> None:
        sep = env.PASSA_RESULTS_FACTOR_SEP
        tw = env.PASSA_RESULTS_TITLE_WIDTH
        passed = {j.get("jobReqId"): j for j in d["passed"]}
        rejected = {j.get("jobReqId"): j for j in d["rejected"]}
        order = [j.get("jobReqId") for j in d["to_scan"]] or list(passed) + list(rejected)

        t = ruled_table(env.PASSB_RESULTS_COLS,
                        [env.PASSA_RESULTS_ID_COLOR, env.PASSA_RESULTS_TITLE_COLOR,
                         env.PASSA_RESULTS_ID_COLOR,
                         env.PASSA_RESULTS_IN_COLOR, env.PASSA_RESULTS_OUT_COLOR],
                        env.PASSA_RESULTS_GRID_COLOR, env.PASSA_RESULTS_HEADER_COLOR,
                        f"{env.PASSB_RESULTS_TABLE_TITLE} ({len(order)})")

        by_id = {j.get("jobReqId"): j for j in d["to_scan"]}
        for jid in order:
            rec = passed.get(jid) or rejected.get(jid) or by_id.get(jid) or {}
            title = (rec.get("title", "") or "")[:tw]
            cov = rec.get("requiredCoverage")
            cov_txt = "—" if not isinstance(cov, (int, float)) else f"{cov:.2f}"
            cov_cell = f"[{self._cov_color(cov)}]{cov_txt}[/]"

            cover = rec.get("coverage", [])
            met = [c["requirement"] for c in cover if c.get("status") == "met"]
            part = [c["requirement"] for c in cover if c.get("status") == "partial"]
            miss = [c["requirement"] for c in cover if c.get("status") == "missing"]

            in_f, out_f = [], []
            if jid in passed:
                if met:
                    in_f.append(f"met: {sep.join(met[:3])}")
                if part:
                    in_f.append(f"partial: {sep.join(part[:2])}")
                if not in_f:
                    in_f.append("passed coverage threshold")
            if jid in rejected:
                out_f.append((rec.get("detail") or "").strip() or "below coverage threshold")
            if miss:
                (out_f if jid in rejected else out_f).append(f"missing: {sep.join(miss[:3])}")
            scanned = jid in passed or jid in rejected
            style = self._cov_row_style(cov) if scanned else env.ROW_PENDING_STYLE
            mark = env.MARK_DONE if scanned else env.MARK_PENDING
            t.add_row(f"{mark} {jid}", title, cov_txt, sep.join(in_f), sep.join(out_f),
                      style=style)

        self.query_one("#pb-table-all", Static).update(t)

    def _cov_row_style(self, cov) -> str:
        """Whole-row colour by coverage band: green / yellow / red."""
        if not isinstance(cov, (int, float)):
            return env.ROW_PENDING_STYLE
        if cov >= env.PASSB_COV_HIGH:
            return env.ROW_IN_STYLE
        if cov >= env.PASSB_COV_MID:
            return env.ROW_MID_STYLE
        return env.ROW_OUT_STYLE

    def _fill_live(self) -> None:
        """Live table during a run: blue while scanning, then coloured by coverage band."""
        tw = env.PASSA_RESULTS_TITLE_WIDTH
        pending = load_passb_data()["to_scan"]
        order = self._live_order or []
        seen = set(order)
        t = ruled_table(env.PASSB_RESULTS_COLS,
                        [env.PASSA_RESULTS_ID_COLOR, env.PASSA_RESULTS_TITLE_COLOR,
                         env.PASSA_RESULTS_ID_COLOR,
                         env.PASSA_RESULTS_IN_COLOR, env.PASSA_RESULTS_OUT_COLOR],
                        env.PASSA_RESULTS_GRID_COLOR, env.PASSA_RESULTS_HEADER_COLOR,
                        f"{env.PASSB_RESULTS_TABLE_TITLE} — live")
        for jid in order:
            e = self._live[jid]
            state = e.get("state", "running")
            detail = e.get("detail", "")           # "coverage 0.42"
            cov = None
            if detail.startswith("coverage "):
                try:
                    cov = float(detail.split()[-1])
                except ValueError:
                    cov = None
            if state == "running":
                style, cov_txt = env.ROW_RUNNING_STYLE, "…"
            else:
                style = self._cov_row_style(cov)
                cov_txt = "—" if cov is None else f"{cov:.2f}"
            t.add_row(f"{self._live_mark(state)} {jid}", (e.get("title", "") or "")[:tw], cov_txt,
                      "scanning…" if state == "running" else detail, "", style=style)
        for j in pending:
            jid = j.get("jobReqId", "")
            if jid in seen:
                continue
            t.add_row(f"{env.MARK_PENDING} {jid}", (j.get("title", "") or "")[:tw], "", "", "",
                      style=env.ROW_PENDING_STYLE)
        self.query_one("#pb-table-all", Static).update(t)


class ScoreView(RunnableView, VerticalScroll):
    PREFIX = "sc"
    PASS_KEY = "score"
    """Final scoring view: tier mix, fit distribution, and the ranked shortlist."""

    _pct = 0
    _in = 0
    _out = 0

    def compose(self) -> ComposeResult:
        with Container(id="sc-config", classes="passa-section"):
            with Horizontal(id="sc-config-row"):
                for fkey, flabel in env.ASSIGN_FIELD_ROWS:
                    with Container(classes="pa-chip"):
                        yield Static(fkey, classes="pa-chip-label")
                        yield AssignCell(flabel, "score", fkey, prefix="sccell")
                yield Static("idle", id="sc-status")

        with Container(id="sc-progress", classes="passa-section"):
            with Horizontal(classes="pa-head"):
                yield Static("progress", classes="pa-head-label")
                yield Static("", id="sc-progress-count", classes="pa-head-count")
            with Container(id="sc-bar"):
                yield Static("", id="sc-bar-fill")
            with Horizontal(id="sc-cards"):
                yield _pa_metric("scored", "0", "pa-in", "sc-card-in")
                yield _pa_metric("unscored", "0", "pa-out", "sc-card-out")
                yield _pa_metric("avg fit", "—", "", "sc-card-avg")
                yield _pa_metric("top fit", "—", "", "sc-card-top")
            yield Static("scored vs unscored", classes="pa-subtle")
            with Horizontal(id="sc-inout"):
                yield Static("", id="sc-inout-in")
                yield Static("", id="sc-inout-out")

        with Container(id="sc-ledger", classes="passa-section"):
            yield Static("", id="sc-ledger-body")

        with Collapsible(title=env.SCORE_RUN_TITLE, collapsed=True, id="sc-run",
                         classes="passa-section"):
            with Horizontal(id="sc-run-head"):
                yield Button(env.SCORE_RUN_BTN_LABEL, id="sc-run-btn")
                yield Static("idle · press Run to start", id="sc-run-status")
            yield Static("", id="sc-run-job")
            with VerticalScroll(id="sc-run-scroll", classes="run-scroll"):
                yield Static("prompt sent", classes="pa-subtle")
                yield Static(env.SCORE_RUN_IDLE_PROMPT, id="sc-run-prompt", classes="pa-mono")
                yield Static("model output", classes="pa-subtle")
                yield Static(env.SCORE_RUN_IDLE_OUTPUT, id="sc-run-output", classes="pa-mono")

        with Container(id="sc-results", classes="passa-section"):
            yield Static("", id="sc-table-all", classes="pa-table")

    def on_mount(self) -> None:
        for sid, title in (("sc-config", env.SCORE_CONFIG_TITLE),
                           ("sc-progress", env.SCORE_PROGRESS_TITLE),
                           ("sc-ledger", env.SCORE_LEDGER_TITLE),
                           ("sc-results", env.SCORE_RESULTS_TITLE)):
            self.query_one(f"#{sid}").border_title = title
        self.refresh_data()

    def on_resize(self, event) -> None:
        self._draw_bars()

    def _draw_bars(self) -> None:
        try:
            track = self.query_one("#sc-bar")
            row = self.query_one("#sc-inout")
        except Exception:
            return
        tw = track.size.width
        if tw > 0:
            self.query_one("#sc-bar-fill", Static).styles.width = max(0, round(tw * self._pct / 100))
        rw = row.size.width
        if rw > 0:
            total = self._in + self._out
            in_w = rw if total <= 0 else round(rw * self._in / total)
            self.query_one("#sc-inout-in", Static).styles.width = in_w
            self.query_one("#sc-inout-out", Static).styles.width = max(0, rw - in_w)

    def _fit_color(self, fit) -> str:
        if not isinstance(fit, (int, float)):
            return env.PASSA_GATE_TRACK_COLOR
        if fit >= env.SCORE_FIT_HIGH:
            return env.PASSB_MET_COLOR
        if fit >= env.SCORE_FIT_MID:
            return env.PASSB_PARTIAL_COLOR
        return env.PASSB_MISSING_COLOR

    def _fit_cell(self, fit) -> str:
        """A number plus an inline mini-bar, so rank is readable at a glance."""
        if not isinstance(fit, (int, float)):
            return "—"
        w = env.SCORE_FIT_BAR_WIDTH
        filled = max(0, min(w, round(w * fit / 100)))
        c = self._fit_color(fit)
        return (f"[{c}]{int(fit):>3}[/] [{c}]{env.PASSA_GATE_BAR_CHAR * filled}[/]"
                f"[{env.PASSA_GATE_TRACK_COLOR}]{env.PASSA_GATE_TRACK_CHAR * (w - filled)}[/]")

    def _ledger_markup(self, d: dict) -> str:
        lines = []
        scored = d["scored"]
        if not scored:
            return f"[{env.PASSA_GATE_TRACK_COLOR}]no scores yet — run Score[/]"
        tiers = d["tiers"]
        tpeak = max(tiers.values()) or 1
        lw = env.SCORE_TIER_LABEL_WIDTH
        lines.append(f"[{env.PASSA_GATE_TRACK_COLOR}]tier mix ({len(scored)} jobs)[/]")
        for tier in (1, 2, 3):
            n = tiers.get(tier, 0)
            color = env.SCORE_TIER_COLORS.get(tier, env.PASSA_GATE_TRACK_COLOR)
            label = env.SCORE_TIER_LABELS.get(tier, f"tier {tier}")
            pct = round(n / len(scored) * 100)
            lines.append(f"{label:<{lw}} {bar_markup(n, tpeak, color)} [{color}]{n:>3}[/] "
                         f"[{env.PASSA_GATE_TRACK_COLOR}]{pct:>3}%[/]")
        lines.append("")
        lines.append(f"[{env.PASSA_GATE_TRACK_COLOR}]fit-score distribution[/]")
        hpeak = max((n for _, n in d["hist"]), default=1) or 1
        hw = env.SCORE_HIST_LABEL_WIDTH
        for label, n in d["hist"]:
            lines.append(f"{label:<{hw}} {bar_markup(n, hpeak, env.SCORE_HIST_COLOR)} "
                         f"[{env.SCORE_HIST_COLOR}]{n:>3}[/]")
        return "\n".join(lines)

    def refresh_data(self) -> None:
        d = load_score_data()
        scored, unscored = d["scored"], d["unscored"]
        total = len(d["to_scan"]) or (len(scored) + len(unscored))
        done = len(scored) + len(unscored)
        pct = int(round(done / total * 100)) if total else 0
        status = "done" if (done and done >= total) else ("running" if done else "idle")

        pill = self.query_one("#sc-status", Static)
        pill.update(f" {status} ")
        bg, fg = env.PASSA_STATUS[status]
        pill.styles.background = bg
        pill.styles.color = fg

        self.query_one("#sc-progress-count", Static).update(f"{done} / {total} · {pct}%")
        self.query_one("#sc-card-in-val", Static).update(str(len(scored)))
        self.query_one("#sc-card-out-val", Static).update(str(len(unscored)))
        avg, top = d["avg_fit"], d["top_fit"]
        self.query_one("#sc-card-avg-val", Static).update("—" if avg is None else f"{avg:.0f}")
        self.query_one("#sc-card-top-val", Static).update("—" if top is None else f"{int(top)}")
        self.query_one("#sc-inout-in", Static).update(f"scored {len(scored)}")
        self.query_one("#sc-inout-out", Static).update(f"unscored {len(unscored)}")
        self._pct, self._in, self._out = pct, len(scored), len(unscored)
        self._draw_bars()
        self.call_after_refresh(self._draw_bars)

        self.query_one("#sc-ledger-body", Static).update(self._ledger_markup(d))
        self._fill_results(d)

    def _fill_results(self, d: dict) -> None:
        sep = env.PASSA_RESULTS_FACTOR_SEP
        tw = env.PASSA_RESULTS_TITLE_WIDTH
        rows = sorted(d["scored"], key=lambda j: j.get("fitScore") or 0, reverse=True)

        t = ruled_table(env.SCORE_RESULTS_COLS,
                        [env.PASSA_RESULTS_ID_COLOR, env.PASSA_RESULTS_ID_COLOR,
                         env.PASSA_RESULTS_TITLE_COLOR, env.PASSA_RESULTS_ID_COLOR,
                         env.PASSA_RESULTS_ID_COLOR,
                         env.PASSA_RESULTS_IN_COLOR, env.PASSA_RESULTS_OUT_COLOR],
                        env.PASSA_RESULTS_GRID_COLOR, env.PASSA_RESULTS_HEADER_COLOR,
                        f"{env.SCORE_RESULTS_TABLE_TITLE} ({len(rows)})")

        for i, j in enumerate(rows, start=1):
            tier = j.get("tier")
            tcolor = env.SCORE_TIER_COLORS.get(tier, env.PASSA_GATE_TRACK_COLOR)
            rank = f"[b]{i}[/b]" if i <= env.SCORE_TOP_N_HIGHLIGHT else str(i)
            t.add_row(
                rank,
                f"{env.MARK_DONE} {j.get('jobReqId', '')}",
                (j.get("title", "") or "")[:tw],
                f"[{tcolor}]{tier if tier is not None else '—'}[/]",
                self._fit_cell(j.get("fitScore")),
                sep.join((j.get("matchedSkills") or [])[:4]),
                sep.join((j.get("missingSkills") or [])[:4]),
                style=self._fit_row_style(j.get("fitScore")),
            )

        for u in d["unscored"]:
            t.add_row("—", f"{env.MARK_FAIL} {u.get('jobReqId','')}",
                      (u.get("title", "") or "")[:tw], "—", "—", "",
                      u.get("reason", "unscored"), style=env.ROW_OUT_STYLE)

        self.query_one("#sc-table-all", Static).update(t)

    def _fit_row_style(self, fit) -> str:
        if not isinstance(fit, (int, float)):
            return env.ROW_PENDING_STYLE
        if fit >= env.SCORE_FIT_HIGH:
            return env.ROW_IN_STYLE
        if fit >= env.SCORE_FIT_MID:
            return env.ROW_MID_STYLE
        return env.ROW_OUT_STYLE

    def _fill_live(self) -> None:
        """Live table during a run: blue while scoring, then coloured by fit band."""
        tw = env.PASSA_RESULTS_TITLE_WIDTH
        pending = load_score_data()["to_scan"]
        order = self._live_order or []
        seen = set(order)
        t = ruled_table(env.SCORE_RESULTS_COLS,
                        [env.PASSA_RESULTS_ID_COLOR, env.PASSA_RESULTS_ID_COLOR,
                         env.PASSA_RESULTS_TITLE_COLOR, env.PASSA_RESULTS_ID_COLOR,
                         env.PASSA_RESULTS_ID_COLOR,
                         env.PASSA_RESULTS_IN_COLOR, env.PASSA_RESULTS_OUT_COLOR],
                        env.PASSA_RESULTS_GRID_COLOR, env.PASSA_RESULTS_HEADER_COLOR,
                        f"{env.SCORE_RESULTS_TABLE_TITLE} — live")
        for i, jid in enumerate(order, start=1):
            e = self._live[jid]
            state = e.get("state", "running")
            detail = e.get("detail", "")           # "tier 3 · fit 40"
            tier = fit = None
            if "fit" in detail:
                try:
                    tier = int(detail.split("tier ")[1].split(" ")[0])
                    fit = int(detail.split("fit ")[1])
                except Exception:
                    pass
            if state == "running":
                style = env.ROW_RUNNING_STYLE
                tier_txt, fit_txt = "…", "scoring…"
            else:
                style = self._fit_row_style(fit)
                tier_txt = "—" if tier is None else str(tier)
                fit_txt = "—" if fit is None else str(fit)
            t.add_row(str(i), f"{self._live_mark(state)} {jid}",
                      (e.get("title", "") or "")[:tw], tier_txt, fit_txt, "", "", style=style)
        for j in pending:
            jid = j.get("jobReqId", "")
            if jid in seen:
                continue
            t.add_row("—", f"{env.MARK_PENDING} {jid}", (j.get("title", "") or "")[:tw],
                      "", "", "", "", style=env.ROW_PENDING_STYLE)
        self.query_one("#sc-table-all", Static).update(t)


class FiltersView(VerticalScroll):
    """Read-only audit of every filter in the pipeline and what it costs.

    One section per stage; each row is a filter with its current setting and how many jobs
    it kept vs dropped in the latest scan. Edit/add/delete are visual placeholders."""

    def compose(self) -> ComposeResult:
        with Container(id="fl-funnel", classes="passa-section"):
            yield Static("", id="fl-funnel-body")
        for sid, _title in env.FILTERS_SECTIONS:
            with Container(id=sid, classes="passa-section"):
                yield Static("", id=f"{sid}-body")
                with Horizontal(classes="fl-actions"):
                    yield Button(env.FILTERS_ADD_LABEL, id=f"{sid}-add", classes="fl-add")
                    yield Button(env.FILTERS_EDIT_LABEL, id=f"{sid}-edit", classes="fl-btn")
                    yield Button(env.FILTERS_DEL_LABEL, id=f"{sid}-del", classes="fl-btn")

    def on_mount(self) -> None:
        self.query_one("#fl-funnel").border_title = env.FILTERS_SUMMARY_TITLE
        for sid, title in env.FILTERS_SECTIONS:
            self.query_one(f"#{sid}").border_title = title
        self.refresh_data()

    # ── helpers ──────────────────────────────────────────────────────────────
    def _mark(self, dropped: int, enabled: bool) -> str:
        if not enabled:
            return f"[{env.FILTERS_OFF_COLOR}]{env.FILTERS_OFF_MARK}[/]"
        if dropped:
            return f"[{env.FILTERS_ACTIVE_COLOR}]{env.FILTERS_ACTIVE_MARK}[/]"
        return f"[{env.FILTERS_IDLE_COLOR}]{env.FILTERS_IDLE_MARK}[/]"

    def _table(self, rows) -> RichTable:
        t = ruled_table(env.FILTERS_COLS,
                        [env.FILTERS_NAME_COLOR, env.FILTERS_NAME_COLOR,
                         env.FILTERS_VALUE_COLOR, env.FILTERS_KEPT_COLOR,
                         env.FILTERS_DROP_COLOR],
                        env.PASSA_RESULTS_GRID_COLOR, env.PASSA_RESULTS_HEADER_COLOR, "")
        for name, setting, kept, dropped, enabled in rows:
            k = "" if kept is None else str(kept)
            d = "" if dropped is None else str(dropped)
            t.add_row(self._mark(dropped or 0, enabled), name, setting, k, d)
        return t

    def refresh_data(self) -> None:
        d = load_filters_data()
        f, facts, c = d["filters"], d["facts"], d["counts"]
        rh, gh, fh = d["rule_hits"], d["gate_hits"], d["flag_hits"]

        # ── funnel summary ───────────────────────────────────────────────────
        stages = [("scraped", c["all"], None),
                  ("rule filter", c["rule_pass"], c["rule_rej"]),
                  ("pass A", c["a_pass"], c["a_rej"]),
                  ("pass B", c["b_pass"], c["b_rej"]),
                  ("scored", c["scored"], c["unscored"])]
        peak = max((k for _, k, _ in stages), default=1) or 1
        lines = [f"[{env.FILTERS_VALUE_COLOR}]scan {d['scan']}[/]", ""]
        for label, kept, dropped in stages:
            drop_txt = "" if dropped is None else f"  [{env.FILTERS_DROP_COLOR}]−{dropped}[/]"
            lines.append(f"{label:<14} {bar_markup(kept, peak, env.FILTERS_KEPT_COLOR)} "
                         f"[{env.FILTERS_KEPT_COLOR}]{kept:>3}[/]{drop_txt}")
        self.query_one("#fl-funnel-body", Static).update("\n".join(lines))

        # ── Pass A: rule filters + hard gates ────────────────────────────────
        campuses = f.get("allowedCampuses", [])
        block = f.get("titleBlocklist", [])
        lic = facts.get("drivers_license", "unknown")
        rows_a = [
            ("posting age", f"max {f.get('maxPostingAgeDays','—')} days",
             c["rule_pass"], rh.get("rule:stale", 0), True),
            ("allowed campuses", f"{len(campuses)}: {', '.join(campuses[:3])}"
             + ("…" if len(campuses) > 3 else ""),
             c["rule_pass"], rh.get("rule:campus", 0), bool(campuses)),
            ("title blocklist", f"{len(block)}: {', '.join(block[:3])}"
             + ("…" if len(block) > 3 else ""),
             c["rule_pass"], rh.get("rule:titleblock", 0), bool(block)),
            ("JD present", "required before extraction",
             c["a_pass"], gh.get("jd", 0), True),
            ("driver's licence", f"candidate: {lic}"
             + (f"  ·  {fh.get('license',0)} flagged" if fh.get("license") else ""),
             None, gh.get("license", 0), lic != "unknown"),
            ("federal work-study", f"eligible: {facts.get('federal_work_study_eligible', False)}",
             None, gh.get("fws", 0), True),
            ("other hard gates", "manual review",
             None, gh.get("other", 0), True),
        ]
        self.query_one("#fl-a-body", Static).update(self._table(rows_a))

        # ── Pass B: coverage ─────────────────────────────────────────────────
        thr = f.get("minRequiredCoverage", 0.0)
        cs = d["cov_status"]
        covs = d["covs"]
        below = sum(1 for x in covs if x < env.PASSB_COV_MID)
        rows_b = [
            ("min required coverage", f"≥ {thr}", c["b_pass"], c["b_rej"], float(thr) > 0),
            ("requirement: met", "profile clearly evidences it", cs.get("met", 0), None, True),
            ("requirement: partial", "transferable evidence", cs.get("partial", 0), None, True),
            ("requirement: missing", "no evidence found", None, cs.get("missing", 0), True),
            ("low-coverage jobs", f"< {env.PASSB_COV_MID} coverage", None, below, True),
        ]
        self.query_one("#fl-b-body", Static).update(self._table(rows_b))

        # ── Scoring: bands ───────────────────────────────────────────────────
        fits, tiers = d["fits"], d["tiers"]
        rows_s = [
            ("fit band: strong", f"≥ {env.SCORE_FIT_HIGH}",
             sum(1 for x in fits if x >= env.SCORE_FIT_HIGH), None, True),
            ("fit band: middling", f"{env.SCORE_FIT_MID}–{env.SCORE_FIT_HIGH - 1}",
             sum(1 for x in fits if env.SCORE_FIT_MID <= x < env.SCORE_FIT_HIGH), None, True),
            ("fit band: weak", f"< {env.SCORE_FIT_MID}",
             None, sum(1 for x in fits if x < env.SCORE_FIT_MID), True),
            ("tier 1 · direct match", "project/skill evidence", tiers.get(1, 0), None, True),
            ("tier 2 · STEM support", "grades qualify", tiers.get(2, 0), None, True),
            ("tier 3 · general", "easy to land", tiers.get(3, 0), None, True),
            ("unscored", "model failed to score", None, c["unscored"], True),
        ]
        self.query_one("#fl-s-body", Static).update(self._table(rows_s))


class BulletRow(Vertical):
    """One pending bullet: text + skill tags + tick/redo/cross, plus a hidden inline edit
    panel that redo (↻) reveals with three explicit modes (regenerate / save / refine)."""

    class Action(Message):
        def __init__(self, bullet_id: str, action: str, long: str = "") -> None:
            self.bullet_id = bullet_id
            self.action = action   # "confirm" | "remove" | "regenerate" | "save" | "refine"
            self.long = long
            super().__init__()

    def __init__(self, bullet: dict) -> None:
        super().__init__(id=f"bullet-{bullet['id']}", classes="bullet-row")
        self.bullet = bullet
        self._editing = False

    def compose(self) -> ComposeResult:
        b = self.bullet
        skills = " · ".join(b.get("skills", []))
        warn = f"\n[{env.BULLET_WARN_COLOR}]⚠ {b['warning']}[/]" if b.get("warning") else ""
        text = f"{b.get('long', '')}\n[{env.BULLET_SKILL_COLOR}]{skills}[/]{warn}"
        with Horizontal():
            yield Static(text, classes="bullet-text")
            yield Button(env.BULLET_TICK_LABEL, id=f"bl-tick-{b['id']}",
                        classes="bullet-btn bullet-tick")
            yield Button(env.BULLET_REDO_LABEL, id=f"bl-redo-{b['id']}",
                        classes="bullet-btn bullet-redo")
            yield Button(env.BULLET_CROSS_LABEL, id=f"bl-cross-{b['id']}",
                        classes="bullet-btn bullet-cross")
        with Vertical(id=f"edit-{b['id']}", classes="bullet-edit-panel"):
            yield Input(value=b.get("long", ""), id=f"edit-long-{b['id']}")
            with Horizontal(classes="bullet-edit-actions"):
                yield Button(env.BULLET_REGEN_LABEL, id=f"bl-regen-{b['id']}",
                            classes="bullet-edit-btn")
                yield Button(env.BULLET_SAVE_LABEL, id=f"bl-save-{b['id']}",
                            classes="bullet-edit-btn")
                yield Button(env.BULLET_REFINE_LABEL, id=f"bl-refine-{b['id']}",
                            classes="bullet-edit-btn")
                yield Button(env.BULLET_CANCEL_EDIT_LABEL, id=f"bl-canceledit-{b['id']}",
                            classes="bullet-edit-btn")

    def on_mount(self) -> None:
        self.query_one(f"#edit-{self.bullet['id']}").styles.display = "none"

    def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        bid = event.button.id or ""
        bullet_id = self.bullet["id"]
        if bid.startswith("bl-tick-"):
            self.post_message(self.Action(bullet_id, "confirm"))
        elif bid.startswith("bl-cross-"):
            self.post_message(self.Action(bullet_id, "remove"))
        elif bid.startswith("bl-redo-") or bid.startswith("bl-canceledit-"):
            self._editing = not self._editing
            self.query_one(f"#edit-{bullet_id}").styles.display = (
                "block" if self._editing else "none")
        elif bid.startswith("bl-regen-"):
            self.post_message(self.Action(bullet_id, "regenerate"))
        elif bid.startswith("bl-save-"):
            edited = self.query_one(f"#edit-long-{bullet_id}", Input).value
            self.post_message(self.Action(bullet_id, "save", long=edited))
        elif bid.startswith("bl-refine-"):
            edited = self.query_one(f"#edit-long-{bullet_id}", Input).value
            self.post_message(self.Action(bullet_id, "refine", long=edited))


class ProfileView(RunnableView, VerticalScroll):
    """myProfile.md summary + skills table, and (new) the resume-bullet review workflow:
    run extraction, then tick / redo / cross each candidate bullet below."""

    PREFIX = "bl"
    PASS_KEY = "bullets"
    _pct = 0
    _in = 0
    _out = 0

    def compose(self) -> ComposeResult:
        with Container(id="pf-summary", classes="passa-section"):
            yield Static("", id="pf-stats")
            with VerticalScroll(id="pf-scroll"):
                yield Static("", id="pf-body", classes="pa-mono")

        with Container(id="pf-add", classes="passa-section"):
            yield Static(env.PROFILE_ADD_NOTE, classes="pa-subtle")
            with Horizontal(classes="fl-actions"):
                for key, label in env.PROFILE_ADD_BUTTONS:
                    yield Button(label, id=f"pf-add-{key}", classes="fl-btn")

        with Container(id="pf-json", classes="passa-section"):
            with Horizontal(id="pf-json-row"):
                for fkey, flabel in env.ASSIGN_FIELD_ROWS[1:]:      # input + output only
                    with Container(classes="pa-chip"):
                        yield Static(fkey, classes="pa-chip-label")
                        yield AssignCell(flabel, "profile", fkey, prefix="pfcell")
            with VerticalScroll(id="pf-prompt-scroll"):
                yield Static("", id="pf-prompt", classes="pa-mono")
            with Horizontal(classes="fl-actions"):
                yield Button(env.PROFILE_COPY_LABEL, id="pf-copy", classes="fl-add")

        with Container(id="pf-rag", classes="passa-section"):
            yield Static("\n".join(env.PROFILE_RAG_LINES), id="pf-rag-body")

        with Container(id="pf-skills", classes="passa-section"):
            yield Static("", id="pf-skills-body")

        # ── bullet extraction + review (new) ─────────────────────────────────
        with Collapsible(title=env.BULLET_RUN_TITLE, collapsed=False, id="bl-run",
                         classes="passa-section"):
            with Horizontal(id="bl-run-head"):
                yield Button(env.BULLET_RUN_BTN_LABEL, id="bl-run-btn")
                yield Static("idle", id="bl-status")
                yield Static("idle · press Run to start", id="bl-run-status")
            yield Static("", id="bl-run-job")
            with VerticalScroll(id="bl-run-scroll", classes="run-scroll"):
                yield Static("prompt sent", classes="pa-subtle")
                yield Static(env.BULLET_RUN_IDLE_PROMPT, id="bl-run-prompt", classes="pa-mono")
                yield Static("model output", classes="pa-subtle")
                yield Static(env.BULLET_RUN_IDLE_OUTPUT, id="bl-run-output", classes="pa-mono")

        with Container(id="bl-progress", classes="passa-section"):
            with Horizontal(classes="pa-head"):
                yield Static("progress", classes="pa-head-label")
                yield Static("", id="bl-progress-count", classes="pa-head-count")
            with Container(id="bl-bar"):
                yield Static("", id="bl-bar-fill")
            with Horizontal(id="bl-cards"):
                yield _pa_metric("pending bullets", "0", "pa-in", "bl-card-in")
                yield _pa_metric("stale confirmed", "0", "pa-out", "bl-card-out")
                yield _pa_metric("tok/s", "—", "", "bl-card-tok")
            yield Static("pending vs stale", classes="pa-subtle")
            with Horizontal(id="bl-inout"):
                yield Static("", id="bl-inout-in")
                yield Static("", id="bl-inout-out")

        with Container(id="bl-pending", classes="passa-section"):
            with VerticalScroll(id="bl-pending-list"):
                yield Static(env.BULLET_EMPTY_PENDING, classes="pa-subtle")

        with Container(id="bl-confirmed", classes="passa-section"):
            yield Static(env.BULLET_CONFIRMED_NOTE, classes="pa-subtle")
            yield Static("", id="bl-confirmed-body")

    def on_mount(self) -> None:
        for sid, title in (("pf-summary", env.PROFILE_SEC_SUMMARY),
                           ("pf-add", env.PROFILE_SEC_ADD),
                           ("pf-json", env.PROFILE_SEC_JSON),
                           ("pf-rag", env.PROFILE_SEC_RAG),
                           ("pf-skills", env.PROFILE_SEC_SKILLS),
                           ("bl-progress", env.BULLET_PROGRESS_TITLE),
                           ("bl-pending", env.BULLET_PENDING_TITLE),
                           ("bl-confirmed", env.BULLET_CONFIRMED_TITLE)):
            self.query_one(f"#{sid}").border_title = title
        self.refresh_data()

    def on_resize(self, event) -> None:
        self._draw_bars()

    def _draw_bars(self) -> None:
        try:
            track = self.query_one("#bl-bar")
            row = self.query_one("#bl-inout")
        except Exception:
            return
        tw = track.size.width
        if tw > 0:
            self.query_one("#bl-bar-fill", Static).styles.width = max(0, round(tw * self._pct / 100))
        rw = row.size.width
        if rw > 0:
            total = self._in + self._out
            in_w = rw if total <= 0 else round(rw * self._in / total)
            self.query_one("#bl-inout-in", Static).styles.width = in_w
            self.query_one("#bl-inout-out", Static).styles.width = max(0, rw - in_w)

    def refresh_data(self) -> None:
        d = load_profile_data()
        if not d["exists"]:
            self.query_one("#pf-stats", Static).update(
                f"[{env.PASSA_OUT_COLOR}]myProfile.md not found[/]")
        else:
            self.query_one("#pf-stats", Static).update(
                f"[{env.FILTERS_VALUE_COLOR}]{d['path']}[/]\n"
                f"{len(d['sections'])} sections · {d['words']} words · "
                f"[{env.PASSA_IN_COLOR}]{d['confirmed']} confirmed[/] · "
                f"[{env.PASSA_OUT_COLOR}]{d['gaps']} gaps[/]")
            self.query_one("#pf-body", Static).update(d["text"])
            self.query_one("#pf-prompt", Static).update(
                env.PROFILE_JSON_PROMPT + d["text"][:400] + "\n…")

            peak = max((r["score"] for r in d["skills"]), default=1) or 1
            t = ruled_table(env.PROFILE_SKILL_COLS,
                            [env.PASSA_RESULTS_ID_COLOR, env.FILTERS_VALUE_COLOR,
                             env.PASSA_RESULTS_ID_COLOR, env.PASSA_RESULTS_ID_COLOR],
                            env.PASSA_RESULTS_GRID_COLOR, env.PASSA_RESULTS_HEADER_COLOR,
                            f"skills ({len(d['skills'])}) · relevance from {d['scan']}")
            for r in d["skills"]:
                sc = r["score"]
                color = (env.PROFILE_REL_HIGH_COLOR if sc >= peak * 0.5 else
                         env.PROFILE_REL_MID_COLOR if sc > 0 else env.PROFILE_REL_LOW_COLOR)
                w = env.PROFILE_SKILL_BAR_W
                filled = 0 if peak <= 0 else round(w * sc / peak)
                bar = (f"[{color}]{env.PASSA_GATE_BAR_CHAR * filled}[/]"
                       f"[{env.PASSA_GATE_TRACK_COLOR}]{env.PASSA_GATE_TRACK_CHAR * (w - filled)}[/]")
                t.add_row(r["skill"], r["proof"], str(r["matched"]), f"{bar} {sc}")
            self.query_one("#pf-skills-body", Static).update(t)

        self._refresh_bullets()

    def _refresh_bullets(self) -> None:
        bd = load_bullets_data()
        total = bd.get("totalChunks") or 0
        processed = (bd.get("cachedChunks") or 0) + (bd.get("extractedChunks") or 0)
        status = "done" if (total and processed >= total) else "idle"

        pill = self.query_one("#bl-status", Static)
        pill.update(f" {status} ")
        bg, fg = env.PASSA_STATUS[status]
        pill.styles.background = bg
        pill.styles.color = fg

        pct = int(round(processed / total * 100)) if total else 0
        self.query_one("#bl-progress-count", Static).update(
            f"{processed} / {total} · {pct}%" if total else "—")

        pending = bd["pending"]
        stale_ids = bd.get("staleConfirmed", set())
        self.query_one("#bl-card-in-val", Static).update(str(len(pending)))
        self.query_one("#bl-card-out-val", Static).update(str(len(stale_ids)))
        self._pct, self._in, self._out = pct, len(pending), len(stale_ids)
        self._draw_bars()
        self.call_after_refresh(self._draw_bars)

        # Mounting is async in Textual — run it as a worker (properly awaited, exclusive so a
        # second refresh fired before the first finishes cancels it instead of racing it,
        # which is what caused DuplicateIds when remove/mount were called unawaited).
        self.run_worker(self._rebuild_pending_rows(pending), exclusive=True,
                        group="bullets-rebuild")

        confirmed = bd["confirmed"]
        if confirmed:
            t = ruled_table(["Bullet", "Skills"],
                            [env.BULLET_TEXT_COLOR, env.BULLET_SKILL_COLOR],
                            env.PASSA_RESULTS_GRID_COLOR, env.PASSA_RESULTS_HEADER_COLOR,
                            f"confirmed ({len(confirmed)})")
            for b in confirmed:
                prefix = (f"[{env.BULLET_STALE_COLOR}]{env.BULLET_STALE_NOTE}[/] "
                         if b["id"] in stale_ids else "")
                t.add_row(f"{prefix}{b.get('long', '')}", " · ".join(b.get("skills", [])))
            self.query_one("#bl-confirmed-body", Static).update(t)
        else:
            self.query_one("#bl-confirmed-body", Static).update(env.BULLET_EMPTY_CONFIRMED)

    async def _rebuild_pending_rows(self, pending: list[dict]) -> None:
        container = self.query_one("#bl-pending-list")
        await container.remove_children()
        if pending:
            await container.mount_all([BulletRow(b) for b in pending])
        else:
            await container.mount(Static(env.BULLET_EMPTY_PENDING, classes="pa-subtle"))


class UsageView(VerticalScroll):
    """Plain-English explanation of what the app is doing, with live numbers."""

    def compose(self) -> ComposeResult:
        for sid, _title in env.USAGE_SECTIONS:
            with Container(id=sid, classes="passa-section"):
                yield Static("", id=f"{sid}-body")

    def on_mount(self) -> None:
        for sid, title in env.USAGE_SECTIONS:
            self.query_one(f"#{sid}").border_title = title
        self.refresh_data()

    def refresh_data(self) -> None:
        d = load_filters_data()
        s = load_score_data()
        f, c = d["filters"], d["counts"]
        campuses = ", ".join(f.get("allowedCampuses", [])[:3]) or "—"
        blocked = ", ".join(f.get("titleBlocklist", [])[:3]) or "—"
        avg, top = s["avg_fit"], s["top_fit"]
        vals = {
            "b": f"[{env.USAGE_NUM_COLOR}]{env.USAGE_BULLET}[/]",
            "scan": d["scan"], "n_all": c["all"], "age": f.get("maxPostingAgeDays", "—"),
            "campuses": campuses, "blocked": blocked,
            "n_rule_pass": c["rule_pass"], "n_rule_rej": c["rule_rej"],
            "n_a_pass": c["a_pass"], "n_a_rej": c["a_rej"],
            "thr": f.get("minRequiredCoverage", 0.0),
            "n_b_pass": c["b_pass"], "n_b_rej": c["b_rej"],
            "n_scored": c["scored"],
            "avg_fit": "—" if avg is None else f"{avg:.0f}/100",
            "top_fit": "—" if top is None else f"{int(top)}/100",
        }
        for sid, _title in env.USAGE_SECTIONS:
            body = "\n".join(env.USAGE_BODY.get(sid, []))
            try:
                body = body.format(**vals)
            except Exception:
                pass
            self.query_one(f"#{sid}-body", Static).update(body)


# ─────────────────────────────────────────────────────────────────────────────
# File browser modal
# ─────────────────────────────────────────────────────────────────────────────
class FileBrowserModal(ModalScreen):
    """Modal overlay (dimmed backdrop, centered over the model view) with a directory tree.
    Only the confirm / Cancel buttons dismiss it — clicks on the dimmed backdrop do nothing.

    mode == 'input'  : name field is read-only and shows the selected file's name.
    mode == 'output' : confirm button reads 'Save here'; name field is editable and prefilled
                       with the default output file name (user may rename)."""

    def __init__(self, root: str, title: str, mode: str, default_name: str = "") -> None:
        super().__init__()
        self._root = root
        self._title = title
        self._mode = mode
        self._default_name = default_name
        self._chosen: str | None = None
        self._chosen_dir: str = root

    def compose(self) -> ComposeResult:
        with Horizontal(id="fb-scrim"):
            yield Container(id="fb-left-spacer")
            with Container(id="fb-center"):
                with Vertical(id="fb-dialog"):
                    with Horizontal(id="fb-pathbar"):
                        yield Input(placeholder=env.FB_PATH_PLACEHOLDER, id="fb-path")
                        yield Button("OK", id="fb-ok")
                    yield DirectoryTree(self._root, id="fb-tree")
                    yield Input(
                        id="fb-name",
                        placeholder=env.FB_NAME_PLACEHOLDER,
                        value=(self._default_name if self._mode == "output" else ""),
                        disabled=(self._mode == "input"),
                    )
                    with Horizontal(id="fb-actions"):
                        confirm = env.FB_SAVE_LABEL if self._mode == "output" else env.FB_SELECT_LABEL
                        yield Button(confirm, id="fb-select")
                        yield Button("Cancel", id="fb-cancel")

    def on_mount(self) -> None:
        self.query_one("#fb-dialog").border_title = self._title
        self.query_one(DirectoryTree).focus()

    def on_directory_tree_file_selected(self, event: DirectoryTree.FileSelected) -> None:
        self._chosen = str(event.path)
        self._chosen_dir = str(Path(event.path).parent)
        if self._mode == "input":
            self.query_one("#fb-name", Input).value = Path(event.path).name

    def on_directory_tree_directory_selected(self, event: DirectoryTree.DirectorySelected) -> None:
        self._chosen_dir = str(event.path)
        if self._mode == "input":
            self._chosen = str(event.path)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()  # keep modal buttons from bubbling to the App
        if event.button.id == "fb-select":
            if self._mode == "output":
                name = self.query_one("#fb-name", Input).value.strip() or self._default_name
                self.dismiss(str(Path(self._chosen_dir) / name) if name else None)
            else:
                self.dismiss(self._chosen)
        elif event.button.id == "fb-cancel":
            self.dismiss(None)
        # "fb-ok" is a visual placeholder for now — no action.


# ─────────────────────────────────────────────────────────────────────────────
# App
# ─────────────────────────────────────────────────────────────────────────────
class ApplaiGUI(App):
    CSS = build_css()
    BINDINGS = [
        ("up", "move(-1)", "Up"),
        ("down", "move(1)", "Down"),
        ("q", "quit", "Quit"),
    ]

    selected = reactive(0)
    _pass_running = False
    _pass_cancel = False

    def compose(self) -> ComposeResult:
        with Horizontal():
            with Vertical(id="sidebar") as sidebar:
                sidebar.border_title = env.SIDEBAR_TITLE
                for i, (key, label) in enumerate(env.CELLS):
                    yield TaskCell(key, label, i, is_runall=(key == env.RUNALL_KEY))
            with Container(id="main"):
                with ContentSwitcher(initial="view-model", id="main-switcher"):
                    yield Static("", id="view-generic")
                    yield ModelView(id="view-model")
                    yield PassAView(id="view-passa")
                    yield PassBView(id="view-passb")
                    yield ScoreView(id="view-score")
                    yield FiltersView(id="view-filters")
                    yield ProfileView(id="view-profile")
                    yield UsageView(id="view-usage")

    def on_mount(self) -> None:
        self._refresh()
        self.call_after_refresh(self._relayout_sidebar)

    def on_resize(self, event) -> None:
        self._relayout_sidebar()

    def _relayout_sidebar(self) -> None:
        """Clamp every selector cell to [MIN, MAX] height, then spread ALL remaining space
        into equal gaps — between cells AND at the top/bottom edges — so nothing pools under
        the last ('Run all') cell."""
        try:
            sidebar = self.query_one("#sidebar")
        except Exception:
            return
        n = len(env.CELLS)
        h = sidebar.size.height
        if h <= 0:
            return
        side = env.CELL_GAP
        cell_h = (h - (n + 1) * env.CELL_GAP) // n
        cell_h = max(env.CELL_MIN_HEIGHT, min(cell_h, env.CELL_MAX_HEIGHT))
        gaps = distribute_gaps(max(h - n * cell_h, 0), n + 1)
        sidebar.styles.padding = (gaps[0], side, gaps[-1], side)
        cells = list(self.query(TaskCell))
        for i, cell in enumerate(cells):
            cell.styles.height = cell_h
            cell.styles.margin = (0, 0, gaps[i + 1] if i < n - 1 else 0, 0)

    def action_move(self, delta: int) -> None:
        self.selected = (self.selected + delta) % len(env.CELLS)

    def on_task_cell_selected(self, message: TaskCell.Selected) -> None:
        self.selected = message.index

    def on_assign_cell_open_file_browser(self, message: AssignCell.OpenFileBrowser) -> None:
        cell = message.cell
        mode = cell.field_key  # "input" or "output"
        title = f"{col_label(cell.col_key)} — {mode.capitalize()} file"
        default_name = ""
        if mode == "output":
            defaults = env.ASSIGN_DEFAULTS.get(cell.col_key)
            default_name = defaults["output"] if defaults else ""

        def closed(result: str | None) -> None:
            if result:
                self._set_field(cell.col_key, cell.field_key, Path(result).name, result)

        self.push_screen(FileBrowserModal(browser_root(), title, mode, default_name), closed)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        if bid.startswith("fl-") and bid.split("-")[-1] in ("add", "edit", "del"):
            self.notify(env.FILTERS_EDIT_NOTE, title="Filters", timeout=4)
            return
        if bid.startswith("pf-add-"):
            self.notify(env.PROFILE_ADD_NOTE, title="MyProfile", timeout=4)
            return
        if bid == "pf-copy":
            self.notify(env.PROFILE_COPY_NOTE, title="JSON export", timeout=5)
            return
        if bid == "bl-run-btn":
            self._start_bullet_pass()
            return
        views = {"pa-run-btn": PassAView, "pb-run-btn": PassBView, "sc-run-btn": ScoreView}
        cls = views.get(event.button.id or "")
        if cls is None:
            return
        view = self.query_one(cls)
        if self._pass_running:
            self._pass_cancel = True
            self.notify("Stopping after the current job…", title="Cancel", timeout=3)
            return
        self._start_pass(view)

    def _resolved_path(self, col: str, field: str) -> str | None:
        """The path chosen for this (column, field), or the date-based default."""
        for cell in self.query(AssignCell):
            if cell.col_key == col and cell.field_key == field and cell._path:
                return cell._path
        name = env.ASSIGN_DEFAULTS.get(col, {}).get(field)
        return str(default_scan_dir() / name) if name else None

    def _resolved_model(self, col: str) -> str:
        for cell in self.query(AssignCell):
            if cell.col_key == col and cell.field_key == "model" and "chosen" in cell.classes:
                return str(cell.render())
        return env.ASSIGN_DEFAULTS.get(col, {}).get("model", "")

    def _start_pass(self, view) -> None:
        col = view.PASS_KEY
        in_p = self._resolved_path(col, "input")
        out_p = self._resolved_path(col, "output")
        model = self._resolved_model(col)
        if not in_p or not out_p or not model:
            self.notify("Set model, input and output first (or press D).",
                        title="Missing config", severity="warning", timeout=5)
            return
        self._pass_running = True
        self._pass_cancel = False
        self._run_worker(view, col, in_p, out_p, model)

    @work(thread=True, exclusive=True)
    def _run_worker(self, view, pass_key: str, in_p: str, out_p: str, model: str) -> None:
        """Drive the runner on a thread; marshal every event back onto the UI thread."""
        try:
            for evt in runner.run_pass(pass_key, in_p, out_p, model,
                                       cancel=lambda: self._pass_cancel):
                self.call_from_thread(view.apply_event, evt)
        finally:
            self._pass_running = False
            self._pass_cancel = False

    def _start_bullet_pass(self) -> None:
        """Bullets don't go through the Model view's 4-column assignment grid — the input is
        always myProfile.md and the output is always bullets_checking.json — so this bypasses
        _start_pass()'s AssignCell lookup entirely."""
        view = self.query_one(ProfileView)
        if self._pass_running:
            self._pass_cancel = True
            self.notify("Stopping after the current chunk…", title="Cancel", timeout=3)
            return
        self._pass_running = True
        self._pass_cancel = False
        self._run_bullets_worker(view)

    @work(thread=True, exclusive=True)
    def _run_bullets_worker(self, view) -> None:
        try:
            for evt in runner.run_bullet_pass("myProfile.md", env.BULLET_MODEL_DEFAULT,
                                              cancel=lambda: self._pass_cancel):
                self.call_from_thread(view.apply_event, evt)
        finally:
            self._pass_running = False
            self._pass_cancel = False

    def on_bullet_row_action(self, message: BulletRow.Action) -> None:
        """Tick / redo / cross from a BulletRow. Confirm/remove/save are instant file edits;
        regenerate/refine call the LLM, so those run on a worker thread."""
        view = self.query_one(ProfileView)
        if message.action == "confirm":
            runner.confirm_bullet(message.bullet_id)
            view.refresh_data()
        elif message.action == "remove":
            runner.remove_bullet(message.bullet_id)
            view.refresh_data()
        elif message.action == "save":
            short_guess = message.long[:40]
            runner.save_manual_edit(message.bullet_id, message.long, short_guess)
            view.refresh_data()
        elif message.action in ("regenerate", "refine"):
            if self._pass_running:
                self.notify("Wait for the current run to finish first.",
                           title="Bullets", severity="warning", timeout=4)
                return
            self._run_redo_worker(view, message.bullet_id, message.action, message.long)

    @work(thread=True, exclusive=True)
    def _run_redo_worker(self, view, bullet_id: str, action: str, edited_long: str) -> None:
        try:
            if action == "regenerate":
                runner.regenerate_bullet(bullet_id, env.BULLET_MODEL_DEFAULT)
            else:
                runner.refine_bullet(bullet_id, edited_long, edited_long[:40],
                                     env.BULLET_MODEL_DEFAULT)
        except Exception as e:
            self.call_from_thread(self.notify, f"redo failed: {e}",
                                  title="Bullets", severity="error")
            return
        self.call_from_thread(view.refresh_data)

    def on_dbutton_pressed(self, message: DButton.Pressed) -> None:
        defaults = env.ASSIGN_DEFAULTS.get(message.key)
        if not defaults:
            return
        scan = default_scan_dir()
        self._set_field(message.key, "model", defaults["model"], None)
        self._set_field(message.key, "input", defaults["input"], str(scan / defaults["input"]))
        self._set_field(message.key, "output", defaults["output"], str(scan / defaults["output"]))

    def _set_field(self, col: str, field: str, text: str, path: str | None) -> None:
        """Update EVERY cell bound to this (column, field) — the Model view grid and the
        Pass A config strip stay in sync because they share the same widget + state."""
        for cell in self.query(AssignCell):
            if cell.col_key == col and cell.field_key == field:
                cell.update(text)
                cell.add_class("chosen")
                cell._path = path

    def watch_selected(self, _old: int, _new: int) -> None:
        self._refresh()

    def _refresh(self) -> None:
        for cell in self.query(TaskCell):
            cell.set_class(cell.index == self.selected, "-selected")
        key, label = env.CELLS[self.selected]
        switcher = self.query_one("#main-switcher", ContentSwitcher)
        if key == "model":
            switcher.current = "view-model"
            mv = self.query_one(ModelView)
            mv._did_settle = False
            self.call_after_refresh(mv.relayout)
        elif key == "passA":
            switcher.current = "view-passa"
            self.call_after_refresh(self.query_one(PassAView).refresh_data)
        elif key == "passB":
            switcher.current = "view-passb"
            self.call_after_refresh(self.query_one(PassBView).refresh_data)
        elif key == "score":
            switcher.current = "view-score"
            self.call_after_refresh(self.query_one(ScoreView).refresh_data)
        elif key == "filters":
            switcher.current = "view-filters"
            self.call_after_refresh(self.query_one(FiltersView).refresh_data)
        elif key == "profile":
            switcher.current = "view-profile"
            self.call_after_refresh(self.query_one(ProfileView).refresh_data)
        elif key == "usage":
            switcher.current = "view-usage"
            self.call_after_refresh(self.query_one(UsageView).refresh_data)
        else:
            switcher.current = "view-generic"
            self.query_one("#view-generic", Static).update(env.placeholder(key, label))


if __name__ == "__main__":
    ApplaiGUI().run()
