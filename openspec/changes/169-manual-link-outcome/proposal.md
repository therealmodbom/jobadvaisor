# Proposal

## Why

A link stays in „Offene Links“ when an alert run cannot settle it, until a later run stores it or finds it closed, or the user removes it. The user can open such a link in the browser and see that the posting is closed or the page is gone. The app cannot record that finding. The link therefore stays in the list, a later mail offers it as new, and every run that takes it fetches it again ([#169 (Unsettled links, step 2: set a link's outcome by hand)](https://github.com/therealmodbom/jobadvaisor/issues/169), step 2 of [#175 (Unsettled links: a list of their own)](https://github.com/therealmodbom/jobadvaisor/issues/175)).

## What Changes

- **The user sets a link's outcome by hand in „Offene Links“.** Each open row gets a third button „Von Hand erledigen ▾“. Its menu offers „Stelle geschlossen“ and „Seite nicht erreichbar“, and one choice sets the outcome at once. Any open row qualifies, whatever its state (not read, not assessable, not reached): the user opened the link, and what the user saw is the evidence. The two outcomes have the same effect and differ only in the label the row shows.
- **Side effect: no alert run fetches a hand-settled link again.** A later run that takes the link, from a mailbox check, a pasted mail or a retry, skips it and reports it as settled by hand. A later pick list (mailbox check or pasted mail) shows the link as „Von dir als geschlossen markiert“ or „Von dir als nicht erreichbar markiert“, not selectable, with a link to „Offene Links“. A stored link shows „Schon gespeichert“ instead of that mark. A link the user enters by hand (one link, several links, a list import) is still fetched: that entry is an explicit request. The menu names the side effect, and the section names the exception.
- **The outcome is stored on the link's own row** in `unsettled-links.json`: the row keeps its last state and gains the hand outcome and the time it was set. No mail text, sender or subject is stored, as for every row today.
- **Settled links move to their own section.** „Von dir erledigt (n)“ below the open links, collapsed at first, lists them with the outcome, the date and a button „Rückgängig“. Undo moves the link back to the open links with its previous state, and the next run that takes it fetches it again. The head reads „3 offene Links · 2 von dir erledigt“; the second part links to the section. The badges and „Alle erneut versuchen“ count only open links.
- **The row buttons line up.** The three stacked buttons of a row are left-aligned in a column of 220 px (before: centred, 190 px), so the icons line up.
- **Guard while a run computes:** „Von Hand erledigen“ is disabled for a link the computing run still has to fetch, like „Entfernen“, with the same info icon.

The approved design is the canvas [Offene Links: Ausgang von Hand (#169)](https://claude.ai/artifact/7Bs3N8CLZpUvUrKkXWX7hV), approved on 2026-12-02 after two comment rounds.

## Non-goals

- Links a run judged closed: [#166 (Unsettled links, step 4: remember links a run judged closed)](https://github.com/therealmodbom/jobadvaisor/issues/166). The row field built here is the one #166 fills, with its own source of the outcome.
- Trying links again on their own ([#183 (Unsettled links, step 3: try a link again)](https://github.com/therealmodbom/jobadvaisor/issues/183)), recommending removal ([#187](https://github.com/therealmodbom/jobadvaisor/issues/187)), random order of a retry ([#188](https://github.com/therealmodbom/jobadvaisor/issues/188)).
- A per-entry control in the run view: the outcome is set only in „Offene Links“; the run view keeps its link „Offene Links ansehen“.
- Refusing a hand-settled link on a path the user types in (one link, several links, list import), and changing its row when such a path stores it: the row stays settled until the user undoes it.
- Changing the outcome of a settled link in one step: the user undoes it and chooses again.
- Removing a settled link: its row offers only „Rückgängig“. The API's removal still accepts a settled row, and the link is then fetched again by a later run.
- The left alignment in other views: it applies to the stacked row buttons of „Offene Links“ only.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `data-repository`: adds „Hand outcome stored on an unsettled link's row“.
- `posting-intake`:
  - Modifies „Unsettled links kept in a list“ (a run leaves a hand-settled row alone) and „Tries of an unsettled link“ (a skipped link counts no try).
  - Adds „Outcome of an unsettled link set by hand“, „Hand-settled link not fetched by an alert run“, „Hand-settled link marked in a pick list“, „Pick list while the unsettled links list is unreadable“ and „Hand outcome undone“.
- `web-ui`:
  - Modifies „Row of an unsettled link“ and „Remove an unsettled link“ (open rows only), „Count of unsettled links“ (settled links not counted), „Try unsettled links again“ (settled links not sent) and „Filter an alert run by outcome“ (one more filter).
  - Adds „Buttons of an open unsettled link's row“ (third button, alignment), „Set an unsettled link's outcome by hand“, „Links settled by hand“, „Text of the section of settled links“, „Undo a hand outcome in the list“, „Head of the unsettled links tab“, „Hand-settled entry in the pick list“ and „Hand-settled entry in a run“.

## Impact

- **Data repository:** `unsettled-links.json` rows gain an optional field; the schema file is regenerated. No schema version change: every file valid today stays valid.
- **Backend:**
  - `data/models.py`: `UnsettledLink.settled` (`{outcome, at}` or null).
  - `intake/alert_runs.py`: `_taken` leaves settled rows alone and reports their keys; `start` marks those entries settled in the run state, and `_run` skips them; `AlertRuns.settle(url, outcome)` sets or clears the outcome in one change, guarded like `remove`; `unsettled()` serves `settled`.
  - `intake/alert_mail.py`: `preview` marks entries whose link is settled by hand.
  - `api/app.py`: `PATCH /unsettled-links`; the preview and run answers carry the new fields.
- **Frontend:** `views/UnsettledLinksView.tsx` (menu, section, head), `lib/unsettled-links.ts` (count), `components/alert-pick.tsx` and `lib/alert.ts` (pick-list mark and lock), `components/alert-run.tsx` and `lib/alert-run.ts` (run row and filter), `api.ts`.
- **Docs:** ADR 0022 (the hand outcome lives on the unsettled link's row, not in a posting); `AGENTS.md` „Current state“.
- **Tests:** backend tests for the model, `AlertRuns` (settle, undo, skip, guard), `preview` and the route; frontend tests for the view, count, pick list and run row; the e2e walkthrough of „Offene Links“ (set, undo, phone layout at 390 px).
