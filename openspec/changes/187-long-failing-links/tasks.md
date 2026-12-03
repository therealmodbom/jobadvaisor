# Tasks

## 0. Design gate

- [x] 0.1 Design approved on the canvas https://claude.ai/artifact/NQC9AdvxLf5uUGXkEQZj1C (2026-12-03)
- [x] 0.2 Revert the prototype edits in `frontend/src` before task 1.1, and verify that `git status` shows no change under `frontend/src`

## 1. Backend (D1, D2, D3)

- [ ] 1.1 `UnsettledLink.failed_at` in `data/models.py` (D1), `schemas/unsettled-links.schema.json` regenerated (`uv run --directory backend python -m jobadvaisor.data.schemas`), schema version unchanged; update the `UnsettledLink` docstring. Test first: the data-repository scenarios „Row after failed tries“ (round-trip) and „File without times of failed tries“ (a file without the field loads, `failed_at` is `None`), a naive time refused, and `tests/test_schemas.py` passes
- [ ] 1.2 `_with_failure` and the shared seed helper (D2), `_settled` writing `failed_at` for a failed entry, `_taken` and the new row of `_settled` starting with `[]`, `unsettled()` serving `failed_at` with the seed (D3); update the docstrings of `_settled`, `_taken`, `unsettled` and the `GET /unsettled-links` route. Test first: the posting-intake scenarios „Failed try“, „Not reached“, „Skipped as settled“, „Row from before this change“, „Row never tried“, „Several tries on one day“ and „Many days“; a try at 23:30 UTC and one at 08:00 UTC on one UTC date both kept; the `_ended` replay of a failed write recording the entry's own end time; `settle` and its undo leaving `failed_at` unchanged; the API answer of `GET /unsettled-links` carrying `failed_at`

## 2. Frontend (D4)

- [ ] 2.1 `lib/unsettled-links.ts`: `failed_at` in the type, `MARK_DAYS`, `failedDays`, `isMarked`. Test first (vitest, zone Europe/Berlin): the web-ui scenarios „Three days“, „Several tries on two days“ and „Days in the browser's time zone“ on `failedDays` and `isMarked`, and a settled row not marked
- [ ] 2.2 `UnsettledLinksView`: the sorted `open` array used for rendering and focus moves, the pill and the sentence in `LinkRow`, the head's marked count; update the `UnsettledLinksView` and `LinkRow` docstrings. Test first: the web-ui scenarios „Four days“, „Advice shown“, „Marked link with an older try“, „Marked link in a run“, „Settled by hand“, „Hand outcome undone“, „Retry with a marked link“, „Marked links in the head“, „One marked link“ and „Head without settled links“; after removing the first marked row the focus goes to the next row of the sorted list

## 3. Demo persona and whole-change checks

- [ ] 3.1 Demo persona per D5: `Android Developer · Demo Co. Alder` with three failed tries at 08:00 UTC on three dates and `tries: 3`; regenerate the fixture; `test_demo_persona.py` checks exactly one marked open link. Fix tests that read that row's tries
- [ ] 3.2 e2e: extend `test_mailbox_walkthrough.py` (or the walkthrough that opens „Offene Links“ on the demo persona) to check that the marked demo link is the first open row with „An 3 Tagen fehlgeschlagen“ and the head names „1 davon zum Entscheiden“; at 390 px width, check by bounding boxes that the pill stays inside the row. Verify after a frontend build (`uv run --directory backend pytest -m e2e`)
- [ ] 3.3 Run `uv run --directory backend ruff check`, `uv run --directory backend pytest`, `rtk proxy npm --prefix frontend run lint`, `npm --prefix frontend test` and `npm --prefix frontend run build`. Click through in the browser against the canvas: the mark, the order, the head, a hand outcome and its undo, and the phone width
- [ ] 3.4 Run `uv run --directory backend python ../scripts/readme_images.py` and verify `docs/images/` is unchanged. Update the README where it describes „Offene Links“, and `AGENTS.md` (Current state: add this change, drop the oldest entry). Verify that neither names a real posting or sender
