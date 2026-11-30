# Tasks

## 1. Approval

- [x] 1.1 Design approved on the canvas [Duplikat: Link übernehmen und Ähnlichkeit (#189)](https://claude.ai/artifact/TXLKHv2DK9RxfSBaYW5Byt), version „Skala 80–100 % beschriftet“ (2026-11-30), including the single-add button and the bar's own colours
- [x] 1.2 Spec approved (2026-11-30), including what the canvas does not show: `added_urls` (ADR 0021), the row of several links („Schon gespeichert, Link übernommen“), the list import rule (D6) and the undo offered only in the result that added the link

## 2. Data model (backend unit, Opus)

- [x] 2.1 `Posting.added_urls` (optional, each entry one of `urls`) and `stored_with` per design D1; regenerate `schemas/posting.schema.json`; verify with tests that a file without the field loads, a file with an added link round-trips, and one naming a link outside `urls` fails validation
- [x] 2.2 `duplicate_of` returns `Duplicate(posting_id, reason, similarity, reopened)` per D2, and every comparison with the old string changes with it (`intake/imports.py`, the slices in `test_intake_duplicates.py`, the `fake_add` stubs in `test_alert_runs.py`, `test_api_alert_mails.py` and `test_import.py`); verify in `test_intake_duplicates.py`: `url` → `None`, same text → 100, a similar text → the floored containment, a text held whole → 99, and the existing duplicate cases unchanged

## 3. Adding and moving links (backend unit, Opus)

- [x] 3.1 `add_submission` adds the submission's new URLs to a text duplicate and sets it available (not for a closed page), in one write under `_STORE_LOCK` and `write_gate`, at both re-checks, returning the posting as written and `reopened` (D3); verify with tests: link added with `added_urls`, closed posting reopened as `{available, check}` with `reopened` true, an available posting with `reopened` false, hand setting replaced, closed-notice page adds the link and keeps the availability, a link the posting has changes nothing, a match through a stored address changes nothing, pasted text adds nothing, and a duplicate deleted before the write stores a new posting
- [x] 3.2 Concurrency: verify with tests that two adds of different links for one posting keep both, that an add whose text duplicate is stored by a concurrent add while it runs `_prepare` still adds its link (second re-check), and that a check started before an add does not overwrite the availability the add set (D4)
- [x] 3.3 Forced add per D5: `add_from_url` fetches an added link again, refuses one of `stored_with`, creates the new posting, then detaches its URLs from `urls` and `added_urls` of the posting they were added to, its availability unchanged; verify with tests for each case, including that the moved link no longer finds the old posting as a URL duplicate
- [x] 3.4 `import_entry` reads `listed` from `stored_with` (D6); verify with tests: first import of a similar text keeps the origin mark and names no discrepancy, a same text names it, a re-upload of either keeps the mark and names none, and the existing import tests pass
- [x] 3.5 Answers per D7: `similarity` and `reopened` in `stored_answer`, `similarity` in the alert run entry, `duplicate_by` in `/postings/batch` results, `force` on `POST /postings` (422 without `url`); verify with API tests in `test_api_alert_mails.py` and the posting route tests, and run `env -C backend .venv/bin/python -m pytest -q` and ruff clean

## 4. Frontend (Sonnet units)

- [x] 4.1 `api.ts` types (`similarity`, `reopened`, batch `duplicate_by`, `force` on the single add) and `components/similarity.tsx` per D8; verify with a component test of the meter's role, value text, end labels and hint, and `contrast.test.ts` for the hint text on the grey box
- [x] 4.2 Alert run row: texts, meter, „Als eigene Anzeige speichern“ and the confirmation per the web-ui delta, with the confirmation moved into a shared component; verify in `AlertMailView.test.tsx` and `MailboxView.test.tsx` (texts, confirm, cancel, duplicate by link without meter or button)
- [x] 4.3 Single-add result: texts (availability sentence only with `reopened`), the grey box with meter and button for a link add only, the shared confirmation, and the forced add replacing the result; verify in `IntakeView.test.tsx` (confirmed, cancelled, duplicate by link and pasted-text duplicate without meter)
- [x] 4.4 Row of several links reads „Schon gespeichert, Link übernommen“ for a duplicate by text; verify in `IntakeView.test.tsx`
- [x] 4.5 `npm --prefix frontend test`, the type check and oxlint (`rtk proxy`) pass

## 5. End to end and docs

- [x] 5.1 Update the e2e walkthroughs that store a text duplicate anyway (`test_alert_mail_walkthrough.py`, and any other the new texts break) and add the single add of a second link for a stored posting with its meter and „Als eigene Anzeige speichern“; verify they pass after `npm --prefix frontend run build`
- [x] 5.2 Click test in the browser on the demo persona: alert run row and single add, desktop and 390 px, light and dark; verify the meter and buttons against the canvas (done for the single add: result, confirmation, keyboard focus on open and cancel, 390 px, dark; the confirmed forced add and the alert run row were left to the e2e and component tests, since both make a real model call on the demo copy)
- [x] 5.3 `AGENTS.md` „Current state“ gains this change and drops the oldest entry; README images are retaken only if the pool or posting page changed visibly (not planned); verify `openspec validate 189-link-for-stored-posting --strict` passes
