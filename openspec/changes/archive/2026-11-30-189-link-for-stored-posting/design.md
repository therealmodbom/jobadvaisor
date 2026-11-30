# Design

## Context

See proposal.md (Why). Today `add_from_url` (`intake/postings.py`) returns a stored posting at once when one has the submitted URL (no fetch), else fetches and calls `add_submission`, which returns a text duplicate unchanged; the new `submission.urls` are lost. `duplicate_of` (`intake/duplicates.py`) computes `containment` and `overlap_of_longer` but returns only `(posting_id, reason)`. A forced add (`RunEntry.force` → `allow_text_duplicate=True`) only skips the text comparison; a URL a stored posting has still wins. `import_entry` (`intake/imports.py`) decides the origin mark and the status discrepancy by `listed`, the entry's link among the returned posting's `urls`. Posting writes go through `update_posting` under `write_gate` (an `RLock` in `data/loader.py`, also held by `load`, `delete_posting`, `write_availability` and the backup).

Why the added links are kept in `urls` and named again in `added_urls`: [ADR 0021](../../../../docs/decisions/0021-links-added-for-a-text-duplicate-recorded-apart.md).

The approved UI is the canvas [Duplikat: Link übernehmen und Ähnlichkeit (#189)](https://claude.ai/artifact/TXLKHv2DK9RxfSBaYW5Byt), version „Skala 80–100 % beschriftet“, approved 2026-11-30. The prototype that produced its screenshots is kept out of the tree (`tmp/prototype/` in the worktree, git-ignored); the implementation starts from failing tests, not from it.

## Goals / Non-Goals

**Goals:**
- One place decides what a duplicate does to the stored posting (`add_submission`), so all four link paths behave alike.
- Every read that leads to a posting write (the duplicate check before adding a link, before a forced store) sees the repository as the write leaves it: no lost link between two concurrent adds, and no link added to a posting deleted meanwhile.

**Non-Goals:**
- A file lock across processes: one app process, as `_STORE_LOCK` already assumes.
- Similarity for a duplicate found by URL.

## Decisions

### D1 `added_urls` on the posting

`Posting.added_urls: list[str] | None = None` in `data/models.py`, absent on a posting with none (so new postings are written as before, and `create_posting`'s `exclude_none` keeps it out), schema regenerated. `update_posting` merges keys and cannot drop one, so a move that empties the list writes `null`, which loads like an absent field. A model validator requires each entry to be one of `urls` by exact string, since intake appends the same string to both. No schema version change, like `availability`.

A helper `stored_with(posting) -> list[str]` (`urls` minus `added_urls`) is the one reading of "the links a posting was stored with", used by the forced add (D5) and the import (D6).

### D2 `duplicate_of` returns the similarity

`duplicate_of` returns a `Duplicate(posting_id, reason, similarity, reopened)` `NamedTuple` (or `None`): `similarity` is `None` for `url`, `100` for `text`, and `min(floor(containment * 100), 99)` for `similar_text`, so 100 % means the same text, as the meter's hint says; `reopened` is false there and set by D3. `add_submission` and `add_from_url` return the `Duplicate | None` where they return `Reason | None` today; their callers read `.reason` and `.similarity`. Every comparison of the old string changes with it: `duplicate_by == "text"` in `intake/imports.py`, the tuple slices in `test_intake_duplicates.py`, and the `fake_add` stubs in `test_alert_runs.py`, `test_api_alert_mails.py` and `test_import.py`. Rejected: computing the similarity in the API from the two texts, since `add_from_url` does not return the submitted text and the comparison would run twice.

### D3 Adding the link in `add_submission`

A duplicate by `text` or `similar_text` of a `url` submission (`submission.urls` not empty) adds every URL of `submission.urls` that the posting does not have (by `normalize_url`) to its `urls` and `added_urls`, and, unless `submission.closed`, sets `availability` to `{available, now, check}`, in one `update_posting` call. `add_submission` returns the posting as that call wrote it, and `reopened` is true when the add turned a closed or unknown posting available (the single-add text „wieder als verfügbar markiert“ keys on it). A never-checked posting already counts as not closed (posting-pool, „Availability of a posting“), so it is not „wieder“ available and `reopened` stays false. Pasted text and a PDF carry no URLs, so their duplicate stays unchanged.

Every re-check that acts on a duplicate runs one helper in one critical section, `with _STORE_LOCK, write_gate:`: `intake.postings()` is read again, `duplicate_of` runs again, and only its result is acted on (add the links to a text duplicate, return a URL duplicate, or go on). There are two such re-checks: the one right after the first, unlocked check found a text duplicate, and the existing one after `_prepare`, which a concurrent add of the same text can now hit too; both add the link, so no path returns a text duplicate of a link add without it. A duplicate that is gone at the first re-check (deleted) falls through to `_prepare` (a model call, outside the lock) and the second re-check. `_STORE_LOCK` keeps its job (concurrent identical submissions store one posting); `write_gate` is added so a delete, a hand setting or a check result cannot land between the re-read and the write. Rejected: a gated writer function in `data/writer.py` that appends the links, since the "already has it" test needs `normalize_url` from intake, and the writer stays free of intake logic.

A duplicate by `url` (the submitted link, or the address the text came from) changes nothing, also when the submitted link itself is new (spec scenario „Text found through a stored address“): the posting already has a link to that page.

### D4 Availability against a running check

`write_availability` writes a check's result only while the posting's availability still equals the record the check started from. An add that sets `{available, now, check}` changes that record, so a running check skips the posting, and the next one covers it with all its links. No new rule is needed; a regression test pins it (spec scenario „Link added while a check runs“).

### D5 The forced add moves the link

`add_from_url(..., allow_text_duplicate=True)`:
1. The early URL check stops only when the URL is one of `stored_with` of the posting that has it; an added link is fetched again.
2. `add_submission(..., allow_text_duplicate=True)` compares URLs against `stored_with` of each posting (the text is not compared, as today). Under `_STORE_LOCK` and `write_gate`, after the re-check, it calls `create_posting`, then removes each URL of the new posting (by `normalize_url`) from `urls` and `added_urls` of every posting whose `added_urls` hold it, one `update_posting` per such posting. Their availability stays.

Order: create first, then detach. A failed detach is logged (its type and the posting IDs, no link) and the add still answers the new posting, so the single add shows it and the alert run settles the entry as stored. The link then stays on both postings, which a check reads harmlessly (it can keep the old posting available); the reverse order could lose the link from both, the defect this change fixes.

`POST /postings` takes a boolean form field `force` (default false), accepted only with `url` (422 otherwise), and passes it as `allow_text_duplicate`. The alert run keeps `RunEntry.force`.

### D6 The import reads `stored_with`

`import_entry` computes `listed` from `stored_with(posting)` of the posting `add_from_url` returns. After an add, the entry's link is in `added_urls`, so `listed` is false, on the first upload and on every later one: the origin mark is overwritten only when the posting has none, and a status discrepancy is named only for a duplicate by `text` in the upload that added the link (later uploads find it by URL, not `listed`).

### D7 Answers

- `stored_answer` adds `similarity` (`null` unless a text duplicate) and `reopened`, and answers the posting as written.
- `/postings/batch` results add `duplicate_by` for a duplicate, so the row can read „Schon gespeichert, Link übernommen“.
- `add_entry` (`intake/alert_runs.py`) adds `similarity` to a duplicate outcome; the run state passes it through as today's `duplicate_by`.
- No `link_added` flag: a duplicate by text of a link add always added its link (D3, both re-checks; otherwise it would be a duplicate by URL). The single-add view knows it submitted a link. A pasted text or PDF duplicate also carries `similarity`, but its result shows no meter: nothing was added, so there is nothing to undo.

### D8 UI

- **Meter:** `components/similarity.tsx`, `role="meter"` with `aria-valuemin` 80, `aria-valuemax` 100, `aria-valuenow` and `aria-valuetext` „<n> %“; the bar is a CSS gradient `in oklch` from `#E8590C` to `#2F9E44`, its own colours rather than `--negative` → `--success` (which turn brown in the middle), the same in both themes; marker `bg-foreground` with a `border-card` ring; end labels „80 %“ and „100 %“ `aria-hidden`; the hint in `text-muted-foreground` (the subtle token falls below 4.5:1 on the grey box).
- **Alert run row** (`components/alert-run.tsx`): the duplicate-by-text texts, the meter and the renamed buttons and question per the web-ui delta.
- **Single-add result** (`views/IntakeView.tsx`, `IntakeResult`): the texts, then a grey box with the meter and „Als eigene Anzeige speichern“ (canvas). The confirmation is the alert run row's group, moved into a shared component both use; on „Ja“ the view posts the same link with `force` and shows the new answer in place of the old one.
- **Row of several links:** `OUTCOMES` gets the „Schon gespeichert, Link übernommen“ wording for a duplicate with `duplicate_by` text or similar text.

## Risks / Trade-offs

- [A wrong text match adds a link to the wrong posting and can reopen it] → the meter shows how close the match was, and „Als eigene Anzeige speichern“ in that result moves the link out; the old posting's availability then stays until the next check, which reads only its own links. The undo is offered only in the alert run row and the single-add result that added the link: a later add of the same link is a duplicate by URL, and the row of several links and the import report offer none. Undoing a match later needs the posting page to list its links (a non-goal here).
- [A wrongly added link is read by other readers of `urls`] → the pick-list preview counts it as stored (intended), and the employer-website guess in `tools/research.py` may take its host from it; both follow the match the user can undo.
- [A rollback to an app version from before this change rejects posting files that carry `added_urls` (`extra="forbid"`)] → rolling back means removing the key from those files in the data repository by hand, or rolling forward; noted in the release notes of the deploy.
- [`load` under `write_gate` in the add path holds the gate while all postings are read] → the same read already runs at every intake; holding the gate only blocks other writers and the backup for that read.
- [A list entry with the same text as a stored posting names its status discrepancy only on the upload that added its link; before this change every re-upload named it] → accepted: the discrepancy is shown once and the user decides then; later uploads find the entry by its added link, which is not the entry's own link for the import (D6).

## Migration Plan

None: the field is optional and absent on every existing posting. Deploy as usual, then check on the live app that adding the employer's link of a posting closed on a job board makes it available.

## Eval

No model input or output changes, so no eval. The duplicate, link, availability, move and import rules are deterministic and get regression tests in the default `pytest`.
