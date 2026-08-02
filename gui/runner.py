"""runner.py — execute a pipeline pass from the GUI, streaming progress as events.

This deliberately REUSES the CLI pass modules in scripts/ (their prompts, pydantic schemas
and gate/coverage logic) so the GUI and `uv run python scripts/...` can never drift apart.

`run_pass(...)` is a generator that yields plain dicts:

    {"type": "start",   "total": int, "model": str, "input": str, "output": str}
    {"type": "job",     "index": int, "jobReqId": str, "title": str, "prompt": str}
    {"type": "token",   "text": str}                      # streamed model output
    {"type": "result",  "index": int, "jobReqId": str, "ok": bool, "kept": bool,
                        "detail": str, "tps": float | None}
    {"type": "done",    "kept": int, "dropped": int, "output": str}
    {"type": "error",   "message": str}

The caller drives it from a worker thread and updates the UI per event. Set
PIPELINE_MOCK=1 to stream fake tokens instead of calling Ollama (headless testing).
"""

from datetime import datetime
import json
import os
from pathlib import Path
import sys
import time

_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS = _ROOT / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

MOCK = bool(os.getenv("PIPELINE_MOCK"))


def _read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _stream_structured(model: str, prompt: str, schema: dict, num_ctx=8192,
                       num_predict=1024, temperature=0.2, mock_payload: str = ""):
    """Yield (chunk_text, tps_or_None). The final yield carries tokens/second.
    In MOCK mode `mock_payload` is streamed in chunks so each pass gets schema-valid JSON."""
    if MOCK:
        payload = mock_payload or '{"requirements": []}'
        for i in range(0, len(payload), 24):
            time.sleep(0.005)
            yield payload[i:i + 24], None
        yield "", 42.0
        return

    from ollama import chat
    started = time.time()
    stream = chat(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        format=schema,
        options={"temperature": temperature, "num_ctx": num_ctx, "num_predict": num_predict},
        think=False,
        stream=True,
    )
    tps = None
    for chunk in stream:
        piece = chunk.message.content or ""
        if piece:
            yield piece, None
        ec = getattr(chunk, "eval_count", None)
        ed = getattr(chunk, "eval_duration", None)
        if ec and ed:
            tps = ec / (ed / 1e9)
    if tps is None:
        tps = None
    yield "", tps


def _job_iter(jobs, cancel):
    for i, job in enumerate(jobs, start=1):
        if cancel and cancel():
            return
        yield i, job


def run_pass(pass_key: str, input_path: str, output_path: str, model: str,
             cancel=None):
    """Run one pass end to end, yielding events. `cancel` is a callable returning True
    to stop early (checked between jobs)."""
    try:
        yield from _run_pass_inner(pass_key, input_path, output_path, model, cancel)
    except Exception as e:                                    # surface, never crash the UI
        yield {"type": "error", "message": f"{type(e).__name__}: {e}"}


def _run_pass_inner(pass_key, input_path, output_path, model, cancel):
    in_p, out_p = Path(input_path), Path(output_path)
    if not in_p.exists():
        yield {"type": "error", "message": f"input file not found: {in_p}"}
        return
    out_p.parent.mkdir(parents=True, exist_ok=True)

    profile_p = _ROOT / "myProfile.md"
    profile = profile_p.read_text(encoding="utf-8") if profile_p.exists() else ""
    jobs = _read_json(in_p).get("jobs", [])

    if pass_key == "passA":
        yield from _run_a(jobs, in_p, out_p, model, cancel)
    elif pass_key == "passB":
        yield from _run_b(jobs, out_p, model, profile, cancel)
    elif pass_key == "score":
        yield from _run_score(jobs, out_p, model, profile, cancel)
    else:
        yield {"type": "error", "message": f"unknown pass: {pass_key}"}


# ── Pass A ───────────────────────────────────────────────────────────────────
def _run_a(jobs, in_p, out_p, model, cancel):
    import pass_a_extract as pa

    facts = _read_json(_ROOT / "config" / "candidate_facts.json")
    jds = _read_json(in_p.parent / "all_job_descriptions.json")

    yield {"type": "start", "total": len(jobs), "model": model,
           "input": str(in_p), "output": str(out_p)}
    passed, rejected = [], []
    for i, job in _job_iter(jobs, cancel):
        jid = job.get("jobReqId", "")
        jd = jds.get(jid, {})
        text = jd.get("descriptionText", "") or job.get("descriptionText", "")
        if not text:
            rejected.append({**job, "rejectedBy": "passA:no_jd", "detail": "no job description"})
            yield {"type": "result", "index": i, "jobReqId": jid, "ok": True, "kept": False,
                   "detail": "no job description", "tps": None}
            continue

        prompt = (f"{pa.PROMPT}\n\nJOB TITLE: {job.get('title','')}\nJOB DESCRIPTION:\n{text}\n"
                  f"KNOWN REQUIRED SKILLS: {jd.get('requiredSkills')}")
        yield {"type": "job", "index": i, "jobReqId": jid,
               "title": job.get("title", ""), "prompt": prompt}

        raw, tps = "", None
        mock = ('{"requirements": [{"text": "mock requirement", "kind": "required",'
                ' "gate": "soft"}]}')
        for piece, t in _stream_structured(model, prompt,
                                           pa.ExtractedRequirements.model_json_schema(),
                                           mock_payload=mock):
            if piece:
                raw += piece
                yield {"type": "token", "text": piece}
            if t:
                tps = t
        try:
            reqs = pa.ExtractedRequirements.model_validate_json(raw).requirements
        except Exception as e:
            rejected.append({**job, "rejectedBy": "passA:parse_error", "detail": str(e)[:120]})
            yield {"type": "result", "index": i, "jobReqId": jid, "ok": False, "kept": False,
                   "detail": f"parse error: {str(e)[:60]}", "tps": tps}
            continue

        ok, flags = pa.gate_check(reqs, facts)
        rec = {**job, "descriptionText": text,
               "requirements": [r.model_dump() for r in reqs], "gateFlags": flags}
        if ok:
            passed.append(rec)
            n_req = sum(1 for r in reqs if r.kind == "required")
            detail = f"{len(reqs)} reqs / {n_req} required"
        else:
            rejected.append({**job, "rejectedBy": "passA:hard_gate", "detail": flags[0],
                             "requirements": [r.model_dump() for r in reqs]})
            detail = flags[0]
        yield {"type": "result", "index": i, "jobReqId": jid, "ok": True, "kept": ok,
               "detail": detail, "tps": tps}

    _write(out_p, {"stage": "passA_extract", "model": model,
                   "generatedOn": _now(), "totalIn": len(jobs),
                   "totalPassed": len(passed), "jobs": passed})
    _write(out_p.parent / "filter_A_rejected_jobs.json",
           {"stage": "passA_extract", "jobs": rejected})
    yield {"type": "done", "kept": len(passed), "dropped": len(rejected), "output": str(out_p)}


# ── Pass B ───────────────────────────────────────────────────────────────────
def _run_b(jobs, out_p, model, profile, cancel):
    import pass_b_coverage as pb

    filters = _read_json(_ROOT / "config" / "filters.json")
    threshold = float(filters.get("minRequiredCoverage", 0.0))

    yield {"type": "start", "total": len(jobs), "model": model,
           "input": "", "output": str(out_p)}
    passed, rejected = [], []
    for i, job in _job_iter(jobs, cancel):
        jid = job.get("jobReqId", "")
        reqs = job.get("requirements", [])
        req_lines = "\n".join(f"- {r['text']} [{r['kind']}]" for r in reqs)
        prompt = (f"{pb.PROMPT}\n\nCANDIDATE PROFILE:\n{profile}\n\n"
                  f"JOB TITLE: {job.get('title','')}\nREQUIREMENTS:\n{req_lines}")
        yield {"type": "job", "index": i, "jobReqId": jid,
               "title": job.get("title", ""), "prompt": prompt}

        raw, tps = "", None
        mock_items = ", ".join(
            f'{{"requirement": {json.dumps(r["text"])}, "status": "partial",'
            f' "evidence": "mock"}}' for r in reqs[:3]) or (
            '{"requirement": "mock", "status": "missing", "evidence": "none"}')
        for piece, t in _stream_structured(model, prompt,
                                           pb.CoverageReport.model_json_schema(),
                                           num_predict=1536,
                                           mock_payload='{"coverage": [' + mock_items + ']}'):
            if piece:
                raw += piece
                yield {"type": "token", "text": piece}
            if t:
                tps = t
        try:
            report = pb.CoverageReport.model_validate_json(raw)
        except Exception as e:
            yield {"type": "result", "index": i, "jobReqId": jid, "ok": False, "kept": False,
                   "detail": f"parse error: {str(e)[:60]}", "tps": tps}
            continue

        cov = pb.required_coverage(reqs, report)
        rec = {**job, "coverage": [c.model_dump() for c in report.coverage],
               "requiredCoverage": cov}
        keep = cov is None or cov >= threshold
        if keep:
            passed.append(rec)
        else:
            rejected.append({**rec, "rejectedBy": "passB:low_coverage",
                             "detail": f"requiredCoverage {cov} < {threshold}"})
        yield {"type": "result", "index": i, "jobReqId": jid, "ok": True, "kept": keep,
               "detail": f"coverage {cov}", "tps": tps}

    _write(out_p, {"stage": "passB_coverage", "model": model, "generatedOn": _now(),
                   "minRequiredCoverage": threshold, "totalIn": len(jobs),
                   "totalPassed": len(passed), "jobs": passed})
    _write(out_p.parent / "filter_B_rejected_jobs.json",
           {"stage": "passB_coverage", "jobs": rejected})
    yield {"type": "done", "kept": len(passed), "dropped": len(rejected), "output": str(out_p)}


# ── Score ────────────────────────────────────────────────────────────────────
def _run_score(jobs, out_p, model, profile, cancel):
    import score_jobs as sj

    yield {"type": "start", "total": len(jobs), "model": model,
           "input": "", "output": str(out_p)}
    scored, unscored = [], []
    for i, job in _job_iter(jobs, cancel):
        jid = job.get("jobReqId", "")
        prompt = (f"{sj.RUBRIC}\n\nCANDIDATE PROFILE:\n{profile}\n\n"
                  f"JOB TITLE: {job.get('title','')}\nJOB DESCRIPTION:\n"
                  f"{job.get('descriptionText','')}\n\n{sj.coverage_block(job)}")
        yield {"type": "job", "index": i, "jobReqId": jid,
               "title": job.get("title", ""), "prompt": prompt}

        raw, tps = "", None
        mock = ('{"tier": 3, "fitScore": 40, "reason": "mock", '
                '"matchedSkills": ["mock"], "missingSkills": ["mock"]}')
        for piece, t in _stream_structured(model, prompt, sj.FitScore.model_json_schema(),
                                           mock_payload=mock):
            if piece:
                raw += piece
                yield {"type": "token", "text": piece}
            if t:
                tps = t
        try:
            s = sj.FitScore.model_validate_json(raw)
        except Exception as e:
            unscored.append({"jobReqId": jid, "title": job.get("title", ""),
                             "reason": f"scoring failed: {str(e)[:80]}"})
            yield {"type": "result", "index": i, "jobReqId": jid, "ok": False, "kept": False,
                   "detail": f"parse error: {str(e)[:60]}", "tps": tps}
            continue

        scored.append({"jobReqId": jid, "title": job.get("title", ""),
                       "requiredCoverage": job.get("requiredCoverage"), **s.model_dump()})
        yield {"type": "result", "index": i, "jobReqId": jid, "ok": True, "kept": True,
               "detail": f"tier {s.tier} · fit {s.fitScore}", "tps": tps}

    scored.sort(key=lambda x: x["fitScore"], reverse=True)
    _write(out_p, {"scoredOn": _now(), "model": model, "totalShortlisted": len(scored),
                   "totalUnscored": len(unscored), "jobs": scored, "unscored": unscored})
    yield {"type": "done", "kept": len(scored), "dropped": len(unscored), "output": str(out_p)}


# ── Bullets — extraction from myProfile.md (scripts/extract_bullets.py) ─────────────────────
def run_bullet_pass(profile_path: str, model: str, cancel=None):
    """Same event contract as run_pass(): start/job/token/result/done/error. One 'job' = one
    profile chunk (roughly: one project or experience block). Cached chunks (unchanged since
    the last run) are reported as an instant 'result' with no 'token' events at all."""
    try:
        yield from _run_bullets_inner(profile_path, model, cancel)
    except Exception as e:
        yield {"type": "error", "message": f"{type(e).__name__}: {e}"}


def _run_bullets_inner(profile_path, model, cancel):
    import extract_bullets as eb
    import profile_chunks

    profile_p = Path(profile_path)
    chunks = profile_chunks.load_and_chunk(profile_p)

    checking = eb._read_json(eb.CHECKING_PATH)
    prev_by_chunk: dict[str, list[dict]] = {}
    for b in checking.get("bullets", []):
        prev_by_chunk.setdefault(b["chunkId"], []).append(b)
    # See scripts/extract_bullets.py::main for why this ledger (not "bullets still pending for
    # this chunk") is the cache key — a chunk with zero pending bullets left (all confirmed or
    # crossed out) must still count as processed, not "never seen".
    prev_chunk_hashes: dict[str, str] = checking.get("chunkHashes", {})
    confirmed_bullets = eb._read_json(eb.CONFIRMED_PATH).get("bullets", [])

    yield {"type": "start", "total": len(chunks), "model": model,
           "input": str(profile_p), "output": str(eb.CHECKING_PATH)}

    new_bullets, new_chunk_hashes, cached_n, extracted_n = [], {}, 0, 0
    for i, chunk in _job_iter(chunks, cancel):
        prior = prev_by_chunk.get(chunk.chunk_id, [])
        if prev_chunk_hashes.get(chunk.chunk_id) == chunk.chunk_hash:
            new_bullets.extend(prior)
            new_chunk_hashes[chunk.chunk_id] = chunk.chunk_hash
            cached_n += 1
            yield {"type": "job", "index": i, "jobReqId": chunk.chunk_id,
                   "title": chunk.heading, "prompt": "(cached — no model call for this chunk)"}
            yield {"type": "result", "index": i, "jobReqId": chunk.chunk_id, "ok": True,
                   "kept": True, "detail": f"{len(prior)} bullets · cached", "tps": None}
            continue

        prompt = f"{eb.PROMPT}\n\nSECTION: {chunk.heading}\nTEXT:\n{chunk.text}"
        yield {"type": "job", "index": i, "jobReqId": chunk.chunk_id,
               "title": chunk.heading, "prompt": prompt}

        raw, tps = "", None
        mock = ('{"bullets": [{"long": "mock bullet", "short": "mock", "skills": ["mock"], '
                '"warning": null}]}')
        for piece, t in _stream_structured(model, prompt,
                                           eb.ExtractedBullets.model_json_schema(),
                                           mock_payload=mock):
            if piece:
                raw += piece
                yield {"type": "token", "text": piece}
            if t:
                tps = t
        try:
            result = eb.ExtractedBullets.model_validate_json(raw)
        except Exception as e:
            yield {"type": "result", "index": i, "jobReqId": chunk.chunk_id, "ok": False,
                   "kept": False, "detail": f"parse error: {str(e)[:60]}", "tps": tps}
            continue

        for k, cand in enumerate(result.bullets):
            new_bullets.append({
                "id": eb._bullet_id(chunk.chunk_id, k, cand.long),
                "chunkId": chunk.chunk_id, "chunkHash": chunk.chunk_hash,
                "heading": chunk.heading, "long": cand.long, "short": cand.short,
                "skills": cand.skills, "status": "pending",
                "extractedOn": _now(), "model": model,
            })
        new_chunk_hashes[chunk.chunk_id] = chunk.chunk_hash
        extracted_n += 1
        yield {"type": "result", "index": i, "jobReqId": chunk.chunk_id, "ok": True,
               "kept": True, "detail": f"{len(result.bullets)} bullets · extracted", "tps": tps}

    chunk_hash_by_id = {c.chunk_id: c.chunk_hash for c in chunks}
    stale = [b["id"] for b in confirmed_bullets
             if b.get("chunkId") in chunk_hash_by_id
             and chunk_hash_by_id[b["chunkId"]] != b.get("chunkHash")]

    eb._write_json(eb.CHECKING_PATH, {
        "generatedOn": _now(), "model": model,
        "totalChunks": len(chunks), "cachedChunks": cached_n, "extractedChunks": extracted_n,
        "bullets": new_bullets, "chunkHashes": new_chunk_hashes, "staleConfirmed": stale,
    })
    yield {"type": "done", "kept": len(new_bullets), "dropped": len(stale),
           "output": str(eb.CHECKING_PATH)}


# ── Bullets — single-item actions for the tick / redo / cross buttons ───────────────────────
# Thin delegation to scripts/extract_bullets.py so the GUI never re-implements this logic.
def confirm_bullet(bullet_id: str) -> bool:
    import extract_bullets as eb
    return eb.confirm_bullet(bullet_id)


def remove_bullet(bullet_id: str) -> bool:
    import extract_bullets as eb
    return eb.remove_bullet(bullet_id)


def regenerate_bullet(bullet_id: str, model: str) -> dict:
    """Redo mode 1 — full LLM regenerate. Applies the result in place and returns it."""
    import extract_bullets as eb
    bullet = eb.get_bullet(bullet_id)
    if bullet is None:
        return {}
    result = eb.regenerate_bullet(bullet, model=model)
    eb.apply_redo_result(bullet_id, result)
    return eb.get_bullet(bullet_id) or {}


def refine_bullet(bullet_id: str, edited_long: str, edited_short: str, model: str) -> dict:
    """Redo mode 3 — manual edit sent to the LLM to polish, guardrailed against new facts."""
    import extract_bullets as eb
    bullet = eb.get_bullet(bullet_id)
    if bullet is None:
        return {}
    result = eb.refine_bullet(bullet, edited_long, edited_short, model=model)
    eb.apply_redo_result(bullet_id, result)
    return eb.get_bullet(bullet_id) or {}


def save_manual_edit(bullet_id: str, long_text: str, short_text: str) -> dict:
    """Redo mode 2 — manual-only edit, no LLM call."""
    import extract_bullets as eb
    eb.save_manual_edit(bullet_id, long_text, short_text)
    return eb.get_bullet(bullet_id) or {}


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _write(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
