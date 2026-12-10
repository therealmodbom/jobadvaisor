# Design

## Context

See proposal.md (Why). The status values `open | applied | done` are spelled out separately in several places:

- **Backend:** `Posting.status` and `ImportMapping.values` in `data/models.py`, the `PATCH /postings/{id}` body and `ALL_STATUSES` in `api/app.py`, `mapped_status` in `intake/entries.py`, `check_batch` in `availability.py`, and the description of the agent tool `best_open_postings` and the system prompt in `agent/__init__.py`.
- **Frontend:** `Status` in `api.ts`, `STATUSES` in `lib/german.ts`, `FILTERS` and the filter buttons in `views/PoolView.tsx`, `CHOICES` in `views/ImportView.tsx`, which is built from `STATUSES`, and the „nothing to check“ text in `components/check.tsx`.

`GET /pool` serves the rows of `rank(..., ALL_STATUSES)`. A posting whose status is not in `ALL_STATUSES` would silently drop out of the pool. The keyboard shortcuts of the pool already ignore events from a `select` (`onKey` in `PoolView.tsx`). The demo persona writes its postings at version 1, which has no status.

## Goals / Non-Goals

**Goals:**
- One backend definition of the statuses, so `GET /pool` serves a posting of every status.

**Non-Goals:**
- Statuses in the demo persona. Its postings stay at version 1; the tests set statuses on their own fixtures.

## Decisions

### D1 One status type in the backend

`data/models.py` defines `ApplicationStatus = Literal["open", "in_progress", "applied", "interview", "rejected", "done"]`. `Posting.status`, `ImportMapping.values` (as `ApplicationStatus | Literal["skip"]`), the `PATCH` body and `mapped_status` use it. `ALL_STATUSES` becomes `get_args(ApplicationStatus)`. The value `applied` keeps its name, although the UI calls it „wartet auf Antwort“: renaming the stored value would need a migration of every stored posting. The regenerated `schemas/posting.schema.json` and `schemas/policy-pack.schema.json` follow from the models (ADR 0006).

Alternative: a separate tuple next to each use, as today. Rejected: a status missing from one tuple is not served by `GET /pool`, and no error says so.

### D2 Availability check and pool defaults

`check_batch` covers `posting.status in ("open", "in_progress")`. The pool's default statuses stay `("open",)` in `rank` and `best_open`. `_explorable` (open and not closed) stays as it is, so a posting „in Arbeit“ takes no exploration mark. The posting page passes `open` to `AvailabilityControl` for the note of a hand setting; it becomes true for `open` and `in_progress`, the statuses `check_batch` covers. The text `NOTHING_TO_CHECK` in `components/check.tsx` names both statuses. `best_open` keeps leaving out closed, negative-rated, excluded and held postings for every status, so the agent omits a closed posting „in Arbeit“ (job-agent „Best-fitting open postings over the pool“).

### D3 Frontend

The approved design is the canvas [Bewerbungsstatus: in Arbeit, wartet auf Antwort, abgelehnt (#177)](https://claude.ai/artifact/5BqB8G9JQ4gymH5qGCQP6w). The prototype behind its screenshots is saved outside the repository; the canvas and the specs are the reference.

- **`STATUSES`** (`lib/german.ts`) lists the six statuses in menu order with their German names. `StatusControl` and the import form's `CHOICES` read it, so both follow without own changes.
- **`FILTERS`** gains `in_progress`, `interview`, `rejected` and `all` (`keep: () => true`); `applied` is renamed „Wartet auf Antwort“, and `closed` keeps rows with status `open` or `in_progress`. Each filter carries its group (`decide`, `application`, `more`; `all` none).
- **Filter select:** a native `select` with `id="pool-filter"` and label „Filter“ replaces the button group and moves first into the row of text filter, score range and sort. „Alle“ is a plain `option` before three `optgroup`s built from the groups of `FILTERS`. A native select is keyboard-operable and announces the chosen option without own code; the existing `SELECT` class styles it like the other selects.
- **„Filter zurücksetzen“** and the default stay `open`.

Alternative: keep the buttons and wrap them. Rejected in the design review: ten buttons take five to six rows on a phone, and buttons are only useful when several filters can be active at once.

### D4 Evaluation

The description of the agent tool `best_open_postings` lists the statuses the model can pass, says which of them are sent applications and asks for only the statuses the question names, and the system prompt names the status words the agent refers to the „Anzeigen“ view (today „beworben“ or „erledigt“; it then names any application status, for example „beworben“, „in Arbeit“ or „abgelehnt“). Both texts are model input, so the agent eval (`evals/agent.py`) gains one case. `run` sets the scored open posting ranked first to `in_progress` and the one ranked second to `applied` in the eval's copy, next to `seed_scores` and before `cases()` computes the expected rows, so the case `apply_to` expects the ranking without them. The question asks which applications the user is preparing. The check passes when the rows of one `tool_outputs["best_open_postings"]` call all have the status `in_progress` and include the first posting, and the answer names the first posting but not the second. The posting `applied` makes a call that also asks for sent applications fail. A copy that already holds postings „in Arbeit“ passes the same check, since it asks only for the seeded posting among rows of that status. Metric: the case passes or fails, like the other agent cases; the case count rises from 15 to 16. Data: the eval's copy of the data repository. The paid run covers the agent eval only and runs at the change's wrap-up, after the owner approves its cost.

Everything else is deterministic: regression tests for the model, the API, the import mapping, `check_batch`, the tool's status filter, the frontend menu, the filter select, „Alle“ and the import form, and the e2e walkthroughs.

### D5 Callers of the filter buttons

`scripts/readme_images.py` (`FILTER`), `test_availability_walkthrough.py` and `test_import_walkthrough.py` click a filter button by its name. They pick the option in `#pool-filter` instead, and `test_import_walkthrough.py` picks „Wartet auf Antwort“ where it picked „Beworben“. Tests that pin the label „beworben“ change with it: `test_import_walkthrough.py` (the form choice and the report text), `ImportView.test.tsx`, `PostingPage.test.tsx` and the status announcement in `PoolView.test.tsx`. `test_score_walkthrough.py` checks the filter row and adds `#pool-filter`.

### D6 Schema version stays 2

A posting with a new status keeps schema version 2, and a policy pack whose import mapping names a new status keeps version 1, so every file stored before this change loads unchanged. The decision covers this change only and sets no rule for later changes.

Alternative: version 3 for a posting with a new status. Rejected: an older app rejects a version 3 file as it rejects a version 2 file with an unknown status, so only its error message differs, and the loader would accept three versions for no other gain.

### D7 Recorded status changes

`data/models.py` gains `StatusChange` (`status: ApplicationStatus`, `at: AwareDatetime`) and the optional `Posting.status_changes: list[StatusChange] | None`. `update_posting` in `data/writer.py` is the one writer of `status`: the `PATCH` route, the list import and taking the list's status all call it. When `updates` holds a `status` that differs from the status in the file, it appends `{status, at}` with the current UTC time to the file's list in the same write. The field keeps the schema version, like `availability`. No API response or view reads it yet.

Alternative: rely on the git history of the data repository. Rejected: it holds one state per backup, so a status changed twice between two backups loses its first value and the times are the backup times.

## Risks / Trade-offs

- **An older app reads a new status or a recorded change.** Its loader rejects the whole data repository, naming the file and the field (D6). Since D7 records every status change, any status change after the deploy has this effect, not only a new status. → The README's update section says to update every instance first; the proposal names it.
- **The value `applied` and the label „wartet auf Antwort“ differ.** A reader of the JSON files sees `applied`. → The model's docstring and the schema name the meaning of each value.
- **„abgelehnt“ covers a no from either side.** The user cannot filter for withdrawals of their own. → Accepted in the design review; the rating's note holds the reason.
- **The filter select takes the keys while it has focus.** The pool shortcuts ignore events from a `select`, so the rating keys, j, k and Enter do nothing there, and a letter picks a filter by its first letter, as in the sort and range selects today. → Tab or a click on a row returns the shortcuts; web-ui „Shortcuts stay off in the select“ pins it.
- **The README images change.** The pool image shows the select instead of the buttons. → Retake both images in the same PR (AGENTS.md, README screenshot).

## Migration Plan

- Deploy as usual, on every instance that reads the data repository, before the user changes any status or confirms an import mapping with a new status. No data migration; schema version unchanged.
- Rollback: possible while no posting holds a new status or a recorded change and no import mapping holds a new status. Afterwards each such posting needs an old status and no `status_changes`, and each import mapping value with a new status needs an old status or „überspringen“; removing `status_changes` drops the recorded times, so a rollback costs that history.
