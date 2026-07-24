"""gui_env.py — every tunable for the applAI terminal GUI lives here.

Edit values in this file and re-run the app; app.py rebuilds its whole layout + theme from
these values. Nothing about sizing or color is hard-coded in app.py.

Sizing is proportional: the sidebar/main split uses Textual `fr` (fraction) units, so it
scales with the window. SIDEBAR_FR=1 and MAIN_FR=7 means the sidebar is 1/(1+7) = 1/8 of the
width and the main view is 7/8. Each sidebar cell takes an equal 1/len(CELLS) of the height.
"""

# ─────────────────────────────────────────────────────────────────────────────
# LAYOUT  (proportions — relative fractions, so they scale with the window)
# ─────────────────────────────────────────────────────────────────────────────
SIDEBAR_FR = 1        # width weight of the left task selector
MAIN_FR = 7           # width weight of the right view  →  1 : 7  ==  1/8 : 7/8

# Padding (in cells) inside the main view.
MAIN_PAD_X = 2
MAIN_PAD_Y = 1

# CELL_GAP = the uniform gap (in terminal cells) AROUND and BETWEEN the 8 boxes. It is
# transparent margin, so the selection color never bleeds into it — the flip stays inside the
# bordered square. CELL_PAD = padding INSIDE each box; keep it 0 so the box hugs its border.
CELL_GAP = 1
CELL_PAD = 0
# Cell height is computed at runtime and CLAMPED to [CELL_MIN_HEIGHT, CELL_MAX_HEIGHT]. All
# remaining vertical space is then spread as EQUAL gaps — between every cell and at the top/
# bottom edges — so the 8 boxes are evenly distributed with no empty space pooling under the
# last cell. A heavy border needs >= 3 rows to show a line of text.
CELL_MIN_HEIGHT = 3
CELL_MAX_HEIGHT = 5

# ─────────────────────────────────────────────────────────────────────────────
# BORDERS   (Textual border styles: "solid","round","heavy","double","thick","tall"...)
# ─────────────────────────────────────────────────────────────────────────────
CELL_BORDER_STYLE = "heavy"
SIDEBAR_BORDER_STYLE = "heavy"
MAIN_BORDER_STYLE = "heavy"
SIDEBAR_TITLE = "TASKS"

# ─────────────────────────────────────────────────────────────────────────────
# SOLARIZED palette (Ethan Schoonover) — the 8 monotones + 8 accents
# ─────────────────────────────────────────────────────────────────────────────
BASE03 = "#002b36"
BASE02 = "#073642"
BASE01 = "#586e75"
BASE00 = "#657b83"
BASE0 = "#839496"
BASE1 = "#93a1a1"
BASE2 = "#eee8d5"
BASE3 = "#fdf6e3"
YELLOW = "#b58900"
ORANGE = "#cb4b16"
RED = "#dc322f"
MAGENTA = "#d33682"
VIOLET = "#6c71c4"
BLUE = "#268bd2"
CYAN = "#2aa198"
GREEN = "#859900"

# ─────────────────────────────────────────────────────────────────────────────
# ROLE COLORS  (which palette entry is used where — tweak these freely)
# ─────────────────────────────────────────────────────────────────────────────
APP_BG = BASE3            # off-white window background
SIDEBAR_BG = BASE3
SIDEBAR_BORDER = BASE00

CELL_BG = BASE2           # light beige cells
CELL_TEXT = BASE01        # dark text
CELL_BORDER = BASE00

SELECTED_BG = BASE01      # greyish when selected
SELECTED_TEXT = BASE3     # light text when selected

RUNALL_BG = CYAN          # teal "run all" cell
RUNALL_TEXT = BASE3
RUNALL_SEL_BG = BASE02    # flipped run-all when selected
RUNALL_SEL_TEXT = CYAN

MAIN_BG = BASE3
MAIN_TEXT = BASE01
MAIN_ACCENT = BLUE        # heading color in the main view
MAIN_BORDER = BASE00

# ─────────────────────────────────────────────────────────────────────────────
# CELLS  — exactly 8 (key, label). The one whose key == RUNALL_KEY is styled teal.
# ─────────────────────────────────────────────────────────────────────────────
CELLS = [
    ("model", "Model"),
    ("passA", "Pass A"),
    ("passB", "Pass B"),
    ("score", "Score"),
    ("ph1", "ph1"),
    ("ph2", "ph2"),
    ("ph3", "ph3"),
    ("runall", "Run all"),
]
RUNALL_KEY = "runall"

# ─────────────────────────────────────────────────────────────────────────────
# PLACEHOLDER text shown in the main view for each task (temporary — real views come later)
# ─────────────────────────────────────────────────────────────────────────────
PLACEHOLDER = {
    "model": "Here you'll choose which local model powers each pass.",
    "passA": "Requirement-extraction options for Pass A will live here.",
    "passB": "Evidence-coverage options for Pass B will live here.",
    "score": "Final tier + fit scoring options will live here.",
    "ph1": "Placeholder task 1.",
    "ph2": "Placeholder task 2.",
    "ph3": "Placeholder task 3.",
    "runall": "This will run the whole pipeline end to end.",
}


def placeholder(key: str, label: str) -> str:
    """Rich-markup message proving task switching works."""
    body = PLACEHOLDER.get(key, "")
    return (
        f"[b]▶  {label}[/b]\n\n"
        f"{body}\n\n"
        f"[dim]Task switching works — you are now on the “{label}” view.[/dim]"
    )


# ═════════════════════════════════════════════════════════════════════════════
# MODEL VIEW  (fills the right pane when the "Model" task is selected)
# ═════════════════════════════════════════════════════════════════════════════
# Three stacked sections, each a bordered box (the borders divide them). Heights use `fr`
# weights so they scale with the window. Set all three to 1 for exact thirds — but note the
# bordered 4x4 grid in section 3 needs a tall terminal at exact thirds, so section 3 is given
# more room by default (sections 1 & 2 are placeholders for now). Tweak freely.
MODEL_SEC1_FR = 1                       # MONITORING height weight
MODEL_SEC2_FR = 1                       # GPU · RUNTIME height weight
MODEL_SEC3_FR = 2                       # PER-PASS ASSIGNMENT height weight
# Padding is applied uniformly: MODEL_SECTION_GAP is the vertical gap BETWEEN sections AND
# between the outer sections and the pane border (so top / between / bottom gaps all match);
# MODEL_OUTER_PAD_X is the left/right inset to the pane border. These only move padding — the
# section fr weights above still set the (window-scaling) heights.
MODEL_SECTION_GAP = 1                   # uniform vertical gap (sections + top/bottom edges)
MODEL_OUTER_PAD_X = 1                   # horizontal inset to the pane border (was 2; halved)
MODEL_SECTION_BORDER_STYLE = "heavy"
MODEL_SECTION_BORDER = BASE00
MODEL_SECTION_BG = BASE3
MODEL_TITLE_COLOR = BLUE                # section border-title color
MODEL_PLACEHOLDER_TEXT = MAIN_TEXT      # color of the S1/S2 placeholder text

MODEL_SEC1_TITLE = "MONITORING"
MODEL_SEC2_TITLE = "GPU · RUNTIME"
MODEL_SEC3_TITLE = "PER-PASS ASSIGNMENT"
MODEL_SEC1_PLACEHOLDER = "Section 1 — live resource monitor  ·  coming soon"
MODEL_SEC2_PLACEHOLDER = "Section 2 — GPU & runtime controls  ·  coming soon"

# ── Section 3: 4 columns (each a separate "table") × 4 cells, equal sizes + uniform gaps,
#    sized exactly like the selector menu (identical widths/heights, computed at runtime). ──
ASSIGN_COLS = [                         # (key, header/step label)
    ("passA", "PASS A"),
    ("passB", "PASS B"),
    ("score", "SCORE"),
    ("ph", "—"),
]
ASSIGN_FIELD_ROWS = [                   # the 3 cells under each column's header (placeholders)
    ("model", "Model  ▾"),
    ("input", "Input file  …"),
    ("output", "Output file  …"),
]
ASSIGN_GAP = 1                          # gap between cells (rows) AND between columns
ASSIGN_PAD = 0                          # inner padding of each cell (0 = fill hugs the border)
ASSIGN_CELL_MIN_H = 3                   # a heavy border needs >= 3 rows to show text
ASSIGN_COL_MIN_W = 8
ASSIGN_BORDER_STYLE = "heavy"
ASSIGN_CELL_BORDER = BASE00
ASSIGN_HEADER_BG = BASE01               # the step-name header cell (row 1)
ASSIGN_HEADER_TEXT = BASE3
ASSIGN_FIELD_BG = BASE2                 # the model / input / output cells
ASSIGN_FIELD_TEXT = BASE01
