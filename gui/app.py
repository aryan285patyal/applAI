"""applAI terminal GUI (Textual).

A mouse- and keyboard-driven TUI: a VS-Code-explorer-style task selector on the left
(1/8 width, full height, 8 bordered cells) and a view pane on the right (7/8 width) that,
for now, shows a placeholder proving task switching works.

Everything about sizing and color comes from gui_env.py — this file only wires it together.

Run:  uv run python gui/app.py      (or:  python gui/app.py)
Keys: ↑/↓ move selection · click a cell to select it · q quits.
"""

from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical, Container
from textual.message import Message
from textual.reactive import reactive
from textual.widgets import Static

try:                       # works whether run as `python gui/app.py` or `python -m gui.app`
    import gui_env as env
except ModuleNotFoundError:
    from gui import gui_env as env


def build_css() -> str:
    """Assemble the whole stylesheet from gui_env values (so every knob is in one file)."""
    return f"""
    Screen {{
        background: {env.APP_BG};
        layout: horizontal;
    }}

    #sidebar {{
        width: {env.SIDEBAR_FR}fr;
        height: 100%;
        background: {env.SIDEBAR_BG};
        border-right: {env.SIDEBAR_BORDER_STYLE} {env.SIDEBAR_BORDER};
    }}

    TaskCell {{
        width: 100%;
        margin-bottom: {env.CELL_GAP};
        padding: {env.CELL_PAD};
        content-align: center middle;
        text-align: center;
        color: {env.CELL_TEXT};
        background: {env.CELL_BG};
        border: {env.CELL_BORDER_STYLE} {env.CELL_BORDER};
    }}
    TaskCell:hover {{
        text-style: bold;
    }}
    TaskCell.-selected {{
        color: {env.SELECTED_TEXT};
        background: {env.SELECTED_BG};
        text-style: bold;
    }}
    TaskCell.runall {{
        color: {env.RUNALL_TEXT};
        background: {env.RUNALL_BG};
        text-style: bold;
    }}
    TaskCell.runall.-selected {{
        color: {env.RUNALL_SEL_TEXT};
        background: {env.RUNALL_SEL_BG};
    }}

    #main {{
        width: {env.MAIN_FR}fr;
        height: 100%;
        background: {env.MAIN_BG};
        color: {env.MAIN_TEXT};
        border: {env.MAIN_BORDER_STYLE} {env.MAIN_BORDER};
        padding: {env.MAIN_PAD_Y} {env.MAIN_PAD_X};
    }}
    #main-view {{
        width: 100%;
        height: 100%;
        content-align: center middle;
        text-align: center;
        color: {env.MAIN_TEXT};
    }}
    """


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
                yield Static("", id="main-view")

    def on_mount(self) -> None:
        self._refresh()
        self.call_after_refresh(self._relayout)

    def on_resize(self, event) -> None:
        self._relayout()

    def _relayout(self) -> None:
        """Force all 8 cells to one identical integer height and center the stack, so the
        sidebar height is divided equally no matter the window size."""
        try:
            sidebar = self.query_one("#sidebar")
        except Exception:
            return
        n = len(env.CELLS)
        g = env.CELL_GAP
        h = sidebar.size.height
        cell_h = max((h - (n + 1) * g) // n, env.CELL_MIN_HEIGHT)
        leftover = max(h - (n * cell_h + n * g), 0)
        top = max(leftover // 2, g)
        sidebar.styles.padding = (top, g, 0, g)
        for cell in self.query(TaskCell):
            cell.styles.height = cell_h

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
        self.query_one("#main-view", Static).update(env.placeholder(key, label))


if __name__ == "__main__":
    ApplaiGUI().run()
