# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Common commands

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e . --no-build-isolation
```

Quick syntax check:

```bash
python3 -m compileall src
```

Run the default visual smoke test against the current logged-in Chrome window:

```bash
python -m icnet_qq_collector inspect --mode visual --part-no ICM-42688-P --max-pages 1 --max-rows 1
```

Run the auxiliary Drission attach mode:

```bash
python -m icnet_qq_collector inspect --mode drission --part-no ICM-42688-P --chrome-debug-address 127.0.0.1:9222 --max-pages 1 --max-rows 1
```

Installed entrypoint:

```bash
icnet-qq-collector inspect --mode visual --part-no ICM-42688-P
```

There is no committed test suite yet. If tests are added, use:

```bash
pytest -q
pytest -q tests/test_some_module.py
pytest -q -k keyword
```

## High-level architecture

The package is a two-path ICNET collector built around the same output schema:

- `src/icnet_qq_collector/cli.py` selects the execution mode and builds `RuntimeConfig`.
- `src/icnet_qq_collector/config.py` is the shared runtime/config surface: filesystem locations, Chrome attach settings, OCR/hover timings, screenshot regions, and ICNET URL classification.
- `src/icnet_qq_collector/schemas.py` defines the exported record shape. Both automation paths should keep writing `CompanyRecord` with the same fields (`qq_number`, `qq_source`, `capture_status`, `remark`, etc.).

### Visual-first path

Use this for real collection on the protected site.

- `src/icnet_qq_collector/visual_pipeline.py` is the main production flow.
- `src/icnet_qq_collector/desktop.py` performs macOS desktop control against the foreground Chrome window/tab.
- `src/icnet_qq_collector/vision.py` groups OCR boxes into visible table rows.
- `src/icnet_qq_collector/ocr.py` extracts numeric candidates from screenshots and hover captures.

Visual mode works by:
1. Taking over the current logged-in Chrome tab or another already-open ICNET tab.
2. Navigating from the homepage search box into results.
3. OCRing the visible results region and grouping rows.
4. Hovering the inferred QQ area row by row and OCRing the hover region.
5. Clicking pagination controls and repeating until `--max-pages` is reached or no next page is found.

When changing visual mode, preserve this assumption: it should operate through the real frontmost Chrome window, not DevTools or a fresh automated browser.

### Drission attach-only path

Use this as a secondary/debugging path.

- `src/icnet_qq_collector/pipeline.py` wires browser setup to extraction/export.
- `src/icnet_qq_collector/browser.py` is intentionally attach-only: it requires `--chrome-debug-address` and must connect to an existing logged-in Chrome session instead of launching a new browser.
- `src/icnet_qq_collector/extractor.py` performs DOM-based row extraction, hover probing, pagination, and export. It tries QQ extraction in this order: tooltip text, hover-triggered network capture, then OCR fallback from a local screenshot.
- `src/icnet_qq_collector/human_ops.py` keeps browser-driven actions less mechanical by adding delays, hover movement, and stability waits.

### Data and artifacts

- Exports go to `data/output/`.
- Hover/debug screenshots go to `data/screenshots/`.
- The repository keeps a local automation profile directory at `.chrome-profile/`, but current Drission mode is attach-only and should not be changed back to spawning a fresh browser unless the docs and workflow change together.

## Working norms specific to this repo

- Prefer `visual` mode unless the task explicitly calls for DOM/debug inspection.
- Treat login state as external state owned by the user's Chrome session. Do not add flows that assume the script can log into ICNET itself.
- Keep the export schema stable unless the user explicitly asks to change output columns.
- If you touch row parsing, QQ extraction, or pagination, validate with a real smoke run and inspect the generated CSV plus any screenshots in `data/screenshots/`.
- `README.md`, `docs/flow.md`, and `AGENTS.md` describe the intended operating model; keep them in sync with code when behavior changes.
