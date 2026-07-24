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

from datetime import datetime
from pathlib import Path

from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical, Container, VerticalScroll
from textual.message import Message
from textual.reactive import reactive
from textual.screen import ModalScreen
from textual.widgets import Static, ContentSwitcher, DirectoryTree, Input, Button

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
        else:
            switcher.current = "view-generic"
            self.query_one("#view-generic", Static).update(env.placeholder(key, label))


if __name__ == "__main__":
    ApplaiGUI().run()
