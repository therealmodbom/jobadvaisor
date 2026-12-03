# Design

## Context

See proposal.md (Why). `GET /unsettled-links` serves each row of `unsettled-links.json` with `tries`, `added_at` and `last_tried_at` (`AlertRuns.unsettled` in `intake/alert_runs.py`). `_settled` counts a try only for an entry that ended `failed`, and a stored, duplicate or closed entry removes its row. Every try of a row therefore failed, and `last_tried_at` is the time of the last failed try.

`UnsettledLinksView` (`views/UnsettledLinksView.tsx`) splits the rows into `open` and `settled`. Its focus moves after a removal or a hand outcome go to `open[index + 1]`. „Alle erneut versuchen“ sends `open.slice(0, MAX_RETRY)`. `lib/unsettled-links.ts` already exports `handMark` for the mark of a hand-settled link, so this change names its state „long-failing“, not „marked“.

Why the app judges a link by its time in the list and its tries: [ADR 0023](../../../../docs/decisions/0023-long-failing-link-judged-by-time-in-the-list-and-tries.md).

## Goals / Non-Goals

**Goals:**
- The rule reads only fields the list already serves, so existing rows are judged at once.

**Non-Goals:**
- A backend reader of the rule. The pick lists, the run view and the badge ignore it.

## Decisions

### D1 The rule in the frontend

`lib/unsettled-links.ts` holds `LONG_FAILING_TRIES = 2` and `LONG_FAILING_DAYS = 3`, and two functions:

- `daysInList(link)`: the whole days between `added_at` and `last_tried_at` (`Math.floor` of the difference in milliseconds over 86 400 000), or 0 without `last_tried_at`. The difference of two instants needs no time zone.
- `isLongFailing(link)`: `settled` null, `tries >= LONG_FAILING_TRIES` and `daysInList(link) >= LONG_FAILING_DAYS`.

### D2 View

The approved design is the canvas [Offene Links: Markierung nach mehreren Fehltagen (#187)](https://claude.ai/artifact/NQC9AdvxLf5uUGXkEQZj1C), re-captured with the new rule. The prototype behind its screenshots is saved outside the repository; the canvas and the specs are the reference.

- **`UnsettledLinksView`:** `open` becomes the long-failing open rows followed by the other open rows, each group in the served order. The view renders the list from this one array and computes the focus targets from it, so `open[index + 1]` names the row below the acted-on row.
- **„Alle erneut versuchen“:** the button keeps the served order for its `MAX_RETRY` cap. A long-failing link is the least likely to settle, so it does not take a place of the cap first.
- **Head:** for a single open link that is long-failing, the view appends `, zum Entscheiden`. Otherwise it appends `, n davon zum Entscheiden` while `n > 0` links are long-failing.
- **`LinkRow`:** a long-failing row shows a pill next to the outcome word: `CalendarX` icon and „Über n Tage erfolglos“, bold, in the foreground colour with a border. The outcome word and the pill share one line that wraps on a phone. The row shows the advice sentence after its state texts and before `AttemptDetails`, also while the row is `in_run`: the buttons are free again once the run has fetched the link. The pill and the advice add no row colour.

### D3 Demo persona

The open demo link `Flutter Developer · Demo Co. Birch` (`state: "unclear"`, `tries: 2`) enters the list 4 days before its last try instead of 2, so the demo shows one long-failing link. `test_demo_persona.py` checks that exactly one open demo link meets the rule.

### D4 Evaluation

No LLM-backed behavior changes, so no eval. Regression tests only: the frontend rule, pill, order and head, the demo persona, and the e2e walkthrough.

## Risks / Trade-offs

- **A failure on the app's side counts as a try.** `add_entry` reports any exception of the intake as `failed`, also an outage of the model provider, and `_settled` counts it. Two such tries 3 days apart make a link long-failing, and the advice then overstates. → Accepted: the advice says „vermutlich“, the row's attempts show the reason, and „Erneut versuchen“ stays available.
- **A row that entered the list as not reached.** Its time in the list starts before its first failed try, so two failed tries on one day make it long-failing if it waited at least 3 days before. → Accepted: the user took the link into three runs by then. ADR 0023 names this limit.
- **A link that failed once long ago.** It is not long-failing until a new try fails. → Accepted: one failure does not show that the link fails for good, and the next try often settles it.

## Migration Plan

- Deploy as usual. No data migration and no schema change; rollback needs no step.
