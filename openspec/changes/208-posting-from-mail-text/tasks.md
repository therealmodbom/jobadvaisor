# Tasks

The developer starts each task with a failing test. „Test first“ names the files and the scenarios of the delta specs that the tests cover. The mails of the line eval are anonymized real mails (design.md → Eval). All other test data is fictional. All new test data uses `example.com` hosts.

## 1. Eval baseline and data (Eval)

- [ ] 1.1 Add the metrics `lines_found` and `lines_correct`, the kinds and the redirect targets to `evals/alert_mail.py`, and the argument `transport` to `find_postings`. Read the new form of the `.json` in `load_cases` and `scores`, which treats every object as `held` today. The eval reports both metrics as absent while the finder returns no lines.
  - Test first in `tests/test_eval_alert_mail.py` with fixed answers: the scenarios of „Eval of the mail lines“ and „Mails of the line eval“.
  - Also test that an optional line counts in neither metric, that equal lines count once, and that the eval leaves out a mail without expected lines.
- [ ] 1.2 Create the twelve anonymized mails and their `.json` with a local script, as design.md → Eval describes. Open no link of the original mails, and run neither `preview` nor `find_postings` with a tracking host on them, because both request the link.
  - Add the new cases to `MODEL_CASES` in `tests/test_eval_alert_mail.py` and `test_alert_mail_regression.py`.
  - Extend `tests/test_alert_mail_fixtures.py` to the new form of the `.json`: the text that the model reads contains every expected and optional line, and every redirect target is on an `example.*` host.
  - Run the deny-list check on every new file, and name its result in the PR without the values.
  - Show the user the mails and the expected lines locally. Commit the files only after the user agrees.
- [ ] 1.3 Name the price of one eval run with the configured intake model and ask the user. Run the eval after the user's yes and before any prompt change. Keep the report outside the repository.

## 2. Mail text from the finder (D1)

- [ ] 2.1 Change `intake/alert_mail.py`: number the lines and split the sentences in `model_view`, add `_Pick.lines`, extend the instructions, and build the text per group in `_model_path`. Add `MAX_MAIL_TEXT`, and add `Entry.mail_text` and `named_lines` with `repr=False`. Update the module docstring.
  - Test first in `tests/test_alert_mail_model.py` with a fake model: the scenarios of „Mail text of an entry“ and „Usable mail text“.
  - Also test a number that the mail does not hold, an ambiguous group without a text, a masked address inside a line, and a split abbreviation that the copy joins again.

## 3. Source type and availability (D7)

- [ ] 3.1 Add the source type `mail` to `data/models.py`, with the `urls` rule in the model and in the schema's `if`. Regenerate the schema with `uv run --directory backend python -m jobadvaisor.data.schemas`.
  - Test first in `tests/test_data_models.py`: „Posting without a link“.
  - Also check that `test_schemas.py::test_committed_schemas_match_the_models` passes. Add the new value to the message that `test_loader.py` pins.
- [ ] 3.2 Change `_links` in `availability.py`, add `mail_text` to the row in `pool.py`, and change `data/fill_company_facts.py`.
  - Test first in `tests/test_availability.py`, `test_pool.py` and `test_fill_company_facts.py`: „Posting with a mail text not checked“.
  - Also test that `checkable` is false for such a posting, that the row holds the field, and that the backfill handles the posting's company.

## 4. Held record (D2)

- [ ] 4.1 Pass `HeldRead` through `preview`, `PastedLogins`, `_Check.keep_logins`, `MailboxChecks.finish` and `AlertRuns`. Change the `Finder` type and the fake finders.
  - Test first in `tests/test_tracking_links.py`, `test_tracking_mailbox.py` and `test_alert_runs.py`: „Short digest after a longer mail“ and „Retry from „Offene Links“ without a mail text“.
  - Also test that `repr` holds no text, and that `preview` hands over nothing for an entry without a login address.
- [ ] 4.2 Add `duplicate.mail_text` and `reread` to `preview`, and set `reread` in `keep_logins`.
  - Test first in `tests/test_api_alert_mails.py` and `test_tracking_mailbox.py`: „Posting comes back“, „No login address“ and „Posting in two mails of a check“ at the API.
  - Also test that an ambiguous link and a hand-settled link have no `reread`, and test a check whose login address comes from another mail than the entry.

## 5. Store and replace (D3, D4, D5, D6)

- [ ] 5.1 Change `intake/postings.py` and `alert_runs.py`: add `LoginRead.mail_text` and `title`, skip the loop in `find_posting`, and compare a `mail` submission by link only.
  - Test first in `tests/test_intake_postings.py` and `test_alert_runs.py`: the scenarios of „Posting stored from the mail text“, „Failures that do not lead to the mail text“ and „Mail text not compared with other postings“.
  - Also test that a disputed 404 still runs the loop.
- [ ] 5.2 Add the required keyword `text` to `write_score` (with `TextChangedError`) and to `write_guard` in `data/writer.py`, and add `replace_text`. Pass the text in `tools/guard.py`, `triage/graph.py`, `evals/agent.py` and the tests that call the two writers.
  - Test first in `tests/test_score_pool_storage.py`, `test_guard.py`, `test_triage_graph.py` and `test_runs_score.py`: the scenarios of „Results of an earlier text not written“ and „Score of a replaced text“. Use events and no sleeps.
  - Also test that the pass record counts only written scores.
  - Also test that a posting keeps the mail text and its score when `replace_text` cannot write the posting.
  - Also test that `write_guard` stores the new result of an unchanged posting with a title, company and place, and that the caller treats a returned posting without a result as unscreened.
- [ ] 5.3 Add `complete_posting`, `Duplicate.completed`, the second read in `add_from_url` and the run state `completed`. Count it as done in `AlertRuns.read`.
  - Test first in `tests/test_intake_postings.py` and `test_alert_runs.py`: the scenarios of „Posting with a mail text read again“, „Mail text replaced by the full text“ and „Fields of a posting with a replaced text“.
  - Also test that the app keeps a correction that the user makes during the read, that a run with a completed entry reaches its total, and that the app removes the entry's row from „Offene Links“.
- [ ] 5.4 Extend `tests/test_tracking_secrecy.py` with the marker sentence: „Preview and run“ and „Error that quotes the text“, also for a failed replacement. Run the mutation check of design.md → Regression coverage and restore every mutation.

## 6. Frontend (D8)

- [ ] 6.1 Change `api.ts`, add `MailTextBadge`, and change `PostingPage.tsx` and `PoolView.tsx` with the filter.
  - Test first: the scenarios of „Mark „Nur Mailtext““, „Mail text on the posting page“ and „Posting with a mail text named in the pool“, and the scenarios „Postings with a mail text“ and „Text from an alert mail“.
- [ ] 6.2 Change `lib/alert.ts`, `lib/alert-run.ts`, `alert-pick.tsx`, `alert-run.tsx` and `AlertMailView.tsx`.
  - Test first: the scenarios of „Stored mail text in the pick list“, also in the mailbox pick list, the scenarios of „Run row of a mail text“, and the scenario „Completed entries“.
  - Also run the axe check on each new row.
- [ ] 6.3 Add a walkthrough with a fake finder to `tests/e2e/`. The test pastes a mail, stores an entry from its mail text, finds it with „Nur Mailtext“, pastes a second mail and expects „Voller Text ergänzt“. Compare each changed view with the design canvas at desktop and phone width afterwards.

## 7. Close-out

- [ ] 7.1 Update the README: describe the mail text, the replacement and the deleted score in „Job alert mails“ and „Run“, the source type `mail` in „Update“, and the lines in the eval paragraph. Set ADR 0026 to Accepted, also in `docs/decisions/README.md`. Add a note to the consequence in ADR 0011 that ADR 0026 changes.
- [ ] 7.2 Name the price and ask the user. Run the eval with the new prompt after the user's yes, and compare the result with the bar and the baseline. Ask again before each further paid run after a prompt change.
- [ ] 7.3 Run `uv run --directory backend ruff check`, `env -C backend .venv/bin/python -m pytest -q`, `rtk proxy npm --prefix frontend run lint`, `npm --prefix frontend test` and `npm --prefix frontend run build`.
