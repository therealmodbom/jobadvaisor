# Proposal

## Why

A link stays in „Offene Links“ until a run settles it, the user settles it by hand („Von Hand erledigen“) or the user removes it. Some links fail on every try, for example when the host never lets the app read the page. In a long list, such a link looks the same as a link that failed once yesterday and will likely settle on the next run. The user therefore checks fresh failures again and again and overlooks the links that keep failing.

The user tries links again at irregular intervals. A rule that counts failed days flags a link late for a user who checks rarely, so the rule combines the number of tries with the time the link has been in the list.

This change implements [#187 (Unsettled links: mark a link that failed on several days for a decision by hand)](https://github.com/therealmodbom/jobadvaisor/issues/187), part of [#175 (Unsettled links: a list of their own)](https://github.com/therealmodbom/jobadvaisor/issues/175).

## What Changes

- **Long-failing links.** „Offene Links“ shows an open link as long-failing when it failed in at least 2 tries and its last try lies at least 3 days after it entered the list. A try is a run that ended the link as failed: „Erneut versuchen“, „Alle erneut versuchen“, or a run of an alert mail that lists the link again.
- **Only a new failed try counts.** The app measures the time up to the last try, not up to now. A link that failed once is not long-failing, however old it is, and neither is a link that failed twice on its first day.
- **Pill and advice.** A long-failing row shows the pill „Über n Tage erfolglos“ next to its outcome word, n the days between the link's entry into the list and its last try. The row also says „Ein weiterer Versuch hilft hier vermutlich nicht. Öffne den Link selbst und erledige ihn von Hand, oder entferne ihn.“.
- **A hint only.** The link stays open until a run settles it, the user settles it by hand or the user removes it. „Alle erneut versuchen“ still sends it.
- **Settling by hand hides the pill, undoing it shows the pill again.** A link the user settles by hand moves into „Von dir erledigt“ without the pill. An undo of the hand outcome returns the link to the open list with its tries and dates, and the pill shows again.
- **Long-failing links first.** The open list shows the long-failing links first, then the other open links, each group in the order of today.
- **Head.** The head names the long-failing links, as in „4 offene Links, 2 davon zum Entscheiden · 1 von dir erledigt“, or „1 offener Link, zum Entscheiden“ for a single long-failing link.
- **No new stored data.** The rule uses the row's existing number of tries, the time the link entered the list and the time of its last try.

The user approved the design on 2026-12-03: [Offene Links: Markierung nach mehreren Fehltagen (#187)](https://claude.ai/artifact/NQC9AdvxLf5uUGXkEQZj1C). The rule and the pill's words changed afterwards, from „An n Tagen fehlgeschlagen“ to „Über n Tage erfolglos“.

## Non-goals

- A setting for the thresholds. The thresholds are constants: 2 tries, 3 days.
- A filter for the long-failing links.
- The age of the posting itself. The app never read the posting, so it knows only how long the link has been in the list.
- Automatic retries and whether they skip a long-failing link: [#183 (Unsettled links, step 3: try a link again)](https://github.com/therealmodbom/jobadvaisor/issues/183).
- Links a run judged closed ([#166 (Unsettled links, step 4: remember links a run judged closed)](https://github.com/therealmodbom/jobadvaisor/issues/166)) and a link entered by hand that is already open ([#192 (Unsettled links: a link entered by hand that is already open)](https://github.com/therealmodbom/jobadvaisor/issues/192)).
- The pill in the pick list, the run view or the badge count.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `web-ui`: adds „Long-failing link“, „Long-failing only while open“, „Long-failing as a hint only“, „Pill of a long-failing link“, „Advice on a long-failing row“, „Long-failing links first“ and „Long-failing links in the head“.

## Impact

- **Data repository:** no change.
- **Backend:** `data/demo_persona.py` gives one open demo link an earlier entry date, so it is long-failing.
- **Frontend:** `lib/unsettled-links.ts` (the rule), `views/UnsettledLinksView.tsx` (pill, advice, order, head).
- **Docs:** ADR 0023 (the app judges a link by its time in the list and its tries, not by failed days); `AGENTS.md` „Current state“.
- **Tests:** frontend tests for the rule, the pill, the order and the head; the demo persona test; the e2e walkthrough of „Offene Links“.
