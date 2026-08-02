"""Shared Ollama structured-output helper for the scoring passes.

Every pass talks to the local model the same way: hand Ollama a JSON schema and get
back schema-valid JSON. This module centralizes that call plus a one-shot retry.

Models are chosen from what you have installed (ollama list), and are env-overridable:

    EXTRACT_MODEL   Pass A — requirement extraction.
                    default: qwen3:30b-a3b-instruct-2507-q4_K_M
                    Why: 30B MoE with ~3B active params -> small-model SPEED, better-than-9B
                    classification. Extraction is easy + high-volume, so throughput wins.
                    (Ultra-light alt if you want faster load: qwen3.5:9b)

    COVERAGE_MODEL  Pass B — evidence coverage (met/partial/missing + profile quote).
    SCORE_MODEL     Pass C — final tier + fitScore.
                    default for both: gemma4:26b
                    Why: your strongest dense model does the JUDGMENT stages, and staying on
                    one model keeps it warm across B and C. Deliberately NOT qwen3.5:27b,
                    which is the model that collapsed every job to 15 reading JDs cold.
                    (Alt scorer to A/B test against: qwen3.5:27b-q4_K_M)

    qwen2.5-coder:7b / :14b are code models — save them for the future resume/cover-letter
    generator, not for scoring.

    BULLET_MODEL   Resume-bullet extraction from myProfile.md (scripts/extract_bullets.py).
                    default: same as EXTRACT_MODEL — tagging accomplishments into
                    long/short/skills is the same shape of task as Pass A's requirement
                    extraction (cheap, structured, no deep judgment needed).

Set PIPELINE_MOCK=1 to let each pass build deterministic stub output instead of calling
Ollama at all — lets you test the whole file-wiring end to end without a GPU.
"""

import os

MOCK = bool(os.getenv("PIPELINE_MOCK"))

EXTRACT_MODEL = os.getenv("EXTRACT_MODEL", "qwen3:30b-a3b-instruct-2507-q4_K_M")
COVERAGE_MODEL = os.getenv("COVERAGE_MODEL", "gemma4:26b")
SCORE_MODEL = os.getenv("SCORE_MODEL", "gemma4:26b")
BULLET_MODEL = os.getenv("BULLET_MODEL", EXTRACT_MODEL)


def structured(model, prompt, schema, num_ctx=8192, num_predict=1024, temperature=0.2):
    """One structured-output call. `schema` is a pydantic .model_json_schema() dict."""
    from ollama import chat  # imported lazily so mock runs need no ollama installed
    resp = chat(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        format=schema,
        options={"temperature": temperature, "num_ctx": num_ctx, "num_predict": num_predict},
        think=False,
    )
    return resp.message.content


def structured_validated(model, prompt, schema_cls, num_predict=1024, **kw):
    """Call + validate into a pydantic object, retrying once with a bigger output budget
    if the first reply is truncated / invalid JSON."""
    raw = structured(model, prompt, schema_cls.model_json_schema(), num_predict=num_predict, **kw)
    try:
        return schema_cls.model_validate_json(raw)
    except Exception:
        raw = structured(model, prompt, schema_cls.model_json_schema(),
                         num_predict=num_predict * 2, **kw)
        return schema_cls.model_validate_json(raw)
