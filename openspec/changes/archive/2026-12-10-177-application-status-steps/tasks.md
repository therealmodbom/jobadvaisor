# Tasks

## 0. Design gate

- [x] 0.1 Design approved on the canvas https://claude.ai/artifact/5BqB8G9JQ4gymH5qGCQP6w (2026-12-10), with „abgelehnt“ for a no from either side
- [x] 0.2 Revert the prototype edits in `frontend/src` before task 1.1, and verify that `git status` shows no change under `frontend/src`

## 1. Backend (D1, D2)

- [x] 1.1 `data/models.py`: `ApplicationStatus` with the six values, used by `Posting.status` and `ImportMapping.values` (plus `skip`); update both docstrings with the meaning of each value (`applied` is shown as „wartet auf Antwort“). Regenerate `schemas/` (`uv run python -m jobadvaisor.data.schemas` in `backend/`). Test first: a version 2 posting loads with each status; a posting stored with `applied` or `done` loads unchanged; a mapping with the old values loads; `test_schemas.py` passes
- [x] 1.2 `api/app.py`: the `PATCH /postings/{id}` body takes `ApplicationStatus`, and `ALL_STATUSES` is `get_args(ApplicationStatus)`; update the docstrings that list the old values. Test first: `PATCH` with `rejected` stores it at schema version 2 (posting-pool „New status written as version 2“); `GET /pool` serves a posting of each status; an unknown status answers 422
- [x] 1.3 `intake/entries.py` `mapped_status` returns any `ApplicationStatus` or `skip`; `availability.py` `check_batch` covers `open` and `in_progress` (D2); update both docstrings. Test first: posting-intake „Value mapped to a new status“ and „Stored mapping without the new statuses“; posting-pool „Posting in progress checked“ and „Applied posting not checked“ on `check_batch`
- [x] 1.4 `agent/__init__.py`: the description of `best_open_postings` names every status the tool takes, with its German name, and the system prompt refers a request for any application status to the „Anzeigen“ view (D4). Test first: the tool description names every value of `ApplicationStatus`; the prompt names „in Arbeit“; `test_agent.py`'s prompt assertion follows. Regression: the tool with `statuses=["in_progress"]` lists only postings „in Arbeit“ that are not closed, and without `statuses` only open ones (job-agent „Applications in progress“, „Which to apply to“)

- [x] 1.5 `data/models.py` `StatusChange` and the optional `Posting.status_changes`; `data/writer.py` `update_posting` appends an entry when the status changes (D7); update both docstrings and regenerate `schemas/`. Test first: data-repository „Status change recorded“, „Same status again“, „Status from an import“ (through the import path) and „Posting file without recorded changes“; the `PATCH` route and „Status der Liste übernehmen“ each add one entry

## 2. Frontend (D3)

- [x] 2.1 `api.ts` `Status` and `lib/german.ts` `STATUSES` with the six statuses in menu order. Test first: web-ui „Set in progress from the pool“ and „Posting page shows the new status“; the menu offers the six names in order on a pool row and on the posting page; the import form offers them plus „überspringen“ (web-ui „Map to a new status“); update `ImportView.test.tsx`, `PostingPage.test.tsx` and the status announcement in `PoolView.test.tsx`, which pin „beworben“, and the docstring in `components/posting.tsx`. `PostingPage.tsx` passes `open` for `open` and `in_progress`; test first: web-ui „Posting in progress set by hand“ and „Applied posting set by hand“
- [x] 2.2 `views/PoolView.tsx`: `FILTERS` with groups, the new filters and „Alle“, „Stelle geschlossen“ for `open` and `in_progress`; the select `#pool-filter` labelled „Filter“ replaces the button group and moves first into the filter row; update the `FILTERS` docstring. Test first: web-ui „Pick a filter by keyboard“, „All postings“, „Default filter“, „Closed posting in progress“; posting-pool „One filter per status“, „Posting in progress leaves the ranking“, „Closed posting in progress checked again“; web-ui „Shortcuts stay off in the select“; „Filter zurücksetzen“ returns the select to „Offen“; the select lists „Alle“ and then the groups „Zum Entscheiden“, „Bewerbung“, „Weitere“ in order. Replace the existing tests that click a filter button. `components/check.tsx`: `NOTHING_TO_CHECK` names open and „in Arbeit“; test first: web-ui „Nothing to check“ and „Only a posting in progress to check“

## 3. Callers, docs and eval (D4, D5)

- [x] 3.1 `scripts/readme_images.py`, `test_availability_walkthrough.py` and `test_import_walkthrough.py` pick their filter in `#pool-filter` (the import walkthrough „Wartet auf Antwort“ for „Beworben“, also in its form choice and report text); `test_score_walkthrough.py` checks `#pool-filter` first in the filter row and visible at 390 px (web-ui „Score range and sort controls“). Verify with `uv run --directory backend pytest -m e2e` after a frontend build
- [x] 3.2 README: name the six statuses and the filter select in the pool paragraph, say that the availability check covers postings open or „in Arbeit“, and add the update note of data-repository „Update note“ to „Update“. Retake the README images (`uv run --directory backend python ../scripts/readme_images.py`) and check that they show the select
- [x] 3.3 `evals/agent.py`: the case of D4 (the posting set to `in_progress` before `cases()` runs, the question which applications the user prepares, the check on the rows of `tool_outputs["best_open_postings"]` and on the answer); the module docstring and `test_eval_agent.py` count 16 cases. Test first: the check passes on a stubbed `Answer` whose rows are all `in_progress` and hold the posting, and fails on rows with an open posting or without the posting

## 4. Whole-change checks

- [x] 4.1 Run `uv run --directory backend ruff check`, `uv run --directory backend pytest`, `rtk proxy npm --prefix frontend run lint`, `npm --prefix frontend test` and `npm --prefix frontend run build`. Click through in the browser against the canvas on the demo persona: set each status from a row and from the posting page, every filter including „Alle“, „Filter zurücksetzen“, the import form's choices, and the phone width
- [x] 4.2 Name the cost of one agent eval run, run it after the owner approves, and record the result in the PR (D4)
- [x] 4.3 Update `AGENTS.md` (Current state: add this change, drop the oldest entry). Verify that neither the README nor `AGENTS.md` names a real posting, employer or status value from a real list
