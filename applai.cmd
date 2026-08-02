@echo off
REM applai.cmd — double-clickable launcher for the applAI terminal GUI.
REM
REM This is a POINTER, not a build. It runs gui/app.py straight from source every time,
REM so any edit to gui/*.py or scripts/*.py is live on the next launch. Never freeze this
REM into an .exe (PyInstaller etc.) — that would copy the source and reintroduce a rebuild
REM step for every change.
REM
REM %~dp0 is the folder holding THIS file (= the project root, v1\). Setting cwd here is
REM REQUIRED, not cosmetic: scripts/extract_bullets.py, pass_a_extract.py, pass_b_coverage.py
REM and score_jobs.py all open cwd-relative paths ("bullets.json", "myProfile.md",
REM "config/*.json"). Launch with the wrong cwd and the bullets pass silently writes
REM bullets_checking.json somewhere else while the GUI keeps reading the real one.

cd /d "%~dp0"

REM --- optional per-launch model overrides (see scripts/llm.py) ------------------------
REM Left commented on purpose: uncomment only if you want the GUI to use different models
REM than `uv run python scripts/...` does. Note the default BULLET_MODEL
REM (qwen3:30b-a3b-instruct-2507-q4_K_M) has crashed llama-server with a CUDA error on this
REM machine; qwen3.5:9b is the known-good fallback.
REM set "BULLET_MODEL=qwen3.5:9b"
REM set "EXTRACT_MODEL=qwen3.5:9b"
REM
REM OLLAMA_FLASH_ATTENTION / OLLAMA_KV_CACHE_TYPE do NOT belong here — they are read by the
REM Ollama *server*, not by this client, so setting them in this window has no effect.
REM Set them for the ollama service and restart it.

".venv\Scripts\python.exe" "gui\app.py"

REM Clean exit (q) closes the window. A crash pauses so the traceback stays readable.
if errorlevel 1 pause
