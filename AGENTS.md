# Repository Guidelines

## Project Structure & Module Organization
Source code lives in `src/icnet_qq_collector/`. Use `cli.py` as the entry point, `visual_pipeline.py` and `desktop.py` for the macOS desktop-first flow, and `pipeline.py`, `browser.py`, and `extractor.py` for the DrissionPage attach-only browser path. Put shared OCR, config, and schema logic in `ocr.py`, `vision.py`, `config.py`, and `schemas.py`. Keep reference notes in `docs/`, screenshots in `data/screenshots/`, exports in `data/output/`, and future tests in `tests/`.

## Build, Test, and Development Commands
Set up a local environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e . --no-build-isolation
```

Run a one-row visual smoke test against the current logged-in Chrome window:

```bash
python -m icnet_qq_collector inspect --mode visual --part-no ICM-42688-P --max-pages 1 --max-rows 1
```

Or use the installed script entrypoint:

```bash
icnet-qq-collector inspect --mode visual --part-no ICM-42688-P --max-pages 1 --max-rows 1
```

Run the auxiliary Drission attach path:

```bash
python -m icnet_qq_collector inspect --mode drission --part-no ICM-42688-P --chrome-debug-address 127.0.0.1:9222
```

Use `python3 -m compileall src` for a quick syntax check. If you add tests, run `pytest -q`.

## Coding Style & Naming Conventions
Use 4-space indentation. Follow Python naming conventions: `snake_case` for modules, functions, and variables, and `PascalCase` for dataclasses and controller classes. Add type hints when they improve readability. Keep modules narrow in scope; prefer helpers over growing `cli.py` or pipeline files into mixed-responsibility scripts. No formatter or linter is configured, so match surrounding style and keep imports tidy.

## Testing Guidelines
There is no committed test suite yet. For non-trivial changes, add focused `pytest` cases under `tests/test_<module>.py`. Prioritize unit tests for OCR parsing, row grouping, config handling, and export logic. Treat browser and desktop automation checks as manual smoke tests because they depend on macOS permissions, a visible display, and a logged-in Chrome session.

## Commit & Pull Request Guidelines
No Git history is available in this workspace, so use short imperative commit messages such as `Handle PaddleOCR 3.x API changes`. In pull requests, explain what changed and why, list the commands you ran, note any required macOS permissions or Chrome setup, and include screenshots or logs when OCR, hover timing, or desktop behavior changes.

## Security & Configuration Tips
Do not commit `.venv/`, `.chrome-profile/`, screenshots, or exported CSV/XLSX files. Treat scraped data, logged-in browser sessions, and local Chrome profiles as sensitive artifacts. When working on the visual flow, prefer the user’s current logged-in Chrome window unless a task explicitly requires a fresh profile.
