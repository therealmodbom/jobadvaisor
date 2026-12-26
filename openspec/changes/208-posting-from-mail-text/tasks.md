# Tasks

Each task starts with a failing test. „Test first“ names the scenarios of the delta specs that the tests cover. All fixtures are fictional and use `example.com` hosts.

## 1. Eval baseline and data (Eval)

- [ ] 1.1 `fixtures/intake/alert-mails/`: the expected and optional lines of every model-read case, and the four new cases of design.md → Eval. `evals/alert_mail.py`: the metrics `lines_found` and `lines_correct`, reported as absent while the finder returns no lines. Test first in `tests/test_eval_alert_mail.py` with fixed answers: the scenarios of „Eval of the mail lines“, an optional line counts in neither metric, and a case without expected lines is left out
- [ ] 1.2 Name the price of one eval run with the configured intake model and ask the user. After a yes, run the eval before any prompt change and keep the report outside the repository

## 2. Mail text from the finder (D1)

- [ ] 2.1 `intake/alert_mail.py`: numbered lines in `model_view`, the sentence split, `_Pick.lines`, the instructions, the text per group in `_model_path`, `MAX_MAIL_TEXT`, and `Entry.mail_text` and `named_lines` with `repr=False`; update the module docstring. Test first in `tests/test_alert_mail_model.py` with a fake model: the scenarios of „Mail text of an entry“ and „Usable mail text“, a number the mail does not hold, an ambiguous group without a text, a masked address inside a line, and a split abbreviation that the copy joins again

## 3. Source type and availability (D7)

- [ ] 3.1 `data/models.py`: the source type `mail` with the `urls` rule in the model and in the schema's `if`; regenerate the schema with `uv run --directory backend python -m jobadvaisor.data.schemas`. Test first in `tests/test_data_models.py`: „Posting without a link“; `test_schemas.py::test_committed_schemas_match_the_models` passes, and the message pinned in `test_loader.py` names the new value
- [ ] 3.2 `availability.py` `_links`, `pool.py` (`mail_text` in the row) and `data/fill_company_facts.py`. Test first in `tests/test_availability.py`, `test_pool.py` and `test_fill_company_facts.py`: „Posting with a mail text not checked“, `checkable` is false for such a posting, the row's field, and the backfill takes the posting's company

## 4. Held record (D2)

- [ ] 4.1 `HeldRead` through `preview`, `PastedLogins`, `_Check.keep_logins`, `MailboxChecks.finish` and `AlertRuns`, with the `Finder` type and the fake finders. Test first in `tests/test_tracking_links.py`, `test_tracking_mailbox.py`, `test_alert_runs.py`: „Short digest after a longer mail“, „Retry from „Offene Links“ without a mail text“, no text in `repr`, and an entry without a login address hands over nothing
- [ ] 4.2 `preview`: `duplicate.mail_text` and `reread`, and `keep_logins` setting `reread`. Test first in `tests/test_api_alert_mails.py` and `test_tracking_mailbox.py`: both scenarios of „Stored mail text in the pick list“ at the API, „Posting in two mails of a check“, an ambiguous and a hand-settled link without `reread`, and a check whose login address comes from another mail than the entry

## 5. Store and replace (D3, D4, D5, D6)

- [ ] 5.1 `intake/postings.py` and `alert_runs.py`: `LoginRead.mail_text` and `title`, the skipped loop in `find_posting`, the `mail` submission compared by link only. Test first in `tests/test_intake_postings.py` and `test_alert_runs.py`: the scenarios of „Posting stored from the mail text“, „Failures that do not lead to the mail text“ and „Mail text not compared with other postings“, and a disputed 404 that still runs the loop
- [ ] 5.2 `data/writer.py`: `write_score(text=…)` with `TextChangedError`, `write_guard(text=…)`, both required, and `replace_text`; `tools/guard.py`, `triage/graph.py`, `evals/agent.py` and the tests that call the two writers pass the text. Test first in `tests/test_score_pool_storage.py`, `test_guard.py`, `test_triage_graph.py` and `test_runs_score.py`: the scenarios of „Results of an earlier text not written“ and „Score of a replaced text“ with events instead of sleeps, the pass record counts written scores only, a write of the posting that raises in `replace_text` keeps the mail text and its score, an unchanged posting with a title, company and place keeps its new screening result, a company corrected during a screening does not drop the result, and a returned posting without a screening result counts as unscreened
- [ ] 5.3 `complete_posting`, `Duplicate.completed`, the re-read in `add_from_url`, the run state `completed` and `AlertRuns.read`. Test first in `tests/test_intake_postings.py` and `test_alert_runs.py`: the scenarios of „Posting with a mail text read again“, „Mail text replaced by the full text“ and „Fields of a posting with a replaced text“, a correction made during the read stays, a run with a completed entry reaches its total, and its row leaves „Offene Links“
- [ ] 5.4 `tests/test_tracking_secrecy.py`: „Preview and run“ and „Error that quotes the text“ with the marker sentence, also for a failed replacement, then the mutation check of design.md → Regression coverage. Restore every mutation

## 6. Frontend (D8)

- [ ] 6.1 `api.ts`, `MailTextBadge`, `PostingPage.tsx` and `PoolView.tsx` with the filter. Test first: the scenarios of „Mark „Nur Mailtext““, „Mail text on the posting page“, „Posting with a mail text named in the pool“, „Postings with a mail text“ and „Text from an alert mail“
- [ ] 6.2 `lib/alert.ts`, `lib/alert-run.ts`, `alert-pick.tsx`, `alert-run.tsx` and `AlertMailView.tsx`. Test first: the scenarios of „Stored mail text in the pick list“, „Run row of a mail text“ and „Completed entries“, also in the mailbox pick list, and the axe check of each new row
- [ ] 6.3 `tests/e2e/`: a walkthrough with a fake finder: paste a mail, store an entry from its mail text, find it with „Nur Mailtext“, paste a second mail and see „Voller Text ergänzt“. Then compare each changed view with the design canvas at desktop and phone width

## 7. Close-out

- [ ] 7.1 README: „Job alert mails“ and „Run“ name the mail text, the replacement and the deleted score; „Update“ names the source type `mail`; the eval paragraph names the lines. ADR 0026 to Accepted, also in `docs/decisions/README.md`, and a note at ADR 0011's consequence
- [ ] 7.2 Name the price and ask the user. After a yes, run the eval with the new prompt and compare it with the bar and the baseline. Change the prompt and run again only after another yes
- [ ] 7.3 Run `uv run --directory backend ruff check`, `env -C backend .venv/bin/python -m pytest -q`, `rtk proxy npm --prefix frontend run lint`, `npm --prefix frontend test` and `npm --prefix frontend run build`
