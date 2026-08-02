"""profile_chunks.py — split myProfile.md into stable, hashable chunks.

Each chunk is a leaf section of the profile (a project block, an experience block, or any
'##' section that has no '###' children) — the natural unit a resume bullet is extracted FROM.
Every chunk gets:
  - chunk_id:   a stable slug derived from its heading path, e.g. "projects:fpv-quads"
  - chunk_hash: sha256 of its normalized text — unchanged text -> unchanged hash -> the
                extraction pass can skip re-calling the model for that chunk.

No LLM/Ollama dependency here, so this can be imported by both the CLI extraction script and
the GUI without pulling in `ollama`/`pydantic`.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path
import re


@dataclass
class Chunk:
    chunk_id: str
    heading: str
    text: str
    chunk_hash: str


def _slug(text: str) -> str:
    """Lowercase, drop leading numbering ('7. Projects' -> 'projects'), collapse to a-z0-9-."""
    text = re.sub(r"^\s*\d+[.)]\s*", "", text).strip()
    text = text.lower()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text or "section"


def _normalize(text: str) -> str:
    """Strip trailing whitespace per line and collapse repeated blank lines, so a cosmetic
    whitespace-only edit doesn't change the hash and trigger a needless re-extraction."""
    lines = [ln.rstrip() for ln in text.splitlines()]
    out, blank = [], False
    for ln in lines:
        if ln == "":
            if blank:
                continue
            blank = True
        else:
            blank = False
        out.append(ln)
    return "\n".join(out).strip()


def chunk_hash(text: str) -> str:
    return hashlib.sha256(_normalize(text).encode("utf-8")).hexdigest()


def chunk_profile(text: str) -> list[Chunk]:
    """Parse '##'/'###' markdown headings into leaf chunks.

    A '##' section becomes its own chunk when it has no '###' children (e.g. "Experience").
    A '##' section WITH '###' children (e.g. "Projects") instead yields one chunk per child
    ("### <Project name>", heading line included), plus a separate '<section>:_intro' chunk
    for any text sitting directly under the '##' heading before its first child, if that text
    is non-trivial (blank intros are dropped).
    """
    lines = text.splitlines()
    headings: list[tuple[int, int, str]] = []  # (line_index, level, title)
    for i, ln in enumerate(lines):
        m = re.match(r"^(#{2,3})\s+(.*)$", ln)
        if m:
            headings.append((i, len(m.group(1)), m.group(2).strip()))

    chunks: list[Chunk] = []
    seen_ids: dict[str, int] = {}

    def add_chunk(chunk_id: str, heading: str, body_lines: list[str]) -> None:
        body = "\n".join(body_lines).strip()
        if not body:
            return
        if chunk_id in seen_ids:
            seen_ids[chunk_id] += 1
            chunk_id = f"{chunk_id}-{seen_ids[chunk_id]}"
        else:
            seen_ids[chunk_id] = 0
        chunks.append(Chunk(chunk_id=chunk_id, heading=heading, text=body,
                            chunk_hash=chunk_hash(body)))

    i, n = 0, len(headings)
    while i < n:
        idx, level, title = headings[i]
        if level != 2:
            i += 1
            continue
        j = i + 1
        while j < n and headings[j][1] != 2:
            j += 1
        section_end = headings[j][0] if j < n else len(lines)
        children = [(hi, hl, ht) for hi, hl, ht in headings[i + 1:j] if hl == 3]

        slug = _slug(title)
        if not children:
            add_chunk(slug, title, lines[idx:section_end])
        else:
            add_chunk(f"{slug}:_intro", title, lines[idx:children[0][0]])
            for k, (chi, _chl, cht) in enumerate(children):
                cend = children[k + 1][0] if k + 1 < len(children) else section_end
                add_chunk(f"{slug}:{_slug(cht)}", cht, lines[chi:cend])
        i = j

    return chunks


def load_and_chunk(profile_path: Path) -> list[Chunk]:
    text = profile_path.read_text(encoding="utf-8") if profile_path.exists() else ""
    return chunk_profile(text)
