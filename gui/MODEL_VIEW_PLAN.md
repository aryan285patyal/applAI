# Model View — design plan

Living design doc for the **Model** task view of the applAI TUI. Re-read this at the start of
any session before touching the model view. (Branch: `GUI`. App: `gui/app.py`, config:
`gui/gui_env.py`.)

## Purpose

The Model view is the "control room": monitor the machine, choose/tune which local model runs
each pass, and assign input/output files per pass. It occupies the right 7/8 pane when the
**Model** cell is selected in the left task selector.

---

## Layout — three horizontal sections (top→bottom)

Reuse the selector's conventions: equal-size cells, uniform gaps, everything proportional to
the pane (fractions), all knobs in `gui_env.py`. Each section height is a tunable fraction
(default 1/3 each; expose `MODEL_SEC1_FR`, `MODEL_SEC2_FR`, `MODEL_SEC3_FR`).

### Section 1 (top ~1/3) — MONITORING  ("hackerish" live dashboard)
Live gauges + braille/sparkline graphs for:
- Disk: total storage, and storage occupied **by local models only** (sum of `/api/tags`
  sizes, or size of the `OLLAMA_MODELS` dir).
- RAM: total vs in-use.
- VRAM: total vs in-use (per GPU).
- SSD read/write throughput (bytes/s), sampled over time → sparkline.
> Data source note: **Ollama does NOT provide any of this** except VRAM used *by loaded
> models*. Use `psutil` (RAM, disk usage, disk_io_counters) and `pynvml`/`nvidia-ml-py`
> (`nvidia-smi`) for VRAM total/used + GPU util/temp/power. AMD → `rocm-smi`.

### Section 2 (middle ~1/3) — GPU + RUNTIME CONTROLS
- GPU selection: checkbox per detected GPU → `CUDA_VISIBLE_DEVICES` (use UUIDs, more reliable).
- Multi-GPU spread toggle → `OLLAMA_SCHED_SPREAD=1`.
- Env knobs: context window / `OLLAMA_CONTEXT_LENGTH`, flash attention
  (`OLLAMA_FLASH_ATTENTION`), KV cache type (`OLLAMA_KV_CACHE_TYPE`: f16/q8_0/q4_0),
  keep-model-loaded (`OLLAMA_KEEP_ALIVE`), `OLLAMA_NUM_PARALLEL`, `OLLAMA_MAX_LOADED_MODELS`.
- Per-request options (apply live, no restart): `num_ctx`, `num_gpu` (layers on GPU),
  `main_gpu`, `keep_alive`, `num_batch`, `temperature`, `num_predict`.

> ⚠️ REALITY CHECK on "split ratio": Ollama does **not** accept a manual per-GPU tensor-split
> ratio (unlike raw llama.cpp `--tensor-split`). It auto-distributes layers. What we can
> actually control = which GPUs are visible, whether to spread, and total `num_gpu` layers.
> So "GPU split ratio slider validated by Ollama" is not a native feature — reframe as those
> three controls, and only pursue true tensor-split if we later shell out to llama.cpp.
> ⚠️ Env vars (flash attention, KV cache, sched spread, GPU visibility, default keep-alive)
> require **restarting the Ollama server** to take effect. Per-request `options` apply
> immediately. The UI must label which is which and offer a "write env + restart server"
> action for the env-var group.

### Section 3 (bottom ~1/3) — PER-PASS ASSIGNMENT
4 vertical columns, each a **separate table** (not one shared table), identical height +
width (evenly divide the pane width like the selector), 4 cells each, evenly spaced with
padding. Columns = Pass A · Pass B · Score · (placeholder). Rows per column:
1. Step name (Pass A / Pass B / Score / ph).
2. Model — placeholder now → later a **dropdown** populated from `/api/tags`.
3. Input file — placeholder now → later a **browse-file** picker.
4. Output file — placeholder now → later a browse/target picker.
Selections persist to config (feed `EXTRACT_MODEL`/`COVERAGE_MODEL`/`SCORE_MODEL` in
`scripts/llm.py`, and the scan input/output paths).

---

## What Ollama exposes (authoritative capability map)

READ:
- `GET /api/tags` (`ollama.list()`): installed models — name, size (bytes on disk), digest,
  modified_at, details {family, parameter_size, quantization_level, format}.
- `GET /api/ps` (`ollama.ps()`): loaded models — name, size (total), **size_vram** (bytes in
  GPU), **expires_at** (auto-unload time), context_length, details. size vs size_vram ⇒ the
  CPU/GPU split %.
- `POST /api/show` (`ollama.show()`): modelfile, parameters, template, license, and model_info
  (context length, embedding length, block count, quantization…).
- `GET /api/version`: server version.
- Per-response metrics from generate/chat: total_duration, load_duration, prompt_eval_count,
  prompt_eval_duration, eval_count, eval_duration ⇒ **tokens/sec**, load time.

WRITE / CONTROL:
- Per-request `options` (llama.cpp): num_ctx, num_predict, num_gpu, main_gpu, low_vram,
  num_batch, num_thread, num_keep, use_mmap, use_mlock, temperature, top_p/k, seed, stop…
- `keep_alive` per request ("5m", "-1"=forever, "0"=unload now).
- Model mgmt: pull, push, create, copy, delete; load (generate w/ keep_alive) / unload
  (`ollama stop` or keep_alive=0).
- Server env vars (restart required): OLLAMA_KEEP_ALIVE, OLLAMA_FLASH_ATTENTION,
  OLLAMA_KV_CACHE_TYPE, OLLAMA_NUM_PARALLEL, OLLAMA_MAX_LOADED_MODELS, OLLAMA_MAX_QUEUE,
  OLLAMA_SCHED_SPREAD, OLLAMA_GPU_OVERHEAD, OLLAMA_CONTEXT_LENGTH, OLLAMA_MODELS, OLLAMA_HOST,
  OLLAMA_LOAD_TIMEOUT; GPU pick via CUDA_VISIBLE_DEVICES / HIP_VISIBLE_DEVICES.

NOT from Ollama (needs OS/GPU libs): host RAM, total/free VRAM, disk capacity, SSD I/O,
GPU temp/util/power → `psutil` + `pynvml`/`nvidia-ml-py` (+ `rocm-smi` for AMD).

---

## The 10 features for the Model page

1. **Live resource monitor** (Section 1): RAM / VRAM / disk gauges + SSD read/write sparkline
   (psutil + pynvml). Gradient bars, braille graphs.
2. **Loaded-models panel** (`/api/ps`): each model in VRAM, its size_vram, CPU/GPU split %,
   and a live `expires_at` countdown, with an **Unload** action (keep_alive=0 / `ollama stop`).
3. **Installed-model catalog** (`/api/tags`): name, size, params, quant; ✓ if loaded. Feeds
   the per-pass dropdowns.
4. **Per-pass assignment table** (Section 3): 4 columns × 4 rows (step / model / input /
   output); persists to config and drives `scripts/llm.py`.
5. **GPU control**: device checkboxes → CUDA_VISIBLE_DEVICES, spread toggle
   (OLLAMA_SCHED_SPREAD), num_gpu layers, main_gpu — with restart-required badges.
6. **Live runtime tuning**: per-request options that take effect immediately — num_ctx,
   keep_alive, num_batch, temperature, num_predict — with min/max validation.
7. **Server env editor**: OLLAMA_FLASH_ATTENTION, OLLAMA_KV_CACHE_TYPE (f16/q8_0/q4_0),
   OLLAMA_NUM_PARALLEL, OLLAMA_MAX_LOADED_MODELS, default OLLAMA_KEEP_ALIVE → "write env +
   restart" action.
8. **Throughput / benchmark meter**: a "test model" button runs a tiny generate and shows
   tokens/sec, load time, eval time from response metrics — live tok/s gauge.
9. **Model info inspector** (`/api/show`): context length, quant, param size, license,
   template — shown when a catalog row is focused.
10. **VRAM fit predictor**: compare a pass's model size_vram vs free VRAM; warn on likely OOM
    and flag when A→B/C model swaps force a reload (ties to the gemma4 ↔ qwen3-a3b swap note).

---

## Dependencies to add (later, when building this view)
`psutil` (RAM/disk/IO), `nvidia-ml-py` (aka pynvml; VRAM/util/temp), optional
`textual-plotext` (braille charts). Add to pyproject when the view is implemented.

## Visual references (make it look insane)
- **btop / bpytop** — gold standard hackerish monitor: braille graphs, gradient meters,
  themes (block / braille / TTY graph styles). Study its CPU/GPU/mem meters.
- **nvitop** — GPU monitor; great VRAM/util visual language.
- **k9s** — multi-panel navigable layout + keybind aesthetic.
- **Textual widgets**: `Sparkline` (animated via set_interval), `Digits` (big 7-seg headline
  numbers), `ProgressBar`, `Rule`, `DataTable`. `textual-plotext`/`plotext` for braille
  line/bar "dot-matrix" charts. Gradient bar fills via Rich color interpolation.
- **Bullet graph** concept — compact value-vs-capacity bars, ideal for VRAM used/total.
- Galleries: `rothgar/awesome-tuis`, `awesome-textualize-projects`; run `python -m textual`
  for the built-in widget demo.
- Aesthetic: keep the Solarized high-contrast base; map load→color (cyan→green→yellow→red);
  use block/braille chars (▁▂▃▄▅▆▇█ ⣿) and animate at ~4–10 Hz.

## Implementation notes for future me
- Reuse the equal-cell math from `app.py::_relayout` for Section 3's 4×4 tables and for the
  three section split (integer-equal, recompute on resize).
- Keep every fraction/color/threshold in `gui_env.py` (add a `MODEL_*` block).
- Poll monitors on a timer (`set_interval`), not on the render path; cache Ollama reads.
- Probe each Ollama endpoint's real JSON shape once before wiring widgets to it.
