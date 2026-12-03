# Tasks

## 0. Design gate

- [x] 0.1 Design approved on the canvas https://claude.ai/artifact/NQC9AdvxLf5uUGXkEQZj1C (2026-12-03); the rule and the pill's words changed afterwards on the user's request
- [x] 0.2 Revert the prototype edits in `frontend/src` before task 1.1, and verify that `git status` shows no change under `frontend/src`

## 1. Frontend (D1, D2)

- [x] 1.1 `lib/unsettled-links.ts`: `LONG_FAILING_TRIES`, `LONG_FAILING_DAYS`, `daysInList`, `isLongFailing` (D1), with docstrings. Test first: the web-ui scenarios „Two tries far apart“, „Daily tries“ (also 71 hours: not long-failing), „One old failure“ and „Two tries on one day“ on `isLongFailing`, a settled row not long-failing, and `daysInList` of the scenario „Nine days“
- [x] 1.2 `UnsettledLinksView`: the sorted `open` array used for rendering and focus moves, „Alle erneut versuchen“ in the served order, the pill and the advice in `LinkRow`, the head's long-failing count (D2); update the `UnsettledLinksView` and `LinkRow` docstrings. Test first: the web-ui scenarios „Nine days“, „Advice shown“, „Long-failing link with an older try“, „Long-failing link in a run“, „Settled by hand“, „Hand outcome undone“, „Retry with a long-failing link“, „Long-failing links in the head“, „One long-failing link“ and „No long-failing link“; after removing the first long-failing row the focus goes to the next row of the sorted list; „Alle erneut versuchen“ sends the rows in the served order

## 2. Demo persona and whole-change checks

- [ ] 2.1 Demo persona per D3: `Flutter Developer · Demo Co. Birch` enters the list 4 days before its last try; regenerate the fixture; `test_demo_persona.py` checks that exactly one open demo link has at least 2 tries and a last try at least 3 days after its entry
- [ ] 2.2 e2e: extend `test_mailbox_walkthrough.py` after the run that leaves a link in „Offene Links“ (around line 418): write that row through `update_unsettled_links` in the test's data root with `tries: 2` and `added_at` 4 days before its `last_tried_at`, reload „Offene Links“, and check that the row shows „Über 4 Tage erfolglos“ and the advice, and that the head reads „1 offener Link, zum Entscheiden“. At 390 px width, check by bounding boxes that the pill stays inside the row. Then restore the row's `tries: 1` and its original `added_at`, since the walkthrough later asserts the tries (around lines 558, 632 and 647). Verify after a frontend build (`uv run --directory backend pytest -m e2e`)
- [ ] 2.3 Run `uv run --directory backend ruff check`, `uv run --directory backend pytest`, `rtk proxy npm --prefix frontend run lint`, `npm --prefix frontend test` and `npm --prefix frontend run build`. Click through in the browser against the canvas: the pill, the advice, the order, the head, a hand outcome and its undo, and the phone width
- [ ] 2.4 Update the README where it describes „Offene Links“, and `AGENTS.md` (Current state: add this change, drop the oldest entry). Verify that neither names a real posting or sender
