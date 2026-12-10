# Design

## Context

See proposal.md (Why). The status values `open | applied | done` are spelled out separately in several places:

- **Backend:** `Posting.status` and `ImportMapping.values` in `data/models.py`, the `PATCH /postings/{id}` body and `ALL_STATUSES` in `api/app.py`, `mapped_status` in `intake/entries.py`, `check_batch` in `availability.py`, and the description of the agent tool `best_open_postings` in `agent/__init__.py`.
- **Frontend:** `Status` in `api.ts`, `STATUSES` in `lib/german.ts`, `FILTERS` and the filter buttons in `views/PoolView.tsx`, and `CHOICES` in `views/ImportView.tsx`, which is built from `STATUSES`.

`GET /pool` serves the rows of `rank(..., ALL_STATUSES)`. A posting whose status is not in `ALL_STATUSES` would silently drop out of the pool. The keyboard shortcuts of the pool already ignore events from a `select` (`onKey` in `PoolView.tsx`). The demo persona writes its postings at version 1, which has no status.

Why the posting format keeps schema version 2: [ADR 0024](../../../docs/decisions/0024-schema-version-kept-when-a-value-set-widens.md).

## Goals / Non-Goals

**Goals:**
- One backend definition of the statuses, so a status that one place forgets cannot drop a posting from the pool.

**Non-Goals:**
- Statuses in the demo persona. Its postings stay at version 1; the tests set statuses on their own fixtures.

## Decisions

### D1 One status type in the backend

`data/models.py` defines `ApplicationStatus = Literal["open", "in_progress", "applied", "interview", "rejected", "done"]`. `Posting.status`, `ImportMapping.values` (as `ApplicationStatus | Literal["skip"]`), the `PATCH` body and `mapped_status` use it. `ALL_STATUSES` becomes `get_args(ApplicationStatus)`. The value `applied` keeps its name, although the UI calls it „wartet auf Antwort“: renaming the stored value would need the migration ADR 0024 avoids. The regenerated `schemas/posting.schema.json` and `schemas/policy-pack.schema.json` follow from the models (ADR 0006).

Alternative: a separate tuple next to each use, as today. Rejected: `ALL_STATUSES` already shows how a forgotten place loses postings without an error.

### D2 Availability check and pool defaults

`check_batch` covers `posting.status in ("open", "in_progress")`. The pool's default statuses stay `("open",)` in `rank` and `best_open`. `_explorable` (open and not closed) stays as it is, so a posting „in Arbeit“ takes no exploration mark. The posting page passes `open` to `AvailabilityControl` for the note of a hand setting; it becomes true for `open` and `in_progress`, the statuses `check_batch` covers.

### D3 Frontend

The approved design is the canvas [Bewerbungsstatus: in Arbeit, wartet auf Antwort, abgelehnt (#177)](https://claude.ai/artifact/5BqB8G9JQ4gymH5qGCQP6w). The prototype behind its screenshots is saved outside the repository; the canvas and the specs are the reference.

- **`STATUSES`** (`lib/german.ts`) lists the six statuses in menu order with their German names. `StatusControl` and the import form's `CHOICES` read it, so both follow without own changes.
- **`FILTERS`** gains `in_progress`, `interview`, `rejected` and `all` (`keep: () => true`); `applied` is renamed „Wartet auf Antwort“, and `closed` keeps rows with status `open` or `in_progress`. Each filter carries its group (`decide`, `application`, `more`; `all` none).
- **Filter select:** a native `select` with `id="pool-filter"` and label „Filter“ replaces the button group and moves first into the row of text filter, score range and sort. „Alle“ is a plain `option` before three `optgroup`s built from the groups of `FILTERS`. A native select is keyboard-operable and announces the chosen option without own code; the existing `SELECT` class styles it like the other selects.
- **„Filter zurücksetzen“** and the default stay `open`.

Alternative: keep the buttons and wrap them. Rejected by the user in the design review: ten buttons take five to six rows on a phone, and buttons only pay off with a multiple choice.

### D4 Evaluation

The description of the agent tool `best_open_postings` lists the statuses the model can pass. That text is model input, so the agent eval (`evals/agent.py`) gains one case: the copy of the data repository sets one top-ranked open posting to `in_progress`, the question asks which applications the user is preparing, and the check passes when the answer names that posting and calls `best_open_postings` with `statuses` holding `in_progress`. Metric: the case passes or fails, like the other agent cases. Data: the eval's copy of the data repository. The paid run covers the agent eval only and runs at the change's wrap-up, after the user approves its cost.

Everything else is deterministic: regression tests for the model, the API, the import mapping, `check_batch`, the tool's status filter, the frontend menu, the filter select, „Alle“ and the import form, and the e2e walkthroughs.

### D5 Callers of the filter buttons

`scripts/readme_images.py` (`FILTER`), `test_availability_walkthrough.py` and `test_import_walkthrough.py` click a filter button by its name. They pick the option in `#pool-filter` instead, and `test_import_walkthrough.py` picks „Wartet auf Antwort“ where it picked „Beworben“.

## Risks / Trade-offs

- **An older app reads a new status.** Its loader rejects the whole data repository, naming the file and `status` (ADR 0024). → The README's update section says to update every instance first; the proposal names it.
- **The value `applied` and the label „wartet auf Antwort“ differ.** A reader of the JSON files sees `applied`. → The model's docstring and the schema name the meaning of each value.
- **„abgelehnt“ covers a no from either side.** The user cannot filter for withdrawals of their own. → Accepted in the design review; the rating's note holds the reason.
- **The README images change.** The pool image shows the select instead of the buttons. → Retake both images in the same PR (AGENTS.md, README screenshot).

## Migration Plan

- Deploy as usual, on every instance that reads the data repository, before the user sets a new status. No data migration; schema version unchanged.
- Rollback: possible while no posting holds a new status. Afterwards the user sets those postings back to an old status first.
