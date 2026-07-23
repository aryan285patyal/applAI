"""Tiny dependency-free stage banners + live progress bar for the pipeline passes.

The bar advances one notch per job, and each job is exactly one model call, so the % shown
is the real fraction of jobs completed. While a job is in flight the bar shows a '...' and
the job title, so you can see which posting the model is currently working on.
"""

import sys
import time

try:
    sys.stdout.reconfigure(encoding="utf-8")  # so the block chars render in PowerShell
except Exception:
    pass

FILL, EMPTY = "█", "░"  # full block / light shade


def banner(step, model, total):
    line = "─" * 64
    print(f"\n{line}\n▶  {step}\n   model: {model}   |   jobs: {total}\n{line}")


class Bar:
    def __init__(self, total, width=30):
        self.total = max(int(total), 1)
        self.width = width
        self.n = 0
        self.start = time.time()

    def _render(self, n, note, spin=False):
        frac = min(n / self.total, 1.0)
        filled = int(self.width * frac)
        bar = FILL * filled + EMPTY * (self.width - filled)
        elapsed = time.time() - self.start
        tag = "…" if spin else " "
        sys.stdout.write(
            f"\r  [{bar}] {int(frac*100):3d}%  {n}/{self.total}  {elapsed:5.1f}s  {tag}{note[:42]:42}"
        )
        sys.stdout.flush()

    def start_item(self, note):
        """Model is about to work on this item."""
        self._render(self.n, note, spin=True)

    def finish_item(self, note=""):
        """Item finished; advance the bar."""
        self.n += 1
        self._render(self.n, note)
        if self.n >= self.total:
            sys.stdout.write("\n")
            sys.stdout.flush()
