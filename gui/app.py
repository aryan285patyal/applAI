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

from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical, Container, VerticalScroll
from textual.message import Message
from textual.reactive import reactive
from textual.widgets import Static, ContentSwitcher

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
    /* section 3 scrolls vertically when the grid is taller than its (equal-third) height */
    #model-sec3 {{
        height: {env.MODEL_SEC3_FR}fr;
        overflow-x: hidden;
        scrollbar-size-vertical: 1;
        scrollbar-background: {env.MODEL_SECTION_BG};
        scrollbar-background-hover: {env.MODEL_SECTION_BG};
        scrollbar-color: {env.MODEL_SECTION_BORDER};
        scrollbar-color-hover: {env.MODEL_TITLE_COLOR};
        scrollbar-color-active: {env.MODEL_TITLE_COLOR};
    }}
    .section-placeholder {{
        width: 100%; height: 100%;
        content-align: center middle; text-align: center;
        color: {env.MODEL_PLACEHOLDER_TEXT};
    }}

    /* ── section 3: 4 separate column "tables", each 4 equal cells ──────── */
    #assign-row {{ width: 100%; height: auto; }}   /* auto so it can overflow -> scroll */
    AssignColumn {{ height: auto; }}               /* width set at runtime for identical columns */
    AssignCell {{
        width: 100%;                               /* height set at runtime for identical cells  */
        margin-bottom: {env.ASSIGN_ROW_GAP};
        padding: {env.ASSIGN_PAD};
        content-align: center middle;
        text-align: center;
        border: {env.ASSIGN_BORDER_STYLE} {env.ASSIGN_CELL_BORDER};
    }}
    AssignCell.header {{ background: {env.ASSIGN_HEADER_BG}; color: {env.ASSIGN_HEADER_TEXT}; text-style: bold; }}
    AssignCell.field  {{ background: {env.ASSIGN_FIELD_BG};  color: {env.ASSIGN_FIELD_TEXT}; }}
    """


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
    def __init__(self, text: str, role: str) -> None:
        super().__init__(text)
        self.add_class(role)  # "header" or "field"


class AssignColumn(Vertical):
    def __init__(self, key: str, label: str) -> None:
        super().__init__(id=f"col-{key}")
        self.key_ = key
        self.label_ = label

    def compose(self) -> ComposeResult:
        yield AssignCell(self.label_, "header")
        for _rkey, rlabel in env.ASSIGN_FIELD_ROWS:
            yield AssignCell(rlabel, "field")


class ModelView(Vertical):
    _did_settle = False

    def compose(self) -> ComposeResult:
        with Container(id="model-sec1", classes="model-section"):
            yield Static(env.MODEL_SEC1_PLACEHOLDER, classes="section-placeholder")
        with Container(id="model-sec2", classes="model-section"):
            yield Static(env.MODEL_SEC2_PLACEHOLDER, classes="section-placeholder")
        with VerticalScroll(id="model-sec3", classes="model-section"):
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
        """Equalize the 4 column widths and the cell heights. Cell height fills section 3's
        viewport when there is room; when the window is too short it clamps to the minimum and
        the section scrolls vertically instead. A second settling pass lets the column widths
        account for the scrollbar if it appears."""
        try:
            sec = self.query_one("#model-sec3")
            row = self.query_one("#assign-row")
        except Exception:
            return
        cols = list(self.query(AssignColumn))
        if not cols or row.size.width <= 0 or sec.content_size.height <= 0:
            return
        cg, rg = env.ASSIGN_COL_GAP, env.ASSIGN_ROW_GAP
        nc = len(cols)
        nr = 1 + len(env.ASSIGN_FIELD_ROWS)  # header + field rows
        col_w = equal_slots(row.size.width, nc, cg, env.ASSIGN_COL_MIN_W)
        cell_h = equal_slots(sec.content_size.height, nr, rg, env.ASSIGN_CELL_MIN_H)
        row.styles.padding = (0, 0, 0, cg)  # left edge gap; columns carry margin-right
        for col in cols:
            col.styles.width = col_w
            col.styles.margin = (0, cg, 0, 0)   # gap between columns
            col.styles.padding = (rg, 0, 0, 0)  # small top inset; cells carry margin-bottom
            for cell in col.query(AssignCell):
                cell.styles.height = cell_h
        if not self._did_settle:
            self._did_settle = True
            self.call_after_refresh(self.relayout_grid)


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
        # n+1 gaps (top edge, n-1 between, bottom edge); spread all slack evenly across them.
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
        else:
            switcher.current = "view-generic"
            self.query_one("#view-generic", Static).update(env.placeholder(key, label))


if __name__ == "__main__":
    ApplaiGUI().run()
