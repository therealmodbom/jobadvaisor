# Tasks

## 0. Design gate

- [x] 0.1 Design approved on the canvas https://claude.ai/artifact/NQC9AdvxLf5uUGXkEQZj1C (2026-12-03); the rule and the words of the mark changed afterwards on the user's request
- [x] 0.2 Revert the prototype edits in `frontend/src` before task 1.1, and verify that `git status` shows no change under `frontend/src`

## 1. Frontend (D1, D2)

- [ ] 1.1 `lib/unsettled-links.ts`: `MARK_TRIES`, `MARK_DAYS`, `failedDays`, `isMarked` (D1), with docstrings. Test first: the web-ui scenarios „Two tries far apart“, „Daily tries“ (also 71 hours: no mark), „One old failure“ and „Two tries on one day“ on `isMarked`, a settled row not marked, and `failedDays` of the scenario „Nine days“
- [ ] 1.2 `UnsettledLinksView`: the sorted `open` array used for rendering and focus moves, the pill and the advice in `LinkRow`, the head's marked count (D2); update the `UnsettledLinksView` and `LinkRow` docstrings. Test first: the web-ui scenarios „Nine days“, „Advice shown“, „Marked link with an older try“, „Marked link in a run“, „Settled by hand“, „Hand outcome undone“, „Retry with a marked link“, „Marked links in the head“, „One marked link“ and „Head without settled links“; after removing the first marked row the focus goes to the next row of the sorted list

## 2. Demo persona and whole-change checks

- [ ] 2.1 Demo persona per D3: `Flutter Developer · Demo Co. Birch` enters the list 4 days before its last try; regenerate the fixture; `test_demo_persona.py` checks that exactly one open demo link has at least 2 tries and a last try at least 3 days after its entry. Fix tests that read that row's dates
- [ ] 2.2 e2e: extend `test_mailbox_walkthrough.py` after the run that leaves a link in „Offene Links“: write that row through `update_unsettled_links` in the test's data root with `tries: 2` and `added_at` 4 days before its `last_tried_at`, reload „Offene Links“, and check that the row is first, shows „Über 4 Tage erfolglos“ and the advice, and that the head reads „1 offener Link, zum Entscheiden“; restore the row before the walkthrough goes on. At 390 px width, check by bounding boxes that the pill stays inside the row. Verify after a frontend build (`uv run --directory backend pytest -m e2e`)
- [ ] 2.3 Run `uv run --directory backend ruff check`, `uv run --directory backend pytest`, `rtk proxy npm --prefix frontend run lint`, `npm --prefix frontend test` and `npm --prefix frontend run build`. Click through in the browser against the canvas: the mark, the order, the head, a hand outcome and its undo, and the phone width
- [ ] 2.4 Update the README where it describes „Offene Links“, and `AGENTS.md` (Current state: add this change, drop the oldest entry). Verify that neither names a real posting or sender
