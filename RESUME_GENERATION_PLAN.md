# Resume & cover-letter generation — plan for this session

**Status: nothing here is built yet.** No code in `scripts/` or `gui/` touches resumes or cover
letters — `main.py` is an empty stub and there is no `bullets.json`, no `templates/`, no
generation script anywhere in the repo. The only thing that exists is a *design on paper*
(`stealth/plan_v3.md` Steps 8-11, and `IMPROVEMENTS.md` §7). This doc:

1. States that planned-but-unbuilt design as the honest starting point.
2. Formulates the concrete approach we're actually going to build, adapting the same
   evidence-grounding lesson that already fixed the job-scoring pipeline (see
   `CLAUDE.md` → "Why 3 passes instead of 1").
3. Answers directly: **yes, a multipass system is the right approach here**, and lays out what
   the passes should be.

---

## 1. The existing (unbuilt) design, as planned

From `plan_v3.md` + `IMPROVEMENTS.md` §7:

- **`bullets.json`** — a hand-written, skill-tagged library of *true* accomplishment sentences
  (a `long` and `short` form each), each carrying a metric where possible. Write once, reuse
  forever.
- **`profile_index.json`** — machine-readable `skill → {level, bulletIds, evidence}` derived
  from `myProfile.md`, consumed by the generator.
- **Step 9 (bulk gen, Tier 2/3, Ollama)** — select bullets whose `skills` intersect the job's
  `matchedSkills`, fill `templates/resume_template.tex` / `templates/coverletter_template.md`,
  inject the JD's ATS keywords.
- **Step 10 (Tier 1 polish, Claude, batched)** — for high-value jobs, Claude takes the Ollama
  draft + JD + bullets and produces the final text, as **one batch pass over all Tier-1 jobs**,
  not one conversation per job.
- **Step 11 (render, script)** — compile LaTeX/Markdown to `<jobReqId>_resume.pdf` /
  `<jobReqId>_coverletter.pdf`.
- **Hard guardrail (IMPROVEMENTS.md §7, non-negotiable):** never fabricate. Constrain generation
  to the evidence bank + profile only. If a required skill has no true evidence, the honest move
  is to address it as willingness/fast-learning — not invented experience. Getting caught
  fabricating in an interview burns you permanently on a small campus.

This is a reasonable skeleton but it was never made concrete enough to build: it doesn't say
*how* bullet selection avoids the same failure mode that made the single-pass scorer collapse
everyone to a score of 15, and it doesn't reuse the requirement/evidence data the pipeline
**already computes** in Pass A/B.

## 2. The formulated approach — ground it the same way scoring was grounded

The core insight: **Pass B's coverage table is already 80% of a bullet-selection tool.** For
every JD requirement, Pass B already stores `{requirement, status: met|partial|missing,
evidence: "<quote from myProfile.md>"}`. That evidence quote is exactly what should drive which
`bullets.json` entry gets selected — the resume generator shouldn't re-derive relevance from
scratch, it should consume Pass B's output directly.

The failure mode to design against is the resume-generation analogue of score collapse: a
single-shot "write me a resume for this job" prompt to a small local model tends to (a) write
generic/bland boilerplate, (b) quietly invent achievements to look more qualified ("helpfully"
embellishing), (c) miss ATS keyword alignment, and (d) do bullet *selection* and bullet
*wording* in the same step with no grounding, which is exactly where hallucination sneaks in —
same root cause as the flat-15 scores, different symptom.

**So: separate "what's true" from "how it's phrased" from "how good is the writing,"** each as
its own pass, exactly like Pass A (extract) → Pass B (ground in evidence) → Pass C (score from
the grounded table).

### Pass R1 — Bullet selection (grounded, cheap local model)

- **Input:** the job's Pass B coverage table (`filter_B_passed_jobs.json`) + `bullets.json`.
- **Task:** for each requirement with status `met` or `partial`, select the `bullets.json`
  entr(ies) whose `skills` best match, and force the model to output
  `{requirement, bulletId, whyRelevant}` — an evidence-grounded selection, not freeform writing.
  This step **never generates prose**; it only picks from an existing true-statement pool, so
  the hallucination surface area is minimal (worst case: a mildly wrong bullet pick, not an
  invented fact).
- **Coverage-gap signal (new idea, not in the original plan):** if a `met`/`partial`
  requirement has no matching bullet in `bullets.json`, that's not a model failure — it's a
  content gap. Log it (mirrors `non_fits.json`'s debug pattern) as a running "bullets to write"
  list. This turns every scan into free feedback on what your evidence bank is missing.
- **Output:** `filter_R1_bullet_selection.json`.

### Pass R2 — ATS language mirroring (narrow rewrite, small model)

- **Input:** the bullets R1 selected (already true) + the JD's exact required-skill phrases and
  `atsKeywords` (already extracted by Pass A).
- **Task:** lightly reword each selected bullet to mirror the JD's terminology (e.g. "scripting
  in Python" vs "Python scripting") **without changing the underlying fact or metric.** This is
  a bounded edit task, not generation — much lower hallucination risk than writing from scratch,
  so a small/cheap model is fine here.
- **Guardrail:** diff the numeric tokens (metrics, counts, dates) between the original bullet
  and the reworded one; reject/retry if any number changed or disappeared. Cheap, deterministic,
  no LLM needed for the check itself.
- **Output:** `filter_R2_ats_aligned_bullets.json`.

### Pass R3 — Draft assembly (bigger local model, Tier 2/3 bulk)

- **Input:** R2's ATS-aligned bullets + `templates/resume_template.tex` /
  `templates/coverletter_template.md` + job metadata (title, `requiresCoverLetter` from the JD
  schema — skip cover-letter generation entirely when it isn't asked for).
- **Task:** fill the resume template; for the cover letter, write 3 paragraphs **from the
  selected true bullets + JD**, never from a blank prompt. Use the bigger/quality local model
  here — prose quality is where model size actually matters, same principle Pass C uses for
  scoring judgment vs Pass A's cheap extraction.
- **Guardrail (belt-and-suspenders, deterministic):** before accepting output, substring-check
  every skill/tool word mentioned in the generated text against the selected bullets + the job's
  `matchedSkills`. Flag (don't silently ship) any sentence introducing a skill that traces back
  to nothing — this is the cheapest, highest-value fabrication check and needs no LLM.
- **Output:** per-job resume/cover-letter source files.

### Pass R4 — Tier 1 Claude polish (batched, high-value jobs only)

- Exactly `plan_v3.md`'s Step 10: Claude takes the R3 draft + JD + bullets and produces the
  final resume/cover letter for `needsClaudePolish: true` jobs, as **one batch pass over all
  Tier-1 jobs in the run**, not a conversation per job — controls Claude usage cost the same way
  the original plan intended.

### Pass R5 — Render (deterministic script, no LLM)

- Compile the filled template to `<jobReqId>_resume.pdf` / `<jobReqId>_coverletter.pdf`.

### Effort allocation by tier (don't tailor everything equally)

Per `IMPROVEMENTS.md` §6, scoring tells you *where* to apply — it doesn't by itself raise your
odds. The two real levers are speed and tailored materials, and they trade off by tier:

- **Tier 1** (rare, high-value, competitive): full R1→R4 pipeline, Claude polish, worth the
  time cost.
- **Tier 2/3** (common, low-barrier, first-come-first-served): R1→R3 only, no Claude step —
  applying same-day with a solid-but-not-hand-polished resume beats applying a day later with a
  perfect one. Speed is the dominant lever here, not prose quality.
- Skip cover-letter generation entirely when the JD's `requiresCoverLetter` field (already
  extracted upstream) is `false` — don't spend model time or review effort on an artifact nobody
  asked for.

## 3. Is a multipass system the right approach? — **Yes.**

Directly answering the question: multipass is not just "also good," it's the same fix that
already worked once in this codebase, applied to a structurally identical problem. The
single-pass scorer collapsed to a flat default because it asked one model call to both *judge*
and *decide* with nothing forcing it to ground its answer in specific evidence — `IMPROVEMENTS.md`'s
fix was to separate extraction, evidence-grounded matching, and judgment into three passes.
Single-shot resume generation has the exact same shape of risk (selection + wording + prose
quality all conflated in one ungrounded call), so the same decomposition applies, and — bonus —
Pass R1 can consume Pass B's coverage table directly instead of re-deriving evidence from
scratch, so most of the "grounding" infrastructure this needs already exists in the pipeline.

## 4. Further improvements on top of this design

- **Track `bullets.json` hit-rate.** Log which `bulletId`s get selected across every scan — low
  hit-rate bullets may be dead weight, requirements with no matching bullet (R1's coverage-gap
  log) tell you exactly what to write next. Turns the evidence bank into something that improves
  from usage data instead of being static.
- **Cache R2 output per `(bulletId, JD-keyword-set)` pair.** Many campus postings share similar
  keyword sets (e.g. multiple "STEM tutor" listings) — avoid re-rewording the same bullet from
  scratch every run, and get more consistent phrasing across similar jobs for free.
- **Version templates like `Scorer.md`.** Tag every generated resume with a `templateVersion`
  so, once the outcomes feedback loop (`FeedBack/outcomes.json`, tracked in
  `PIPELINE_IMPROVEMENTS.md`) exists, you can see which template/bullet combinations actually
  convert to interviews — don't guess which phrasing works, measure it.
- **Cover letters get the strictest guardrail.** They're the highest-fabrication-risk artifact
  because they're freeform prose, not filled fields. Before considering one final, extract its
  own "claims list" (skills/tools it mentions) and cross-check every claim against
  `bullets.json` + `myProfile.md`; drop or flag any sentence whose claim can't be traced back to
  real evidence, rather than shipping it silently.
- **Keep a manual approve-before-send gate regardless of automation level**, matching
  `plan_v3.md`'s Step 12 ("Apply · Manual"). Given `IMPROVEMENTS.md`'s own warning that
  fabrication burns you fastest at interview, automation should produce a draft for review, not
  an auto-submitted final artifact — at least until the outcomes data proves the guardrails are
  reliable enough to trust unattended.
