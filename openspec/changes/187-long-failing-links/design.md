# Design

## Context

See proposal.md (Why). The list of unsettled links lives in `unsettled-links.json` (`UnsettledLinks`, `UnsettledLink` in `data/models.py`). `AlertRuns` (`intake/alert_runs.py`) keeps it. The worker writes `_settled` for each ended entry under `write_gate`; `_settled` is the only place that counts a try, and it runs only for an entry that ended `failed`. `_ended` replays a failed write through `_settled` with that entry's own end time. A `not_reached` row comes from `_taken` and `_ended`, which count no try. `unsettled()` serves the rows to `GET /unsettled-links`. Every model rejects unknown fields (`Entity`, `extra="forbid"`).

A row leaves the list when a try stores it, finds it a duplicate or finds it closed. Every `last_tried_at` on a row is therefore the time of a failed try.

`UnsettledLinksView` (`views/UnsettledLinksView.tsx`) splits the rows into `open` and `settled`. Its focus moves after a removal or a hand outcome go to `open[index + 1]`. `whenLabel` (`lib/german.ts`) formats every date of a row in the browser's time zone, and vitest pins that zone to Europe/Berlin (`vite.config.ts`).

Why the browser counts the days from stored times: [ADR 0023](../../../docs/decisions/0023-failed-days-counted-in-the-browser-from-stored-times.md).

## Goals / Non-Goals

**Goals:**
- One write point: `_settled` records a failed try's time where it counts the try.
- The mark uses the time zone of the row's dates.

**Non-Goals:**
- A backend reader of the mark. The pick lists, the run view and the badge ignore it.

## Decisions

### D1 The row field

`UnsettledLink.failed_at: list[AwareDatetime] | None = None`. `None` means the row was written before this change; an empty list means a row without failed tries. The schema file is regenerated, and the schema version stays `1`.

### D2 Recording a failed try

`_settled` computes the new list for a failed entry in one helper, `_with_failure(row, now)`:

1. The helper starts from `row.failed_at`. For `None` it starts from `[row.last_tried_at]`, or `[]` without a last try (the seed of the legacy row).
2. The helper adds `now` and groups the times by their UTC date.
3. The helper keeps the first and the last time of each date, for the newest `MAX_FAILED_DATES` (10) dates, sorted.

A new row that `_settled` creates for a failed link (a hand edit removed it) starts with `failed_at: []` before the helper runs. `_taken` creates new rows with `failed_at: []` too. `settle` and `remove` leave the field as it is, so an undo of a hand outcome restores the mark.

Rejected: one time per UTC date. A try at 23:30 UTC and one at 08:00 UTC on the same UTC date fall on two local days in Berlin, and one time would hide one of them.

### D3 Serving the times

`unsettled()` serves `failed_at` for every row. For a row with `failed_at` `None` it serves the same seed as D2 step 1, so the browser sees the legacy row's one day before the next failed try writes it. The helper for the seed is shared with D2.

### D4 Frontend

The approved design is the canvas [Offene Links: Markierung nach mehreren Fehltagen (#187)](https://claude.ai/artifact/NQC9AdvxLf5uUGXkEQZj1C). The prototype behind its screenshots is saved outside the repository; the canvas and the specs are the reference.

- **`lib/unsettled-links.ts`:** the type gains `failed_at: string[]`. `MARK_DAYS = 3`. `failedDays(link)` counts the distinct calendar days of `failed_at` in the browser's time zone (`new Date(iso).toDateString()`). `isMarked(link)` is true for an open row (`settled` null) with `failedDays >= MARK_DAYS`.
- **`UnsettledLinksView`:** `open` becomes the marked open rows followed by the other open rows, each group in the served order. The view renders the list from this one array and computes the focus targets from it, so `open[index + 1]` names the row below the acted-on row. The head adds `, n davon zum Entscheiden` after the open count while `n > 0`.
- **`LinkRow`:** a marked row shows a pill next to the outcome word: `CalendarX` icon and „An n Tagen fehlgeschlagen“, bold, in the foreground colour with a border. The outcome word and the pill share one line that wraps on a phone. The row shows the sentence of the spec after its state texts and before `AttemptDetails`. The row itself stays neutral, also while `waiting`.

### D5 Demo persona

The open demo link `Android Developer · Demo Co. Alder` (`state: "unread"`) gets three failed tries on three dates, each at 08:00 UTC, and `tries: 3`. The times lie far from midnight, so the e2e walkthrough and the README script read the same mark in every time zone a test machine uses. `test_demo_persona.py` checks that exactly one open demo link is marked.

### D6 Evaluation

No LLM-backed behavior changes, so no eval. Regression tests only: the model and schema, `_with_failure`, `_settled`, `unsettled()`, the demo persona, the frontend day count, mark, order and head, and the e2e walkthrough.

## Risks / Trade-offs

- **Rollback.** An older release rejects a row with `failed_at` (unknown field), so the whole list reads as unreadable and every run is refused (503). → An operator removes the `failed_at` fields from `unsettled-links.json` before a rollback. The Migration Plan names this step.
- **Days before this change.** A legacy row counts only the day of its last try, so a link that failed for weeks needs two more failed days for the mark. → Accepted: `tries` alone cannot be split into days.
- **A browser in another time zone.** The mark follows the browser that shows the list, so two devices in different zones can disagree near midnight. → Accepted: the row's dates disagree in the same way.

## Migration Plan

- Deploy as usual. No data migration: existing rows have no `failed_at`, and the list serves the seed from `last_tried_at`.
- Rollback: strip `failed_at` from `unsettled-links.json` in the data repository, then deploy the older release.
