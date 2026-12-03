# Proposal

## Why

A link stays in „Offene Links“ until a run settles it, the user settles it by hand („Von Hand erledigen“) or the user removes it. Some links fail on every try, for example when the host never lets the app read the page. In a long list, such a link looks the same as a link that failed once yesterday and will likely settle on the next run. The user therefore checks fresh failures again and again and overlooks the links that keep failing.

The list stores per link the number of tries and the time of the last try. It does not store on which days the tries failed, so the app cannot tell several tries on one day from tries on several days.

This change implements [#187 (Unsettled links: mark a link that failed on several days for a decision by hand)](https://github.com/therealmodbom/jobadvaisor/issues/187), part of [#175 (Unsettled links: a list of their own)](https://github.com/therealmodbom/jobadvaisor/issues/175).

## What Changes

- **Times of failed tries.** The app stores the time of each failed try on the link's row in `unsettled-links.json`. A failed try is one that ended „Nicht gelesen“ or „Nicht beurteilbar“. A link a run did not reach counts no failed try, since nothing was fetched. The stored times are bounded: per UTC date the app keeps the first and the last time, for the newest 10 dates.
- **Rows from before this change.** A row without stored times counts the time of its last try as its one failed try. The app writes that time into the row with the next failed try, so the earlier day is kept.
- **Mark for a decision by hand.** An open link whose tries failed on at least 3 different calendar days carries the mark „An n Tagen fehlgeschlagen“ next to its outcome word, and the sentence „Ein weiterer Versuch hilft hier vermutlich nicht. Öffne den Link selbst und erledige ihn von Hand, oder entferne ihn.“. Several failed tries on one day count as one day. The calendar day is the day in the browser's time zone, as every date on the row.
- **The mark is a hint only.** The link stays open until a run settles it, the user settles it by hand or the user removes it. „Alle erneut versuchen“ still sends it.
- **Settling by hand drops the mark, undoing it brings the mark back.** A link the user settles by hand moves into „Von dir erledigt“ without a mark. An undo of the hand outcome returns the link to the open list with its failed days, and the mark shows again.
- **Marked links first.** The open list shows the marked links first, then the other open links, each group in the order of today.
- **Head.** The head names the marked links, as in „4 offene Links, 2 davon zum Entscheiden · 1 von dir erledigt“.

The user approved the design on 2026-12-03: [Offene Links: Markierung nach mehreren Fehltagen (#187)](https://claude.ai/artifact/NQC9AdvxLf5uUGXkEQZj1C).

## Non-goals

- A setting for the threshold. The threshold is a constant of 3 days.
- A filter for the marked links.
- Automatic retries and whether they skip a marked link: [#183 (Unsettled links, step 3: try a link again)](https://github.com/therealmodbom/jobadvaisor/issues/183).
- Links a run judged closed ([#166 (Unsettled links, step 4: remember links a run judged closed)](https://github.com/therealmodbom/jobadvaisor/issues/166)) and a link entered by hand that is already open ([#192](https://github.com/therealmodbom/jobadvaisor/issues/192)).
- A mark in the pick list, the run view or the badge count.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `data-repository`: adds „Times of failed tries stored on an unsettled link's row“.
- `posting-intake`: adds „Failed tries of an unsettled link recorded“, „Rows without recorded failed tries“ and „Recorded failed tries bounded“.
- `web-ui`:
  - Modifies „Head of the unsettled links tab“ (names the marked links).
  - Adds „Link marked after failures on several days“, „Calendar day of a failed try“, „Mark only on an open link“, „Mark as a hint only“, „Words of the mark“, „Advice on a marked row“ and „Marked links first“.

## Impact

- **Data repository:** `unsettled-links.json` rows gain an optional field; the schema file is regenerated. No schema version change: every file valid today stays valid.
- **Backend:**
  - `data/models.py`: `UnsettledLink.failed_at` (a list of times, or null).
  - `intake/alert_runs.py`: `_settled` adds the time of a failed try to the row; `unsettled()` serves `failed_at`, for a row without the field derived from `last_tried_at`.
  - `data/demo_persona.py`: one open demo link failed on three days.
- **Frontend:** `lib/unsettled-links.ts` (type, day count, mark), `views/UnsettledLinksView.tsx` (mark, order, head).
- **Docs:** ADR 0023 (the browser counts the failed days from stored times); `AGENTS.md` „Current state“.
- **Tests:** backend tests for the model, `_settled` and `unsettled()`; frontend tests for the day count, the mark, the order and the head; the e2e walkthrough of „Offene Links“.
