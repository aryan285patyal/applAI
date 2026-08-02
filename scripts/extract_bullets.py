"""extract_bullets.py — turn myProfile.md into candidate resume bullets, cached by section.

Input:  myProfile.md                 (chunked by scripts/profile_chunks.py)
        bullets_checking.json        (previous run's candidates, for cache reuse)
        bullets.json                 (confirmed bullets, read-only here — for stale detection)
Output: bullets_checking.json        (this run's pending candidates, ready for GUI review)

For each chunk (roughly: one project, one experience block, or any '##' section with no
'###' children): if bullets_checking.json already holds bullets for that chunkId whose stored
chunkHash matches the chunk's current hash, the model call is SKIPPED and those bullets are
carried forward unchanged — this is the whole caching mechanism, so editing one project in
myProfile.md only re-extracts that one project's bullets, not the whole profile.

This script NEVER writes bullets.json — that file only grows via the GUI's "confirm" action
(scripts/extract_bullets.py::confirm_bullet). It only flags (never silently trusts) a confirmed
bullet whose source chunk has since changed, via the `staleConfirmed` list in the output.

Every project file it touches is resolved from the repo root via scripts/paths.py, so this
runs correctly from any working directory (see that module for why that matters here).

Run:  uv run python scripts/extract_bullets.py            (uses <repo root>/myProfile.md)
      uv run python scripts/extract_bullets.py some/other/profile.md
"""

from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import sys

from pydantic import BaseModel

import llm  # scripts/llm.py
import paths  # project files resolved from the repo root, not the cwd
import profile_chunks
from progress import banner, Bar


# Anchored to the repo root, NOT the cwd. The GUI reads these two files via
# gui/app.py::load_bullets_data (which resolves from __file__) while writing them through
# this module, so a cwd-relative path here means the GUI silently writes one file and reads
# a different one. See scripts/paths.py.
CONFIRMED_PATH = paths.BULLETS_CONFIRMED
CHECKING_PATH = paths.BULLETS_CHECKING


class BulletCandidate(BaseModel):
    long: str                  # full resume-quality sentence (action + tool + impact)
    short: str                 # compact <=12 word version for tight resume space
    skills: list[str]          # 2-6 skill/tool tags this bullet is evidence for
    warning: str | None = None  # set only by the redo guardrail, never by bulk extraction


class ExtractedBullets(BaseModel):
    bullets: list[BulletCandidate]


PROMPT = (
    "You are extracting resume-ready accomplishment bullets from ONE section of a candidate's "
    "profile. Read the text and write 1-4 distinct bullets, each describing a real, concrete "
    "accomplishment, skill application, or piece of experience actually stated in the text.\n"
    "Rules:\n"
    "- NEVER invent facts, metrics, or skills that are not present in the text.\n"
    "- 'long': one full resume-quality sentence (action + tool + impact); include a metric "
    "only if one is actually stated in the text.\n"
    "- 'short': a compact, <=12 word version of the same bullet.\n"
    "- 'skills': 2-6 short skill/tool tags this bullet is evidence for, using the text's own "
    "wording where possible.\n"
    "- If the text has nothing bullet-worthy (e.g. just contact info or a bare list of links), "
    "return an empty list.\n"
    "Return JSON only."
)

REGEN_PROMPT = (
    "Rewrite ONE resume bullet from the source text below as a DIFFERENT phrasing or angle than "
    "the current version. Use only facts already present in the source text — never invent "
    "anything new. Return a single bullet as JSON."
)

REFINE_PROMPT = (
    "The candidate manually edited a resume bullet below. Polish its wording (grammar, "
    "conciseness, resume tone) while STRICTLY preserving every fact. Do not add any skill, "
    "tool, or metric that is not present in the candidate's edited text OR the source text. "
    "If the edit already reads well, make only minimal changes. Return the polished bullet "
    "as JSON."
)


# ── mock helpers (PIPELINE_MOCK=1, no Ollama needed) ────────────────────────────────────────
def extract_mock(chunk_text: str) -> ExtractedBullets:
    lines = [ln.strip("-* ").strip() for ln in chunk_text.splitlines() if ln.strip()][1:3]
    return ExtractedBullets(bullets=[
        BulletCandidate(long=f"mock bullet from: {ln[:80]}", short=(ln[:40] or "mock"),
                        skills=["mock"])
        for ln in lines
    ] or [BulletCandidate(long="mock bullet", short="mock", skills=["mock"])])


# ── json helpers ─────────────────────────────────────────────────────────────────────────────
def _read_json(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _bullet_id(chunk_id: str, index: int, long_text: str) -> str:
    h = hashlib.sha1(long_text.encode("utf-8")).hexdigest()[:8]
    base = re.sub(r"[^a-z0-9]+", "_", chunk_id.lower()).strip("_")
    return f"b_{base}_{index}_{h}"


def _numbers(text: str) -> set[str]:
    return set(re.findall(r"\d[\d,.%]*", text or ""))


def _find_chunk_text(chunk_id: str, profile_path: str | Path = paths.PROFILE) -> str:
    for c in profile_chunks.load_and_chunk(Path(profile_path)):
        if c.chunk_id == chunk_id:
            return c.text
    return ""


# ── bulk extraction pass ─────────────────────────────────────────────────────────────────────
def extract_chunk(chunk: profile_chunks.Chunk, model: str) -> ExtractedBullets:
    prompt = f"{PROMPT}\n\nSECTION: {chunk.heading}\nTEXT:\n{chunk.text}"
    if llm.MOCK:
        return extract_mock(chunk.text)
    return llm.structured_validated(model, prompt, ExtractedBullets)


def main(profile_path: str | Path = paths.PROFILE) -> None:
    profile_p = Path(profile_path)
    chunks = profile_chunks.load_and_chunk(profile_p)

    checking = _read_json(CHECKING_PATH)
    prev_by_chunk: dict[str, list[dict]] = {}
    for b in checking.get("bullets", []):
        prev_by_chunk.setdefault(b["chunkId"], []).append(b)
    # A chunk whose only pending bullet was ticked or crossed out has ZERO entries left in
    # prev_by_chunk — that must still count as "already processed", or every confirm/remove
    # would force a pointless re-extraction next run. So caching keys off a hash ledger that
    # survives independently of how many pending bullets a chunk currently has.
    prev_chunk_hashes: dict[str, str] = checking.get("chunkHashes", {})

    confirmed_bullets = _read_json(CONFIRMED_PATH).get("bullets", [])

    model = "MOCK" if llm.MOCK else llm.BULLET_MODEL
    banner("BULLETS · extracting accomplishment bullets from myProfile.md", model, len(chunks))
    bar = Bar(len(chunks))

    new_bullets, new_chunk_hashes, cached_n, extracted_n = [], {}, 0, 0
    for chunk in chunks:
        bar.start_item(chunk.heading)
        prior = prev_by_chunk.get(chunk.chunk_id, [])
        if prev_chunk_hashes.get(chunk.chunk_id) == chunk.chunk_hash:
            new_bullets.extend(prior)
            new_chunk_hashes[chunk.chunk_id] = chunk.chunk_hash
            cached_n += 1
            bar.finish_item(f"{len(prior)} bullets · cached")
            continue

        result = extract_chunk(chunk, model)
        for i, cand in enumerate(result.bullets):
            new_bullets.append({
                "id": _bullet_id(chunk.chunk_id, i, cand.long),
                "chunkId": chunk.chunk_id,
                "chunkHash": chunk.chunk_hash,
                "heading": chunk.heading,
                "long": cand.long,
                "short": cand.short,
                "skills": cand.skills,
                "status": "pending",
                "extractedOn": _now(),
                "model": model,
            })
        new_chunk_hashes[chunk.chunk_id] = chunk.chunk_hash
        extracted_n += 1
        bar.finish_item(f"{len(result.bullets)} bullets · extracted")

    chunk_hash_by_id = {c.chunk_id: c.chunk_hash for c in chunks}
    stale = [b["id"] for b in confirmed_bullets
             if b.get("chunkId") in chunk_hash_by_id
             and chunk_hash_by_id[b["chunkId"]] != b.get("chunkHash")]

    _write_json(CHECKING_PATH, {
        "generatedOn": _now(), "model": model,
        "totalChunks": len(chunks), "cachedChunks": cached_n, "extractedChunks": extracted_n,
        "bullets": new_bullets, "chunkHashes": new_chunk_hashes, "staleConfirmed": stale,
    })
    print(f"\n{len(new_bullets)} candidate bullets ({cached_n} chunks cached, "
          f"{extracted_n} chunks re-extracted) -> {CHECKING_PATH}")
    if stale:
        print(f"  ! {len(stale)} confirmed bullet(s) flagged stale (source section changed)")


# ── single-bullet actions used by the GUI's tick / redo / cross buttons ─────────────────────
def confirm_bullet(bullet_id: str) -> bool:
    """Tick: move one bullet from bullets_checking.json to bullets.json."""
    checking = _read_json(CHECKING_PATH)
    bullets = checking.get("bullets", [])
    idx = next((i for i, b in enumerate(bullets) if b["id"] == bullet_id), None)
    if idx is None:
        return False
    bullet = bullets.pop(idx)
    bullet["status"] = "confirmed"
    bullet["confirmedOn"] = _now()

    confirmed = _read_json(CONFIRMED_PATH)
    confirmed.setdefault("bullets", []).append(bullet)
    confirmed["updatedOn"] = _now()
    _write_json(CONFIRMED_PATH, confirmed)

    checking["bullets"] = bullets
    _write_json(CHECKING_PATH, checking)
    return True


def remove_bullet(bullet_id: str) -> bool:
    """Cross: delete one bullet from bullets_checking.json. No denylist — if its source chunk
    is edited later, extraction may suggest something similar again, and that's fine."""
    checking = _read_json(CHECKING_PATH)
    bullets = checking.get("bullets", [])
    kept = [b for b in bullets if b["id"] != bullet_id]
    if len(kept) == len(bullets):
        return False
    checking["bullets"] = kept
    _write_json(CHECKING_PATH, checking)
    return True


def get_bullet(bullet_id: str) -> dict | None:
    for b in _read_json(CHECKING_PATH).get("bullets", []):
        if b["id"] == bullet_id:
            return b
    return None


def regenerate_bullet(bullet: dict, model: str | None = None) -> BulletCandidate:
    """Redo mode 1 — full LLM regenerate: a fresh alternate phrasing from the source text
    alone, ignoring the bullet's current wording."""
    model = model or ("MOCK" if llm.MOCK else llm.BULLET_MODEL)
    chunk_text = _find_chunk_text(bullet["chunkId"])
    prompt = (f"{REGEN_PROMPT}\n\nSOURCE TEXT:\n{chunk_text}\n\n"
              f"CURRENT BULLET (write something different from this):\n{bullet['long']}")
    if llm.MOCK:
        return BulletCandidate(long=f"mock regenerated: {bullet['long'][:60]}",
                               short="mock regenerated", skills=bullet.get("skills", []))
    return llm.structured_validated(model, prompt, BulletCandidate)


def refine_bullet(bullet: dict, edited_long: str, edited_short: str = "",
                  model: str | None = None) -> BulletCandidate:
    """Redo mode 3 — manual edit + LLM polish. Guardrailed: flags (never silently drops) any
    number in the result that traces back to neither the source chunk nor the user's edit,
    the same cheap deterministic fabrication check RESUME_GENERATION_PLAN.md calls for."""
    model = model or ("MOCK" if llm.MOCK else llm.BULLET_MODEL)
    chunk_text = _find_chunk_text(bullet["chunkId"])
    prompt = (f"{REFINE_PROMPT}\n\nSOURCE TEXT:\n{chunk_text}\n\n"
              f"CANDIDATE'S EDITED BULLET:\n{edited_long}")
    if llm.MOCK:
        result = BulletCandidate(long=edited_long, short=edited_short or edited_long[:40],
                                 skills=bullet.get("skills", []))
    else:
        result = llm.structured_validated(model, prompt, BulletCandidate)

    allowed = _numbers(chunk_text) | _numbers(edited_long)
    added = _numbers(result.long) - allowed
    if added:
        result.warning = f"contains numbers not in source: {', '.join(sorted(added))}"
    return result


def save_manual_edit(bullet_id: str, long_text: str, short_text: str) -> bool:
    """Redo mode 2 — manual-only edit: no LLM call, overwrite the text directly."""
    checking = _read_json(CHECKING_PATH)
    bullets = checking.get("bullets", [])
    for b in bullets:
        if b["id"] == bullet_id:
            b["long"], b["short"] = long_text, short_text
            b["editedOn"] = _now()
            b.pop("warning", None)
            _write_json(CHECKING_PATH, checking)
            return True
    return False


def apply_redo_result(bullet_id: str, result: BulletCandidate) -> bool:
    """Write a regenerate/refine result back into bullets_checking.json in place, keeping the
    same id and chunk provenance so the row stays identified across the edit."""
    checking = _read_json(CHECKING_PATH)
    bullets = checking.get("bullets", [])
    for b in bullets:
        if b["id"] == bullet_id:
            b["long"], b["short"], b["skills"] = result.long, result.short, result.skills
            b["editedOn"] = _now()
            if result.warning:
                b["warning"] = result.warning
            else:
                b.pop("warning", None)
            _write_json(CHECKING_PATH, checking)
            return True
    return False


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else paths.PROFILE)
