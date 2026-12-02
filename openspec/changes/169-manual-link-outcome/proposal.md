# Proposal

## Why

An alert run cannot always settle a link. Such a link stays in „Offene Links“ until a later run stores it or finds it closed, or until the user removes it.

The user can open the link in the browser and see that the posting is closed or the page is gone. The app cannot record this. The link therefore stays in the list, a later mail offers it as new, and every later run fetches it again.

This change implements [#169 (Unsettled links, step 2: set a link's outcome by hand)](https://github.com/therealmodbom/jobadvaisor/issues/169), step 2 of [#175 (Unsettled links: a list of their own)](https://github.com/therealmodbom/jobadvaisor/issues/175).

## What Changes

- **Set an outcome by hand.** Each open row in „Offene Links“ gets a third button, „Von Hand erledigen ▾“. Its menu offers „Stelle geschlossen“ and „Seite nicht erreichbar“. One click sets the outcome. Both outcomes have the same effect and differ only in their label. The button works on every open row, whatever its state, because the user has seen the page.
- **The app does not fetch the link again when a mail offers it or the user enters it.** Alert runs from a mailbox check, a pasted mail or a retry skip the link and report it as settled by hand. Pick lists show it as „Von dir als … markiert“, locked, with a link to „Offene Links“. „Anzeige hinzufügen“ refuses it too, for one link, several links and a list import, and shows the same mark and link. A stored link still shows „Schon gespeichert“. The menu names this side effect.
- **No exception for links entered by hand.** Long links are hard to recognise, so a link the user enters again is usually one the user has forgotten. The mark reminds the user of the earlier finding. To fetch the link anyway, the user undoes the outcome in „Offene Links“.
- **Undo.** Hand-settled links move into the section „Von dir erledigt (n)“ below the open links. The section is collapsed at first. Each of its rows has „Rückgängig“, which puts the link back with its previous state. The next run that takes the link fetches it again.
- **Counts.** The head of „Offene Links“ reads „3 offene Links · 2 von dir erledigt“, and its second part opens the section. The badges and „Alle erneut versuchen“ count open links only.
- **Storage.** The app stores the outcome and its time on the link's row in `unsettled-links.json`. The row keeps its last state. The row holds no mail text, sender or subject, as before.
- **Layout.** The three row buttons are left-aligned in a column of 220 px (before: centred, 190 px).
- **Guard.** „Von Hand erledigen“ is disabled, like „Entfernen“, while the computing run still has to fetch the link.

The user approved the design on 2026-12-02: [Offene Links: Ausgang von Hand (#169)](https://claude.ai/artifact/7Bs3N8CLZpUvUrKkXWX7hV).

## Non-goals

- Links that a run judges closed: [#166 (Unsettled links, step 4: remember links a run judged closed)](https://github.com/therealmodbom/jobadvaisor/issues/166). The change for #166 fills the field that this change builds.
- Retrying a single link ([#183 (Unsettled links, step 3: try a link again)](https://github.com/therealmodbom/jobadvaisor/issues/183)), recommending removal ([#187](https://github.com/therealmodbom/jobadvaisor/issues/187)), random retry order ([#188](https://github.com/therealmodbom/jobadvaisor/issues/188)).
- Setting the outcome in the run view. The run view keeps its link „Offene Links ansehen“.
- Changing an outcome in one step. The user undoes it and chooses again.
- Removing a settled link in the view. Its row offers only „Rückgängig“. The API still accepts the removal, and a later run then fetches the link again.
- Left-aligned buttons in other views.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `data-repository`: adds „Hand outcome stored on an unsettled link's row“.
- `posting-intake`:
  - Modifies „Unsettled links kept in a list“ (a run leaves a hand-settled row alone) and „Tries of an unsettled link“ (a skipped link counts no try).
  - Adds „Outcome of an unsettled link set by hand“, „Hand-settled link not fetched by an alert run“, „Hand-settled link entered by hand“, „Link entered while the unsettled links list is unreadable“, „Hand-settled link marked in a pick list“, „Pick list while the unsettled links list is unreadable“ and „Hand outcome undone“.
- `web-ui`:
  - Modifies „Row of an unsettled link“ and „Remove an unsettled link“ (open rows only), „Count of unsettled links“ (settled links not counted), „Try unsettled links again“ (settled links not sent) and „Filter an alert run by outcome“ (one more filter).
  - Adds „Buttons of an open unsettled link's row“ (third button, alignment), „Set an unsettled link's outcome by hand“, „Links settled by hand“, „Text of the section of settled links“, „Undo a hand outcome in the list“, „Head of the unsettled links tab“, „Hand-settled entry in the pick list“, „Hand-settled entry in a run“ and „Hand-settled link entered in „Anzeige hinzufügen““.

## Impact

- **Data repository:** `unsettled-links.json` rows gain an optional field; the schema file is regenerated. No schema version change: every file valid today stays valid.
- **Backend:**
  - `data/models.py`: `UnsettledLink.settled` (`{outcome, at}` or null).
  - `intake/alert_runs.py`: `_taken` leaves settled rows alone and reports their keys; `start` marks those entries settled in the run state, and `_run` skips them; `AlertRuns.settle(url, outcome)` sets or clears the outcome in one change, guarded like `remove`; `unsettled()` serves `settled`.
  - `intake/alert_mail.py`: `preview` marks entries whose link is settled by hand.
  - `intake/postings.py`: `add_from_url` refuses a hand-settled link before any fetch; `intake/imports.py` counts it as a new outcome.
  - `api/app.py`: `PATCH /unsettled-links`; the preview and run answers carry the new fields; `POST /postings` and `POST /postings/batch` answer a hand-settled link.
- **Frontend:** `views/UnsettledLinksView.tsx` (menu, section, head), `lib/unsettled-links.ts` (count), `components/alert-pick.tsx` and `lib/alert.ts` (pick-list mark and lock), `components/alert-run.tsx` and `lib/alert-run.ts` (run row and filter), `views/IntakeView.tsx` (one link, several links) and `views/ImportView.tsx` (count), `api.ts`.
- **Docs:** ADR 0022 (the app stores the hand outcome on the unsettled link's row, not in a posting); `AGENTS.md` „Current state“.
- **Tests:** backend tests for the model, `AlertRuns` (settle, undo, skip, guard), `preview`, `add_from_url`, the import and the routes; frontend tests for the view, count, pick list, run row and the results of „Anzeige hinzufügen“; the e2e walkthrough of „Offene Links“ (set, undo, phone layout at 390 px).
