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
MAIN_PAD_X = 1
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
    ("filters", "Filters"),
    ("profile", "MyProfile"),
    ("usage", "Usage"),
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
# The whole model view scrolls (like the Pass A view). The 3 sections are divided EVENLY —
# each gets the same height, at least MODEL_SECTION_MIN_H (enough for section 3's grid) and
# growing to fill 1/3 of the pane when there is room. If 3 equal sections don't fit, the page
# scrolls. There is no separate section-3 scroll anymore.
MODEL_SECTION_MIN_H = 14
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
ASSIGN_COL_GAP = 1                      # horizontal gap between the 4 columns
ASSIGN_ROW_GAP = 0                      # vertical gap between cells within a column (reduced)
ASSIGN_PAD = 0                          # inner padding of each cell (0 = fill hugs the border)
ASSIGN_CELL_MIN_H = 3                   # a heavy border needs >= 3 rows to show text
ASSIGN_COL_MIN_W = 6
ASSIGN_BORDER_STYLE = "heavy"
ASSIGN_CELL_BORDER = BASE00
ASSIGN_HEADER_BG = BASE01               # the step-name header cell (row 1)
ASSIGN_HEADER_TEXT = BASE3
ASSIGN_FIELD_BG = BASE2                 # the model / input / output cells
ASSIGN_FIELD_TEXT = BASE01
ASSIGN_CHOSEN_TEXT = BLUE               # text color of an Input/Output cell once a path is set

# The header (title) row stays locked while the field cells scroll. Each header is split into
# a title (ASSIGN_TITLE_FR) and a "D" default button (ASSIGN_DBTN_FR) = 4/5 : 1/5.
ASSIGN_TITLE_FR = 4
ASSIGN_DBTN_FR = 1
ASSIGN_DBTN_LABEL = "D"
ASSIGN_DBTN_BG = BASE03
ASSIGN_DBTN_TEXT = CYAN
ASSIGN_DBTN_BG_HOVER = CYAN
ASSIGN_DBTN_TEXT_HOVER = BASE03

# The "D" button fills a column's fields with these defaults. File names resolve inside the
# current scan folder jobs/scan_<date> (SCAN_DIR_FMT). Model strings should match scripts/llm.py.
SCAN_DIR_FMT = "scan_%Y-%m-%d"
ASSIGN_DEFAULTS = {
    "passA": {"model": "qwen3:30b-a3b-instruct-2507-q4_K_M",
              "input": "filter_script_passed_jobs.json",
              "output": "filter_A_passed_jobs.json"},
    "passB": {"model": "gemma4:26b",
              "input": "filter_A_passed_jobs.json",
              "output": "filter_B_passed_jobs.json"},
    "score": {"model": "gemma4:26b",
              "input": "filter_B_passed_jobs.json",
              "output": "filtered_jobs.json"},
}

# ── File-browser modal (opens when an Input/Output cell is clicked) ──────────
FILE_BROWSER_ROOT = "jobs"              # default folder to open, relative to the project root
FB_PATH_PLACEHOLDER = "enter path here"
FB_TITLE = "SELECT FILE"
FB_WIDTH_PCT = 70                       # dialog size as a % of the model-view area (scales)
FB_HEIGHT_PCT = 80
FB_PAD = 1                              # inner padding of the dialog box
FB_BORDER_STYLE = "double"
FB_BORDER = BASE01
FB_TITLE_COLOR = BLUE
FB_DIALOG_BG = BASE3                    # opaque box background (sits over the dim scrim)
FB_SCRIM_COLOR = BASE03                 # tint/dim drawn behind the dialog (approximates blur)
FB_SCRIM_OPACITY = "55%"
FB_TREE_BG = BASE2
FB_TREE_TEXT = BASE01
FB_TREE_BORDER_STYLE = "round"
FB_TREE_BORDER = BASE00
FB_INPUT_BG = BASE2
FB_INPUT_TEXT = BASE01
FB_SELECT_BG = CYAN                     # Select button (teal, like Run all)
FB_SELECT_TEXT = BASE3
FB_CANCEL_BG = BASE01                   # Cancel button (muted)
FB_CANCEL_TEXT = BASE3
FB_OK_BG = BLUE                         # the placeholder OK button next to the path input
FB_OK_TEXT = BASE3
FB_SELECT_LABEL = "Select"              # confirm button label, input mode
FB_SAVE_LABEL = "Save here"             # confirm button label, output mode
FB_NAME_PLACEHOLDER = "selected file"   # the name field below the tree (input mode = read-only)
FB_NAME_BG = BASE2
FB_NAME_TEXT = BASE01


# ═════════════════════════════════════════════════════════════════════════════
# PASS A VIEW  (right pane when the "Pass A" task is selected)
# ═════════════════════════════════════════════════════════════════════════════
# The whole view scrolls; each section is a bordered, titled box (auto height).
PASSA_SECTION_GAP = 1
PASSA_OUTER_PAD_X = 1
PASSA_SECTION_BORDER_STYLE = "heavy"
PASSA_SECTION_BORDER = BASE00
PASSA_SECTION_BG = BASE3
PASSA_TITLE_COLOR = BLUE

PASSA_CONFIG_TITLE = "CONFIG"
PASSA_PROGRESS_TITLE = "PROGRESS"
PASSA_GATES_TITLE = "GATE LEDGER"
PASSA_RUN_TITLE = "Run Pass A — live detail"
PASSA_RESULTS_TITLE = "RESULTS"

# Config chips (echo the Pass A column from the Model view)
PASSA_CHIP_BG = BASE2
PASSA_CHIP_LABEL = BASE00
PASSA_CHIP_VALUE = BASE01

# Status pill: state -> (background, text)
PASSA_STATUS = {
    "idle": (BASE01, BASE3),
    "running": (CYAN, BASE03),
    "done": (GREEN, BASE03),
    "error": (RED, BASE3),
}

# Progress bar + metric cards
PASSA_BAR_HEIGHT = 1
PASSA_BAR_TRACK = BASE2
PASSA_BAR_FILL = CYAN
PASSA_CARD_BG = BASE2
PASSA_CARD_LABEL = BASE00
PASSA_IN_COLOR = GREEN
PASSA_OUT_COLOR = RED
PASSA_METRIC_COLOR = BASE01

# In-vs-out bar
PASSA_INOUT_HEIGHT = 1
PASSA_IN_BG = GREEN
PASSA_OUT_BG = RED
PASSA_INOUT_TEXT = BASE03

# Gate ledger — block-char bar charts ("hackerish": solid bar + dim track)
PASSA_GATE_DROPPED_COLOR = RED
PASSA_GATE_FLAG_COLOR = YELLOW
PASSA_GATE_OK_COLOR = GREEN
PASSA_GATE_BAR_CHAR = "█"               # filled cell
PASSA_GATE_TRACK_CHAR = "·"             # empty cell (dim dotted track)
PASSA_GATE_BAR_WIDTH = 26               # bar length in cells
PASSA_GATE_LABEL_WIDTH = 20
PASSA_GATE_TRACK_COLOR = BASE00

# Run panel
PASSA_RUN_BTN_BG = CYAN
PASSA_RUN_BTN_TEXT = BASE03
PASSA_RUN_BTN_LABEL = "▶  Run Pass A"
PASSA_RUN_MONO_BG = BASE2
PASSA_RUN_MONO_TEXT = BASE01
PASSA_RUN_IDLE_JOB = "— idle —"
PASSA_RUN_IDLE_PROMPT = "(the prompt sent to the model streams here while Pass A runs)"
PASSA_RUN_IDLE_OUTPUT = "(the model's JSON output streams here, token by token)"

# Results tables
PASSA_TABLE_HEIGHT = 12
PASSA_TABLE_BORDER = BASE00
PASSA_TABLE_BG = BASE3
PASSA_TABLE_TEXT = BASE01
PASSA_TABLE_HEADER_BG = BASE01
PASSA_TABLE_HEADER_TEXT = BASE3
PASSA_TABLE_ROW_ODD = BASE2
PASSA_TABLE_ROW_EVEN = BASE3
PASSA_TABLE_CURSOR_BG = BLUE
PASSA_TABLE_CURSOR_TEXT = BASE3
PASSA_TABLE_TITLE_IN = GREEN
PASSA_TABLE_TITLE_OUT = RED
PASSA_TABLE_TITLE_SCAN = BASE01
# Single results table: ReqId · Title · In (why it passed) · Out (why it was dropped)
# Rendered as a Rich table with ruled lines so every cell border is visible.
PASSA_RESULTS_COLS = ["ReqId", "Title", "In", "Out"]
PASSA_RESULTS_TABLE_TITLE = "all jobs"
PASSA_RESULTS_TITLE_WIDTH = 26          # truncate long job titles to keep columns readable
PASSA_RESULTS_FACTOR_SEP = ", "
PASSA_RESULTS_GRID_COLOR = BASE00       # the cell-border grid lines
PASSA_RESULTS_HEADER_COLOR = BLUE
PASSA_RESULTS_ID_COLOR = BASE01
PASSA_RESULTS_TITLE_COLOR = BASE01
PASSA_RESULTS_IN_COLOR = GREEN          # solarized green — filtered IN
PASSA_RESULTS_OUT_COLOR = RED           # solarized red   — filtered OUT


# ═════════════════════════════════════════════════════════════════════════════
# PASS B VIEW  (evidence coverage — mirrors the Pass A layout)
# ═════════════════════════════════════════════════════════════════════════════
PASSB_CONFIG_TITLE = "CONFIG"
PASSB_PROGRESS_TITLE = "PROGRESS"
PASSB_LEDGER_TITLE = "COVERAGE LEDGER"
PASSB_RUN_TITLE = "Run Pass B — live detail"
PASSB_RESULTS_TITLE = "RESULTS"
PASSB_RUN_BTN_LABEL = "▶  Run Pass B"
PASSB_RUN_IDLE_PROMPT = "(the coverage prompt sent to the model streams here while Pass B runs)"
PASSB_RUN_IDLE_OUTPUT = "(per-requirement met/partial/missing + evidence stream here)"

# Coverage status colors (met / partial / missing)
PASSB_MET_COLOR = GREEN
PASSB_PARTIAL_COLOR = YELLOW
PASSB_MISSING_COLOR = RED
PASSB_COV_LABEL_WIDTH = 10
PASSB_HIST_LABEL_WIDTH = 10
PASSB_HIST_BUCKETS = [(0.0, 0.2), (0.2, 0.4), (0.4, 0.6), (0.6, 0.8), (0.8, 1.01)]
PASSB_HIST_COLOR = CYAN

# Results table
PASSB_RESULTS_COLS = ["ReqId", "Title", "Cov", "In", "Out"]
PASSB_RESULTS_TABLE_TITLE = "all jobs"
PASSB_COV_HIGH = 0.6                    # coverage >= this renders green
PASSB_COV_MID = 0.35                    # >= this renders yellow, below renders red


# ═════════════════════════════════════════════════════════════════════════════
# SCORE VIEW  (final tier + fit scoring — mirrors the Pass A / Pass B layout)
# ═════════════════════════════════════════════════════════════════════════════
SCORE_CONFIG_TITLE = "CONFIG"
SCORE_PROGRESS_TITLE = "PROGRESS"
SCORE_LEDGER_TITLE = "SCORE LEDGER"
SCORE_RUN_TITLE = "Run Score — live detail"
SCORE_RESULTS_TITLE = "RESULTS  ·  shortlist"
SCORE_RUN_BTN_LABEL = "▶  Run Score"
SCORE_RUN_IDLE_PROMPT = "(the rubric + profile + coverage table sent to the model streams here)"
SCORE_RUN_IDLE_OUTPUT = "(tier, fitScore, reason, matched/missing skills stream here)"

# Tier colors — 1 = direct match, 2 = STEM academic support, 3 = general/easy
SCORE_TIER_COLORS = {1: GREEN, 2: CYAN, 3: BLUE}
SCORE_TIER_LABELS = {1: "tier 1  direct match", 2: "tier 2  STEM support", 3: "tier 3  general"}
SCORE_TIER_LABEL_WIDTH = 22

# fitScore histogram buckets + banding
SCORE_HIST_BUCKETS = [(0, 20), (20, 40), (40, 60), (60, 80), (80, 101)]
SCORE_HIST_LABEL_WIDTH = 10
SCORE_HIST_COLOR = VIOLET
SCORE_FIT_HIGH = 60                     # >= renders green
SCORE_FIT_MID = 35                      # >= renders yellow, below renders red
SCORE_FIT_BAR_WIDTH = 10                # inline mini-bar next to each fit number

# Results table
SCORE_RESULTS_COLS = ["#", "ReqId", "Title", "Tier", "Fit", "In", "Out"]
SCORE_RESULTS_TABLE_TITLE = "ranked shortlist"
SCORE_TOP_N_HIGHLIGHT = 3               # rows above this rank get a bold marker

# ── Live run panel (streaming) ───────────────────────────────────────────────
RUN_PROMPT_CHARS = 600                  # tail of the prompt shown in the run panel
RUN_OUTPUT_CHARS = 600                  # tail of the streamed model output shown

# ── Live-run affordances: scrollable run panel, spinner, live row colors ─────
RUN_PANEL_HEIGHT = 12                   # rows of the scrollable prompt/output area
RUN_FOLLOW_SLACK = 1                    # treat "within N rows of the bottom" as pinned

SPINNER_FRAMES = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"          # revolving marker for whatever is processing now
SPINNER_INTERVAL = 0.12                 # seconds per frame
MARK_DONE = "✓"
MARK_FAIL = "✗"
MARK_PENDING = "·"

# Whole-row styles for the live results tables (Rich "fg on bg" strings).
# Text is deliberately high-contrast against each fill.
ROW_PENDING_STYLE = BASE00                      # not scanned yet
ROW_RUNNING_STYLE = f"bold {BASE3} on {BLUE}"   # currently being processed
ROW_IN_STYLE = f"bold {BASE03} on {GREEN}"      # filtered in
ROW_OUT_STYLE = f"bold {BASE3} on {RED}"        # filtered out
ROW_MID_STYLE = f"bold {BASE03} on {YELLOW}"    # middling coverage / fit


# ═════════════════════════════════════════════════════════════════════════════
# FILTERS VIEW  (read-only audit of every filter and what it costs)
# ═════════════════════════════════════════════════════════════════════════════
FILTERS_SECTIONS = [                    # (id, border title)
    ("fl-a", "PASS A  ·  rule filters + hard gates"),
    ("fl-b", "PASS B  ·  coverage filters"),
    ("fl-s", "SCORING  ·  bands + thresholds"),
]
FILTERS_COLS = ["", "Filter", "Setting", "Kept", "Dropped"]
FILTERS_SUMMARY_TITLE = "FUNNEL"
FILTERS_EDIT_LABEL = "✎  Edit filters"
FILTERS_ADD_LABEL = "+  Add filter"
FILTERS_DEL_LABEL = "−  Delete filter"
FILTERS_EDIT_NOTE = "Editing filters is not wired up yet — this view is read-only for now."

FILTERS_KEPT_COLOR = GREEN
FILTERS_DROP_COLOR = RED
FILTERS_NAME_COLOR = BASE01
FILTERS_VALUE_COLOR = BASE00
FILTERS_ACTIVE_MARK = "●"               # filter is doing work (dropped > 0)
FILTERS_IDLE_MARK = "○"                 # filter configured but nothing hit it
FILTERS_OFF_MARK = "·"                  # filter effectively disabled
FILTERS_ACTIVE_COLOR = RED
FILTERS_IDLE_COLOR = GREEN
FILTERS_OFF_COLOR = BASE00
FILTERS_BTN_BG = BASE01
FILTERS_BTN_TEXT = BASE3
FILTERS_ADD_BG = CYAN
FILTERS_ADD_TEXT = BASE03


# ═════════════════════════════════════════════════════════════════════════════
# MYPROFILE VIEW
# ═════════════════════════════════════════════════════════════════════════════
PROFILE_SEC_SUMMARY = "PROFILE  ·  myProfile.md"
PROFILE_SEC_ADD = "ADD DETAILS"
PROFILE_SEC_JSON = "JSON EXPORT  ·  copy this prompt into Claude"
PROFILE_SEC_RAG = "RAG  ·  vector database (future)"
PROFILE_SEC_SKILLS = "SKILLS  ·  proof + relevance"

PROFILE_VIEW_HEIGHT = 14                # scrollable height of the rendered profile
PROFILE_JSON_PROMPT_HEIGHT = 10
PROFILE_ADD_BUTTONS = [                 # (id suffix, label) — placeholders for now
    ("skill", "+  Add skill"),
    ("project", "+  Add project"),
    ("exp", "+  Add experience"),
    ("gap", "✎  Fill a [NEEDS INPUT] gap"),
]
PROFILE_ADD_NOTE = "Editing the profile isn't wired up yet — this view is read-only for now."
PROFILE_COPY_LABEL = "⧉  Copy prompt"
PROFILE_COPY_NOTE = "Prompt shown below — select it in your terminal and copy into Claude."

# The prompt the user pastes into Claude to get a JSON profile back.
PROFILE_JSON_PROMPT = """Convert the candidate profile below into a single valid JSON object.

Rules:
- Output ONLY JSON — no prose, no markdown fences.
- Preserve every fact; never invent one. Use null for anything unknown.
- Keep the [NEEDS INPUT] items as null and list their keys under "gaps".
- Shape:
  {
    "identity": {"name": ..., "email": ..., "location": ..., "links": {...}},
    "workAuthorization": {"status": ..., "onCampusEligible": ..., "federalWorkStudy": ...,
                          "driversLicense": ...},
    "education": {"school": ..., "degree": ..., "gradDate": ..., "gpa": {...},
                  "coursework": [...]},
    "skills": [{"name": ..., "level": ..., "evidence": ["<project or course>"]}],
    "projects": [{"name": ..., "languages": [...], "summary": ..., "skills": [...]}],
    "experience": [{"role": ..., "org": ..., "dates": ..., "summary": ...}],
    "availability": {...},
    "gaps": ["<field names still unknown>"]
  }

PROFILE:
"""

PROFILE_RAG_LINES = [
    "Today every pass re-reads the whole profile as plain text, so the model sees",
    "everything at once and has to find what matters on its own.",
    "",
    "Planned: chunk the profile (plus resumes, project READMEs and past applications)",
    "into a local vector database, then retrieve only the few chunks that actually",
    "relate to each job. That gives:",
    "  · sharper evidence matching in Pass B — real quotes, not a whole-file scan",
    "  · resume bullets pulled from the closest-matching past work",
    "  · room to grow the profile without blowing up the context window",
    "",
    "Status: not started. Nothing in the pipeline depends on it yet.",
]

PROFILE_SKILL_COLS = ["Skill", "Proof (from profile)", "Seen in jobs", "Relevance"]
PROFILE_SKILL_BAR_W = 14
PROFILE_SKILL_MAX = 40                  # cap the table so it stays readable
PROFILE_REL_HIGH_COLOR = GREEN
PROFILE_REL_MID_COLOR = YELLOW
PROFILE_REL_LOW_COLOR = BASE00


# ═════════════════════════════════════════════════════════════════════════════
# BULLETS  (resume-bullet extraction + review, lives inside the MyProfile tab)
# ═════════════════════════════════════════════════════════════════════════════
# The run panel reuses the exact CSS treatment of the Pass A/B/Score run panels (see the
# "#pa-run-head, #pb-run-head, #sc-run-head" -style selector lists in build_css() — "bl" is
# added to each of those lists) so it only needs a handful of its own label/text tunables here.
BULLET_MODEL_DEFAULT = "qwen3:30b-a3b-instruct-2507-q4_K_M"   # mirrors llm.BULLET_MODEL default

BULLET_RUN_TITLE = "Extract bullets from myProfile.md"
BULLET_RUN_BTN_LABEL = "▶  Run extraction"
BULLET_RUN_IDLE_PROMPT = "(the section text sent to the model streams here while extraction runs)"
BULLET_RUN_IDLE_OUTPUT = "(candidate long/short bullet + skill tags stream here)"

BULLET_PROGRESS_TITLE = "PROGRESS"
BULLET_PENDING_TITLE = "BULLETS · pending review"
BULLET_CONFIRMED_TITLE = "BULLETS · confirmed evidence bank"
BULLET_EMPTY_PENDING = "No pending bullets — press ▶ Run extraction above."
BULLET_EMPTY_CONFIRMED = "Nothing confirmed yet — tick a pending bullet below to add it here."
BULLET_CONFIRMED_NOTE = "Editing a confirmed bullet isn't wired up yet — remove support is planned."
BULLET_STALE_NOTE = "⚠  source section changed since this bullet was confirmed:"

# Per-row action buttons
BULLET_TICK_LABEL = "✓"
BULLET_REDO_LABEL = "↻"
BULLET_CROSS_LABEL = "✗"
BULLET_TICK_BG = GREEN
BULLET_REDO_BG = YELLOW
BULLET_CROSS_BG = RED
BULLET_BTN_TEXT = BASE3
BULLET_BTN_WIDTH = 5

# Redo's inline edit panel — three explicit modes, per your answer covering all three
BULLET_REGEN_LABEL = "\U0001f504  Regenerate"     # LLM rewrite, ignores current text
BULLET_SAVE_LABEL = "\U0001f4be  Save edit"       # manual only, no LLM call
BULLET_REFINE_LABEL = "✨  Refine with AI"    # edited text + source sent to the LLM
BULLET_CANCEL_EDIT_LABEL = "✕  Cancel"
BULLET_EDIT_BG = BASE2
BULLET_EDIT_BORDER = BASE01

# Row styling
BULLET_ROW_BG = BASE2
BULLET_ROW_BORDER = BASE00
BULLET_TEXT_COLOR = BASE01
BULLET_SKILL_COLOR = CYAN
BULLET_WARN_COLOR = RED
BULLET_STALE_COLOR = ORANGE
BULLET_META_COLOR = BASE00
BULLET_LIST_HEIGHT = 20                 # scrollable height of the pending-review list


# ═════════════════════════════════════════════════════════════════════════════
# USAGE VIEW  (plain-English explanation of what the app does)
# ═════════════════════════════════════════════════════════════════════════════
USAGE_SECTIONS = [
    ("us-scrape", "STEP 1  ·  collecting jobs"),
    ("us-rule", "STEP 2  ·  the quick rule check"),
    ("us-a", "STEP 3  ·  Pass A — reading each job ad"),
    ("us-b", "STEP 4  ·  Pass B — matching you to it"),
    ("us-s", "STEP 5  ·  Scoring — ranking what's left"),
    ("us-future", "COMING LATER"),
]
USAGE_BULLET = "·"
USAGE_TEXT_COLOR = MAIN_TEXT
USAGE_HEAD_COLOR = BLUE
USAGE_NUM_COLOR = CYAN

# Plain-English copy. {placeholders} are filled at runtime with live settings.
USAGE_BODY = {
    "us-scrape": [
        "You browse the university job board and let Claude read the listing pages.",
        "It writes down every job it sees — the title, the ID, the campus, the link",
        "and the date it was posted — into one file for this scan.",
        "Nothing is judged yet. This step just gathers.",
        "",
        "Right now: {n_all} jobs collected in {scan}.",
    ],
    "us-rule": [
        "Before any AI is involved, obvious non-starters are thrown out by simple rules.",
        "This is fast and free — no model runs — so it happens first.",
        "",
        "A job is dropped if:",
        "  {b} it was posted more than {age} days ago,",
        "  {b} it isn't at one of your campuses ({campuses}),",
        "  {b} its title contains a word you've blocked ({blocked}).",
        "",
        "Right now: {n_rule_pass} kept, {n_rule_rej} dropped.",
    ],
    "us-a": [
        "The local AI reads each job ad properly and writes out a checklist of what",
        "the employer is asking for. For every item it also decides two things:",
        "  {b} is this genuinely required, or just nice to have?",
        "  {b} is it a hard yes/no fact (a licence, a certificate) or a soft skill?",
        "",
        "Then the app — not the AI — checks the hard facts against what you've told it",
        "about yourself. If a job absolutely needs something you definitively don't have,",
        "it's dropped here. If the app isn't sure, the job is KEPT and simply flagged,",
        "so you never lose a job to a missing detail.",
        "",
        "Right now: {n_a_pass} kept, {n_a_rej} dropped.",
    ],
    "us-b": [
        "Now the AI compares you to each job, one requirement at a time.",
        "For every requirement it answers: do you clearly have this, partly have it,",
        "or not at all — and it must quote the line from your profile that proves it.",
        "That quote is the important part: it stops the AI from just guessing.",
        "",
        "Those answers add up to a coverage score between 0 and 1 — roughly",
        "'what fraction of the must-haves can you actually evidence?'",
        "",
        "Right now: coverage threshold is {thr} (jobs below it get dropped),",
        "{n_b_pass} kept, {n_b_rej} dropped.",
    ],
    "us-s": [
        "Finally each surviving job gets a score out of 100 — an honest guess at your",
        "chances of being picked — plus a tier saying what kind of job it is:",
        "  {b} tier 1 — you have direct project or skill evidence for this work",
        "  {b} tier 2 — a STEM support role your grades qualify you for",
        "  {b} tier 3 — a general role that's easier to land",
        "",
        "The AI sees the coverage checklist from the previous step, so the score is",
        "based on visible evidence rather than a vague impression.",
        "The result is a ranked shortlist: apply from the top down.",
        "",
        "Right now: {n_scored} jobs scored, average {avg_fit}, best {top_fit}.",
    ],
    "us-future": [
        "Things this app doesn't do yet, in plain terms:",
        "",
        "  {b} Tailored resumes and cover letters — pull your best true accomplishments",
        "    for each job and word them the way the ad does. Never invents anything.",
        "  {b} A memory of what worked (feedback loop) — record which applications got",
        "    replies, then let the scorer learn from your real outcomes instead of guessing.",
        "  {b} RAG / vector database — store your profile, resumes and project notes in",
        "    pieces so the AI can pull just the relevant bits for each job.",
        "  {b} Live machine monitoring — show memory, graphics-card use and disk speed",
        "    while the models run.",
        "  {b} Graphics-card controls — pick which card to use and how much of the model",
        "    to keep on it.",
        "  {b} Pick models from a dropdown — read the installed list automatically",
        "    instead of typing names.",
        "  {b} Editing filters here — add, change or delete a rule from this app instead",
        "    of editing files by hand.",
        "  {b} Remembering jobs across scans — so you're never shown the same posting twice.",
        "  {b} Automatic scraping — collect the listings without doing it by hand.",
        "  {b} Assisted applying — pre-fill application forms with your details.",
        "  {b} Effort vs reward — flag long-shot jobs so you don't spend a whole evening",
        "    on one when three easy wins are sitting at the top of the list.",
    ],
}
