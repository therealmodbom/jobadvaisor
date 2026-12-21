# Tasks

Each task starts with a failing test. „Test first“ names the scenarios of the delta specs that the tests cover. All fixtures use fictional `example.com` hosts and invented markers.

## 1. Cut rules (D7)

- [ ] 1.1 `data/models.py`: `CutRule` and `PolicyPack.cut_rules`; regenerate the schema with `uv run --directory backend python -m jobadvaisor.data.schemas`. Test first in `tests/test_data_models.py`: the scenarios of „Cut rules in the policy pack“, also a rule without `start` and a malformed host; `test_schemas.py::test_committed_schemas_match_the_models` passes
- [ ] 1.2 `intake/fetch.py` and `intake/ladder.py`: the context variable `cut_rules`, `cut(url, text)`, its use in `page_from_html` after the closed check and before `MIN_PAGE_TEXT`, and `closed_rules_of` setting both variables. Test first in `tests/test_intake_fetch.py`: both personal parts cut by two rules, start marker missing, end marker missing, a rule without an end marker, case-insensitive markers, rule order, a subdomain host, and too little text after the cut
- [ ] 1.3 `intake/loop.py`: the loop's page view cuts its `html_text` fallback by the final address. Test first in `tests/test_intake_loop.py`: a page without posting text under a host with a cut rule reaches the loop model without the cut part

## 2. Login address in memory (D1, D2, D6)

- [ ] 2.1 `intake/alert_mail.py`: `_resolve` returns the login address, `Entry.login` with `repr=False`, `_model_path` keeps the first pick's address per group, `preview` takes `hold` and computes `login_walled` with the held addresses; update the module, `_resolver` and `preview` docstrings. Test first in `tests/test_tracking_links.py`: the scenario „Pasted mail with tracking links“, the first of several links to one cleaned link wins, no address in the answer, the record line or `repr(entry)`, and „Login wall with a login address“
- [ ] 2.2 `intake/alert_runs.py` `PastedLogins` and `api/app.py`: the preview route passes `replace` as `hold`. Test first in `tests/test_api_alert_mails.py`: a second pasted preview replaces the first one's addresses, also with no tracking link
- [ ] 2.3 `intake/mailbox_checks.py`: `_Check.logins`, filled in `_read_mail` and `read_oversized` with `setdefault`, cleared in `_close`; the `Finder` type takes `hold`, and the fake finders of the tests take it. Test first in `tests/test_tracking_mailbox.py`: the first offering mail holds the address, `read` returns no address, „Pick list finished with unpicked entries“, an account change drops them

## 3. The run reads through the login address (D3, D4, D5)

- [ ] 3.1 `intake/fetch.py`: `download_rendered(..., own_host=...)` and the `_refusal` exception for a public hop on `own_host`. Test first in `tests/test_redirect_guard.py`: „Login read redirect on the entry's host“, „Login read redirect to another host“, a subdomain of `own_host` still needs `navigation_allowed`, an excluded host and a closed redirect are refused before the exception, and without `own_host` today's tests stay green
- [ ] 3.2 `intake/fetch.py` `read_through_login` and `LOGIN_ELSEWHERE`, `intake/postings.py` `LoginRead` and the `login` keyword of `add_from_url` and `find_posting`. Test first in `tests/test_intake_postings.py`, with a fake browser read: „Readable page“ stores the entry's link as the only URL, „Expired login address“ goes on to the ladder and the loop with the login attempt on the entry's link, „Host on the login-wall list“, „Stored link already in the pool“ sends no read, a hand-settled link sends no read, and a browser message naming the address becomes `browser failed`
- [ ] 3.3 `intake/alert_runs.py`: `start(..., logins=...)` called after the claim and the start write, `_logins` beside `_held`, popped per entry and passed to `add_entry`, cleared in `_run`'s `finally` and `start`'s `except`; `api/app.py` passes `PastedLogins.take`, `MailboxChecks.finish` passes the chosen entries' addresses. Test first in `tests/test_alert_runs.py` and `tests/test_api_alert_mails.py`: „Retry from „Offene Links““, „Text duplicate stored anyway“, a refused start (busy run) keeps the addresses with the preview, a settled entry pops nothing, `read` never returns an address
- [ ] 3.4 Real browser: „Two entries“ (each read starts its own browser, no cookie of the first read reaches the second) and „No request to the tracking host“, with the launch patch of `tests/test_tracking_runs.py`. Verify with `uv run --directory backend pytest tests/test_tracking_runs.py`

## 4. Secrecy and frontend

- [ ] 4.1 `tests/test_tracking_secrecy.py`: the scenario „No trace of the chain“ as design.md → Regression coverage describes it, in the real browser, with the content guard's and the intake model's input recorded. Then the mutation check: remove the `repr=False`, the fixed browser reason and the `Page.url` replacement one at a time, see the test fail each time, and restore them
- [ ] 4.2 `frontend/src/components/attempts.tsx` and the `api.ts` comment on `login_walled`: the step and reason labels of D8. Test first in `attempts.test.tsx`: „Read through a login address ended elsewhere“; the pick list test shows a held entry preselected without the hint
- [ ] 4.3 README: the policy pack section names the cut rules and their shape, and the „Update“ section names `cut_rules` beside `tracking_hosts`. Verify that the text names no real host or marker
- [ ] 4.4 Run `uv run --directory backend ruff check`, `env -C backend .venv/bin/python -m pytest -q`, `rtk proxy npm --prefix frontend run lint`, `npm --prefix frontend test` and `npm --prefix frontend run build`
