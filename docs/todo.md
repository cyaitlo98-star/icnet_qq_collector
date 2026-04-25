# Visual Debug TODO

## Current Goal

Stabilize the `visual` collection path against the user's current logged-in Chrome window without opening a new browser window.

## Checklist

- [x] Verify the current front Chrome window is the intended ICNET page before starting automation.
- [x] Run a one-row `visual` debug pass with `--max-pages 1 --max-rows 1 --log-level DEBUG`.
- [x] Confirm homepage search input is located from the cropped search region.
- [x] Confirm the orange `查型号` submit action actually transitions to a results page.
- [x] Confirm a new `results_*.png` screenshot contains the supplier results area rather than the homepage.
- [x] Confirm OCR extracts at least one plausible supplier row.
- [x] Update `docs/restart_runbook.md` with the newest validated stopping point.
- [ ] Make field-to-column mapping stable for rows 1..N.
- [ ] Resolve QQ hover so at least one row returns a real `qq_number`.
- [ ] Decide whether the current page truly exposes a hoverable QQ icon for each supplier row or if another column/interaction is required.

## Known Risks

- The script controls the current front Chrome tab and can interrupt whatever page is active.
- ICNET may render homepage suggestions without performing a real search if submit misses.
- Retina display coordinate differences can break OCR-to-click alignment if screenshot and mouse coordinate spaces drift.
- The results page may show upgrade popups that temporarily block OCR until dismissed.
- Current supplier-row extraction works, but QQ hover is still failing after multiple candidate hover points on the first three rows.
