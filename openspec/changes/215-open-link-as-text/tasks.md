# Tasks

Each task starts with a failing test. „Test first“ names the scenarios of the delta specs that the tests cover.

## 1. Backend (D1 to D5)

- [ ] 1.1 `intake/postings.py`: `_recheck` sets the availability only for a submission with `source_type` `url` (D3); update the docstrings of `Submission` and `add_submission`. Test first in `tests/test_intake_duplicates.py`: a text submission with a link that duplicates a closed posting by similar text adds the link to `urls` and `added_urls`, leaves the availability closed and reports `reopened` false; a new text posting with a link is never checked and holds the link as stored with; the existing tests for a link submission stay green
- [ ] 1.2 `intake/alert_runs.py`: a read-only check whether the computing run still has to fetch a link, sharing its condition with `remove` and `settle` (D2). Test first in `tests/test_alert_runs.py`: true for a waiting link of the computing run, false for an ended one, for a link of no run and for a link without a row
- [ ] 1.3 `api/app.py`: the form fields `open_link` and `locked_title` of `POST /postings`, the order of D2, the tracking hosts of D4 and the answer field `entry` of D5; update the docstrings of `add_posting` and `stored_answer`. Test first in `tests/test_api_unsettled_links.py`: every scenario of the posting-intake delta, also 422 for a named entry with `url`, for both fields at once and for a link on a non-public host, and `entry` null for an add without a named entry. Cover both cases of D4 and a link on an unlisted host, each with a new text and with a stored similar text. Cover each row of the table in D2 with a run that a stub starts during the add, and hold its fetch with an event, not with a sleep

## 2. Frontend (D6, D7)

- [ ] 2.1 `views/IntakeView.tsx` and `api.ts`: the named entry, the note with „Zuordnung lösen“, the cleared fields, the focus, the request fields, the result's words and the messages for 409 `link in run` and 503 `policy pack unreadable`. Test first in `IntakeView.test.tsx`: the scenarios of „Entry named in the text and PDF form“, „How long the form names the entry“, „Result of an add for an entry of „Offene Links““, „Duplicate by text for an open link“, „Refused add for an entry in the form“ and „Text similarity meter“ for pasted text
- [ ] 2.2 `views/UnsettledLinksView.tsx`: „Text einfügen“ as the second button of `LinkRow`, its disabled state and the info icon's text, and the entry handed over by `LinkRow` and `LockedRow`; update the docstrings. Test first in `UnsettledLinksView.test.tsx`: the scenarios of „Buttons of an open unsettled link's row“ and „Actions on a locked entry“
- [ ] 2.3 `components/alert-run.tsx`, `views/AlertMailView.tsx`, `views/MailboxView.tsx`: a failed run entry hands over its link and title. Test first in `AlertMailView.test.tsx`, `MailboxView.test.tsx` and `UnsettledLinksView.test.tsx`: the scenarios of „Failed run entry hands over its link“

## 3. Whole-change checks

- [ ] 3.1 e2e: extend `tests/e2e/test_mailbox_walkthrough.py` while an open link is in „Offene Links“: choose „Text einfügen“, check that the field is empty and focused, add a text, and check that the row is gone, that both badges count one less and that the posting page links to the open link. Do the same for a locked entry, whose posting has no link. Check by bounding boxes at 390 px that the four buttons of an open row stack at full width inside the row. Restore the list for the later steps of the walkthrough. Verify after a frontend build with `uv run --directory backend pytest -m e2e`
- [ ] 3.2 README section „Open links“: describe „Text einfügen“ on an open link and that the entry leaves the list. Replace the sentence that says that a link settled with pasted text stays until the user removes it; it still holds for a single link. Verify that the text names no real posting or sender
- [ ] 3.3 Run `uv run --directory backend ruff check`, `uv run --directory backend pytest`, `npm --prefix frontend run lint`, `npm --prefix frontend test` and `npm --prefix frontend run build`
- [ ] 3.4 Add screenshots to the pull request: an open row with four buttons on a desktop and at 390 px, the form with the note for an open link and for an entry under „Ohne Link“, and the result of a new posting and of a duplicate by similar text
