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
from datetime import datetime
import json
from pathlib import Path

from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical, Container, VerticalScroll
from textual.message import Message
from textual.reactive import reactive
from textual.screen import ModalScreen
from textual.widgets import (
    Static, ContentSwitcher, DirectoryTree, Input, Button, Collapsible, DataTable,
)

try:                       # works whether run as `python gui/app.py` or `python -m gui.app`
    import gui_env as env
except ModuleNotFoundError:
    from gui import gui_env as env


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

    /* ── model view: three bordered sections dividing the pane ──────────── */
    ModelView {{
        width: 100%; height: 100%;
        padding: {env.MODEL_SECTION_GAP} {env.MODEL_OUTER_PAD_X} 0 {env.MODEL_OUTER_PAD_X};
    }}
    .model-section {{
        width: 100%;
        margin-bottom: {env.MODEL_SECTION_GAP};
        background: {env.MODEL_SECTION_BG};
        border: {env.MODEL_SECTION_BORDER_STYLE} {env.MODEL_SECTION_BORDER};
        border-title-color: {env.MODEL_TITLE_COLOR};
        border-title-align: center;
    }}
    #model-sec1 {{ height: {env.MODEL_SEC1_FR}fr; }}
    #model-sec2 {{ height: {env.MODEL_SEC2_FR}fr; }}
    #model-sec3 {{ height: {env.MODEL_SEC3_FR}fr; }}
    .section-placeholder {{
        width: 100%; height: 100%;
        content-align: center middle; text-align: center;
        color: {env.MODEL_PLACEHOLDER_TEXT};
    }}

    /* ── section 3: locked header row + scrolling field grid ────────────── */
    #assign-header {{ width: 100%; height: auto; }}
    #assign-scroll {{
        width: 100%; height: 1fr;
        overflow-x: hidden;
        scrollbar-size-vertical: 1;
        scrollbar-background: {env.MODEL_SECTION_BG};
        scrollbar-background-hover: {env.MODEL_SECTION_BG};
        scrollbar-color: {env.MODEL_SECTION_BORDER};
        scrollbar-color-hover: {env.MODEL_TITLE_COLOR};
        scrollbar-color-active: {env.MODEL_TITLE_COLOR};
    }}
    #assign-row {{ width: 100%; height: auto; }}
    AssignColumn {{ height: auto; }}               /* width set at runtime for identical columns */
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

    /* ── Pass A view (scrolling stack of bordered sections) ─────────────── */
    PassAView {{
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

    #pa-config-row {{ width: 100%; height: auto; }}
    .pa-chip {{ width: 1fr; height: auto; margin-right: 1; padding: 0 1; background: {env.PASSA_CHIP_BG}; }}
    .pa-chip-label {{ color: {env.PASSA_CHIP_LABEL}; }}
    .pa-chip-value {{ color: {env.PASSA_CHIP_VALUE}; text-style: bold; }}
    #pa-status {{ width: auto; min-width: 11; content-align: center middle; text-align: center; text-style: bold; }}

    .pa-head {{ width: 100%; height: 1; }}
    .pa-head-label {{ width: 1fr; color: {env.MAIN_TEXT}; }}
    .pa-head-count {{ width: auto; text-align: right; text-style: bold; }}
    #pa-bar {{ width: 100%; height: {env.PASSA_BAR_HEIGHT}; background: {env.PASSA_BAR_TRACK}; margin: 1 0; }}
    #pa-bar-fill {{ height: 100%; width: 0%; background: {env.PASSA_BAR_FILL}; }}
    #pa-cards {{ width: 100%; height: auto; margin-bottom: 1; }}
    .pa-card {{ width: 1fr; height: auto; margin-right: 1; padding: 0 1; background: {env.PASSA_CARD_BG}; }}
    .pa-card-label {{ color: {env.PASSA_CARD_LABEL}; }}
    .pa-card-value {{ text-style: bold; color: {env.PASSA_METRIC_COLOR}; }}
    .pa-card-value.pa-in {{ color: {env.PASSA_IN_COLOR}; }}
    .pa-card-value.pa-out {{ color: {env.PASSA_OUT_COLOR}; }}
    .pa-subtle {{ color: {env.PASSA_CHIP_LABEL}; }}
    #pa-inout {{ width: 100%; height: {env.PASSA_INOUT_HEIGHT}; }}
    #pa-inout-in {{ background: {env.PASSA_IN_BG}; color: {env.PASSA_INOUT_TEXT}; content-align: center middle; text-align: center; }}
    #pa-inout-out {{ background: {env.PASSA_OUT_BG}; color: {env.PASSA_INOUT_TEXT}; content-align: center middle; text-align: center; }}

    #pa-run-head {{ width: 100%; height: auto; }}
    #pa-run-btn {{ min-width: 18; margin-right: 2; background: {env.PASSA_RUN_BTN_BG}; color: {env.PASSA_RUN_BTN_TEXT}; }}
    #pa-run-status {{ width: 1fr; content-align: left middle; color: {env.MAIN_TEXT}; }}
    .pa-mono {{ width: 100%; height: auto; background: {env.PASSA_RUN_MONO_BG}; color: {env.PASSA_RUN_MONO_TEXT}; padding: 0 1; margin-bottom: 1; }}

    #pa-results-row {{ width: 100%; height: auto; }}
    .pa-table {{
        width: 1fr; height: {env.PASSA_TABLE_HEIGHT}; margin-right: 1;
        border: round {env.PASSA_TABLE_BORDER};
        background: {env.PASSA_TABLE_BG}; color: {env.PASSA_TABLE_TEXT};
    }}
    .pa-table > .datatable--header {{ background: {env.PASSA_TABLE_HEADER_BG}; color: {env.PASSA_TABLE_HEADER_TEXT}; text-style: bold; }}
    .pa-table > .datatable--odd-row {{ background: {env.PASSA_TABLE_ROW_ODD}; }}
    .pa-table > .datatable--even-row {{ background: {env.PASSA_TABLE_ROW_EVEN}; }}
    .pa-table > .datatable--cursor {{ background: {env.PASSA_TABLE_CURSOR_BG}; color: {env.PASSA_TABLE_CURSOR_TEXT}; }}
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
    """jobs/scan_<today> — where the pipeline reads/writes by default."""
    return project_root() / env.FILE_BROWSER_ROOT / datetime.now().strftime(env.SCAN_DIR_FMT)


def col_label(key: str) -> str:
    for k, label in env.ASSIGN_COLS:
        if k == key:
            return label
    return key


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

    def __init__(self, text: str, col_key: str, field_key: str) -> None:
        super().__init__(text, id=f"acell-{col_key}-{field_key}")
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


class ModelView(Vertical):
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
            with VerticalScroll(id="assign-scroll"):
                with Horizontal(id="assign-row"):
                    for key, label in env.ASSIGN_COLS:
                        yield AssignColumn(key, label)

    def on_mount(self) -> None:
        self.query_one("#model-sec1").border_title = env.MODEL_SEC1_TITLE
        self.query_one("#model-sec2").border_title = env.MODEL_SEC2_TITLE
        self.query_one("#model-sec3").border_title = env.MODEL_SEC3_TITLE
        self._did_settle = False
        self.call_after_refresh(self.relayout_grid)

    def on_resize(self, event) -> None:
        self._did_settle = False
        self.relayout_grid()

    def relayout_grid(self) -> None:
        """Identical column widths + cell heights. The header row is locked above a scrolling
        field grid; cell height fills section 3 when there's room and clamps to the minimum
        (scrolling the fields) when the window is short. The header is right-padded to match
        the scroll's scrollbar gutter so headers stay aligned with the columns."""
        try:
            sec = self.query_one("#model-sec3")
            header = self.query_one("#assign-header")
            scroll = self.query_one("#assign-scroll")
            row = self.query_one("#assign-row")
        except Exception:
            return
        cols = list(self.query(AssignColumn))
        hcells = list(self.query(HeaderCell))
        if not cols or scroll.content_size.width <= 0 or sec.content_size.height <= 0:
            return
        cg, rg = env.ASSIGN_COL_GAP, env.ASSIGN_ROW_GAP
        nc = len(cols)
        nr = 1 + len(env.ASSIGN_FIELD_ROWS)  # header + field rows
        # Base column width on the TIGHTER of the header row / scroll viewport widths so the
        # header cells fit exactly and stay aligned with the columns whether or not the field
        # grid is showing a scrollbar (the wider one just keeps a hair of trailing space).
        avail = min(header.size.width, scroll.content_size.width)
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
def _pa_chip(label: str, value: str, vid: str) -> Container:
    return Container(
        Static(label, classes="pa-chip-label"),
        Static(value, classes="pa-chip-value", id=vid),
        classes="pa-chip",
    )


def _pa_metric(label: str, value: str, value_cls: str, cid: str) -> Container:
    return Container(
        Static(label, classes="pa-card-label"),
        Static(value, classes=f"pa-card-value {value_cls}".strip(), id=f"{cid}-val"),
        classes="pa-card", id=cid,
    )


class PassAView(VerticalScroll):
    _pct = 0
    _in = 0
    _out = 0

    def compose(self) -> ComposeResult:
        with Container(id="pa-config", classes="passa-section"):
            with Horizontal(id="pa-config-row"):
                yield _pa_chip("model", "…", "pa-cfg-model")
                yield _pa_chip("input", "…", "pa-cfg-input")
                yield _pa_chip("output", "…", "pa-cfg-output")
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
            yield Static("prompt sent", classes="pa-subtle")
            yield Static(env.PASSA_RUN_IDLE_PROMPT, id="pa-run-prompt", classes="pa-mono")
            yield Static("model output", classes="pa-subtle")
            yield Static(env.PASSA_RUN_IDLE_OUTPUT, id="pa-run-output", classes="pa-mono")

        with Container(id="pa-results", classes="passa-section"):
            with Horizontal(id="pa-results-row"):
                yield DataTable(id="pa-table-scan", classes="pa-table")
                yield DataTable(id="pa-table-in", classes="pa-table")
                yield DataTable(id="pa-table-out", classes="pa-table")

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

    def _cfg(self, field: str) -> str:
        default = env.ASSIGN_DEFAULTS.get("passA", {}).get(field, "—")
        try:
            cell = self.app.query_one(f"#acell-passA-{field}", AssignCell)
            if "chosen" in cell.classes:
                return str(cell.render())
        except Exception:
            pass
        return default

    def _gate_markup(self, gates: dict) -> str:
        if not gates:
            return f"[{env.PASSA_GATE_OK_COLOR}]no jobs dropped by hard gates[/]"
        lines = []
        for label, (drop, flag) in gates.items():
            lines.append(
                f"{label:<20}  ·  [{env.PASSA_GATE_DROPPED_COLOR}]dropped {drop}[/]"
                f"  ·  [{env.PASSA_GATE_FLAG_COLOR}]flagged {flag}[/]"
            )
        return "\n".join(lines)

    def _fill_table(self, sel, cols, rows, title_color, title, count) -> None:
        t = self.query_one(sel, DataTable)
        t.clear(columns=True)
        t.zebra_stripes = True
        t.cursor_type = "row"
        t.add_columns(*cols)
        for r in rows:
            t.add_row(*r)
        t.border_title = f"{title} ({count})"
        t.styles.border_title_color = title_color

    def refresh_data(self) -> None:
        d = load_passa_data()
        total = len(d["to_scan"]) or (len(d["passed"]) + len(d["rejected"]))
        in_, out = len(d["passed"]), len(d["rejected"])
        processed = in_ + out
        pct = int(round(processed / total * 100)) if total else 0
        status = "done" if (processed and processed >= total) else ("running" if processed else "idle")

        self.query_one("#pa-cfg-model", Static).update(self._cfg("model"))
        self.query_one("#pa-cfg-input", Static).update(self._cfg("input"))
        self.query_one("#pa-cfg-output", Static).update(self._cfg("output"))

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

        self._fill_table("#pa-table-scan", ("ReqId", "Title"),
                         [(j.get("jobReqId", ""), (j.get("title", "") or "")[:22]) for j in d["to_scan"]],
                         env.PASSA_TABLE_TITLE_SCAN, "to scan", len(d["to_scan"]))
        self._fill_table("#pa-table-in", ("ReqId", "Title"),
                         [(j.get("jobReqId", ""), (j.get("title", "") or "")[:22]) for j in d["passed"]],
                         env.PASSA_TABLE_TITLE_IN, "filtered in", in_)
        self._fill_table("#pa-table-out", ("ReqId", "Reason"),
                         [(j.get("jobReqId", ""), (j.get("detail") or j.get("rejectedBy", "") or "")[:22]) for j in d["rejected"]],
                         env.PASSA_TABLE_TITLE_OUT, "filtered out", out)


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
                cell.update(Path(result).name)
                cell.add_class("chosen")
                cell._path = result

        self.push_screen(FileBrowserModal(browser_root(), title, mode, default_name), closed)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "pa-run-btn":
            self.notify("Pass A run wiring comes next — live progress will stream here.",
                        title="Run Pass A", timeout=4)

    def on_dbutton_pressed(self, message: DButton.Pressed) -> None:
        defaults = env.ASSIGN_DEFAULTS.get(message.key)
        if not defaults:
            return
        scan = default_scan_dir()
        self._set_field(message.key, "model", defaults["model"], None)
        self._set_field(message.key, "input", defaults["input"], str(scan / defaults["input"]))
        self._set_field(message.key, "output", defaults["output"], str(scan / defaults["output"]))

    def _set_field(self, col: str, field: str, text: str, path: str | None) -> None:
        try:
            cell = self.query_one(f"#acell-{col}-{field}", AssignCell)
        except Exception:
            return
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
            self.call_after_refresh(mv.relayout_grid)
        elif key == "passA":
            switcher.current = "view-passa"
            self.call_after_refresh(self.query_one(PassAView).refresh_data)
        else:
            switcher.current = "view-generic"
            self.query_one("#view-generic", Static).update(env.placeholder(key, label))


if __name__ == "__main__":
    ApplaiGUI().run()
