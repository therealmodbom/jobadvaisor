# Design

## Context

See proposal.md (Why). The list of unsettled links lives in `unsettled-links.json` (`UnsettledLinks`, `UnsettledLink` in `data/models.py`; `read_unsettled_links` and `update_unsettled_links` in `data/writer.py`, the latter running one `change` under `write_gate`). `AlertRuns` (`intake/alert_runs.py`) keeps it: `start` claims the slot, then writes `_taken` outside its own lock; the worker writes `_settled` per ended entry and `_ended` at the end; `unsettled()` serves the rows; `remove()` is the guarded one-change edit (`LinkInRunError` for a `waiting` row that the computing run holds). Every model rejects unknown fields (`Entity`, `extra="forbid"`).

Both pick lists build their entries in `alert_mail.preview`: the paste route calls it, and `MailboxChecks` uses it as its finder, for each mail and for an oversized mail read on request. `MailboxChecks` reports a mail as failed („finder failed“) when the finder raises anything other than `FinderError`. `MailboxChecks.finish` refuses links that the check did not offer, but not locked ones. A pick list shows the state at the time the app read the mail.

Why the outcome lives on the row and not in a posting: [ADR 0022](../../../docs/decisions/0022-hand-outcome-kept-on-the-unsettled-link-row.md).

## Goals / Non-Goals

**Goals:**
- Runs, pick lists and the list view read one field, the row's `settled`, to decide whether a link is settled by hand.
- The run itself refuses to fetch a settled link, so a stale pick list, a forced store from the run view or a direct API call cannot fetch it either.
- The change for #166 (Unsettled links, step 4: remember links a run judged closed) can fill the same field without a format change.

**Non-Goals:**
- A source of the outcome on the row (hand or run): the change for #166 adds it with a default, since every outcome before it is set by hand.
- Any change to the paths the user types links into.

## Decisions

### D1 The row field

`UnsettledLink.settled: UnsettledOutcome | None = None`, with `UnsettledOutcome(outcome: Literal["closed", "unreachable"], at: AwareDatetime)`. The schema file is regenerated; the schema version stays `1`, since the field is optional and every file valid today stays valid.

- **`state` stays as it was.** A settled row keeps `unread`, `unclear` or `not_reached`, its tries and attempts. Undo clears `settled` and the row reads as before. Rejected: new states `closed` and `unreachable` replacing `state`. Undo would then need the prior state stored elsewhere.
- **A settled row is never `waiting`.** `unsettled()` already reads a `waiting` row that no run holds (left by a lost run) as `not_reached`. `settle` writes that state when it settles such a row, so `_taken`'s pass over leftover `waiting` rows and `_ended` never touch a settled row.

### D2 Setting and undoing

`AlertRuns.settle(url, outcome)` takes `outcome` `"closed"`, `"unreachable"` or `None` and works in one `change` like `remove`, in this order:

- `settle` raises `KeyError` if no row has the key.
- `settle` returns without a change for `None` on a row that is not settled. It does so before the guard, so an undo on a second device succeeds even if a retry run took the link meanwhile.
- `settle` raises `LinkInRunError` for a `waiting` row if the computing run holds its key (`_holding`). It decides this inside the change, by the same rule as `remove`, so the app refuses „Von Hand erledigen“ and „Entfernen“ together.
- `settle` sets `settled` to `{outcome, at: now}` for an outcome, also on a row that is settled already (the later choice replaces the earlier one), and turns a `waiting` row that no run holds `not_reached` (D1). `settle` clears the field for `None`.

Lock order is unchanged: `write_gate`, then the `AlertRuns` lock inside `_holding`, as in `remove`.

### D3 A run skips a settled link

`start` decides inside its one list write which of its links are settled, and returns that result through a set that the closure fills:

1. `_taken` leaves a settled row untouched: no `waiting`, no new title. It reports the keys of the settled rows it met.
2. `start` gives each entry with such a key `state: "settled"` and `settled: {outcome}` in the run state and removes those keys from `_held`. It does this under the lock, after the write and before `_executor.submit`. A settled row is not `waiting`, so `unsettled()`, `remove` and `settle` treat it as not in the run, and the user can undo it while the run computes.
3. `_run` skips an entry whose state is `settled` after the existing `seen` check: it records the entry in `seen` and goes on, with no throttle wait and no list write. A later entry with the same link then takes the existing repeat path and gets the first entry's fields and `same_as`, so the run view counts the link once.
4. `read` counts `settled` among the ended states (`done`). `_ended` needs no change: a settled row is never `waiting`.

A run whose every entry is settled ends `done` at once. Rejected: dropping the settled entries from the run before it starts. The run would then show fewer entries than the user chose, without saying why. Rejected: checking the list before each fetch. That costs a read per entry, and the guard of D2 already keeps a held link from becoming settled mid-run.

### D4 The pick-list mark

`preview` reads the list once, beside the postings it reads once already, and gives each entry `settled: {outcome} | null`. An entry with a `duplicate` gets `null`, so the data already says „Schon gespeichert“, not only the view. Both pick lists get the mark, since the mailbox check uses `preview` as its finder.

- **Unreadable list:** `preview` catches the `DataRepositoryError`, logs its type and marks no entry. The app still shows the pick list and then refuses the run's start with 503 `unsettled links unreadable`, as today. Rejected: failing the preview. A mailbox check would then report every mail as „finder failed“ for a problem of a different file.
- **Mailbox offers:** `MailboxChecks._marked_offered` leaves a settled entry out of `check.offers`, as it does an ambiguous one, so a later mail with the same link shows its own settled mark instead of „Auch in der Mail von …“.
- **Stale pick list:** a pick list keeps the mark it showed when the app read the mail, even if the user settles or undoes the link afterwards. D3 enforces the outcome: the run skips and reports a chosen link that is settled when the run starts.

### D5 API

- `PATCH /unsettled-links` with the body `{url, outcome}`, `outcome` `"closed"`, `"unreachable"` or `null`, answers `{links}` as `DELETE` does. Errors: 404 `not found`, 409 `link in run`, 422 for another outcome, 503 `unsettled links unreadable`. One route serves set and undo, since both change one field of one row. The request carries the link in the body, as for `DELETE`.
- `GET /unsettled-links`: each row adds `settled` (`{outcome, at}` or null). The route sorts a settled row by `settled.at` and an open row by its last activity, newest first; the view splits the rows and keeps that order.
- `POST /alert-mails/preview` and the mailbox check's entries add `settled`.
- `GET /alert-mails/runs/{id}`: an entry can be `state: "settled"` with `settled: {outcome}`.

### D6 Frontend

The approved design is the canvas [Offene Links: Ausgang von Hand (#169)](https://claude.ai/artifact/7Bs3N8CLZpUvUrKkXWX7hV). The prototype behind its screenshots is not kept, so the screenshots on the canvas and the specs are the reference.

- **`UnsettledLinksView`:** splits `links` into open rows (`settled` null) and settled rows.
  - Open rows get `SettleMenu`: an outline button „Von Hand erledigen“ with a `Flag` icon and a chevron, opening a Radix `DropdownMenu` as `PoolView`'s pass variants do. The menu has a label (the question and the side effect) and two items („Stelle geschlossen“ with `Ban`, „Seite nicht erreichbar“ with `Unlink`). Choosing an item sends the `PATCH`. The button is disabled while the computing run holds the link, and it shares the row's `WhyDisabled`, whose label then names all three buttons.
  - The view lists settled rows in a `<details>` „Von dir erledigt (n)“, closed at first, below the open list. A settled row shows the outcome word with its icon in the muted colour, title, `OriginalLink`, „Postfach · von dir erledigt <date>“ (or „Alert-Mail“), and an outline button „Rückgängig“ (`Undo2`), which sends the `PATCH` with `null`.
  - **Head:** „3 offene Links · 2 von dir erledigt“. The second part is a button styled as a link, not an `<a href="#…">`: the app routes by the hash, so an in-page anchor would change the route. It opens the `<details>` and moves the focus to its summary.
  - **Focus and announcement:** the view moves the focus to the next open row's „Von Hand erledigen“ after a set, or to the list's heading if no open row follows. It moves the focus to the next settled row's „Rückgängig“ after an undo, else to the section's summary, else to the list's heading once the last undo removed the section. A `role="status"` line announces both, as for a removal. A refused request shows the removal's messages: 404 that the link is no longer in the list, 409 that it is in a run, else a retry hint.
  - **Layout:** a local class for the stacked buttons, `ROW_BUTTON` plus `sm:w-full justify-start text-left`, and the column `sm:w-[220px]` (was 190 px). `ROW_BUTTON` itself stays, since the pick list and the run view use it for single buttons.
- **`lib/unsettled-links.ts`:** `countOf` leaves settled rows out; the type gains `settled`. „Alle erneut versuchen (n)“ sends the open rows only.
- **Pick list (`lib/alert.ts`, `components/alert-pick.tsx`):** `locked` and `preselected` treat `settled` as locked. The row shows the badge „Von dir als geschlossen markiert“ or „… nicht erreichbar markiert“ and the link „In „Offene Links“ ansehen“ to `#/offene-links`, right after the „Schon gespeichert“ branch, so the row shows it instead of the `offered_in`, `ambiguous` or `login_walled` mark. Its reason text (the `<span id={why}>` that the checkbox names) says the link is settled by hand.
- **Run view (`lib/alert-run.ts`, `components/alert-run.tsx`):** `OUTCOMES` gains `{id: "settled", word: "von dir erledigt"}` last, `outcomeOf` maps the state, `ended` includes it. `RunRow` shows a neutral row with „Von dir als … markiert, nicht abgerufen“ and the link to „Offene Links“.

### D7 Evaluation

No LLM-backed behavior changes, so no eval. Regression tests only: the model and schema, `AlertRuns.settle`, the skip in `start`/`_run`/`read`, `preview`'s mark, the routes, the view, count, pick list and run row, and the e2e walkthrough.

## Risks / Trade-offs

- **A stored link whose row stays settled.** The app fetches a link that the user types in and may store it, while the link's row stays under „Von dir erledigt“. → Accepted (proposal, Non-goals); the user undoes or ignores it, and no run fetches it.
- **A stale pick list shows a link as open.** → D3 skips it in the run and reports why.
- **Rollback.** An older release rejects a row with `settled` (unknown field), so the whole list reads as unreadable and every run is refused (503). → The user undoes every hand outcome in the app before a rollback, or an operator removes the `settled` fields from the file by hand. The Migration Plan names this step.
- **One more read of the list per preview.** → A small JSON file, read once per mail; negligible against the finder's model call.

## Migration Plan

- Deploy as usual. No data migration: existing rows have no `settled` and stay open.
- Rollback: undo the hand outcomes first (or strip the field from `unsettled-links.json` in the data repository), then deploy the older release.
