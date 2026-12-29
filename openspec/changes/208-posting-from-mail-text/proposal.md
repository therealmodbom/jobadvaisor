# Store a posting from the mail's text

## Why

A tracking link in an alert mail can lead to a page that requires a login. The run reads such a page through the entry's login address ([ADR 0025](../../../docs/decisions/0025-a-run-reads-through-the-first-redirect-address-of-a-tracking-link.md)). This read fails when the job board no longer accepts the address. The run then reads the cleaned link and gets only a sign-in page. The app lists the link in „Offene Links“ and stores no posting. The user cannot rate or score the posting, although the mail states its title, company, place and other facts.

## What Changes

- The intake model names the lines of the mail that describe a posting, by number, for each posting it picks. The app copies these lines from its own copy of the mail ([ADR 0026](../../../docs/decisions/0026-the-model-names-the-mail-lines-of-a-posting.md)).
- An alert run stores a posting from this mail text when neither the login address nor the cleaned link returns a posting text. The posting has the new source type "mail".
- The UI marks such a posting with „Nur Mailtext“. The pool gets a filter with the same name.
- An alert run reads the page of such a posting again when a later mail lists the posting with a new tracking link. The app finds the stored posting by its cleaned link, which is the same in both mails. The source type "mail" tells the app that the stored text comes from a mail. The app replaces this text only when the run reads a posting text from the page. The source type then changes to "url", so the app does not replace the text a second time.
- **User action with a side effect:** the user adds such an entry again, and the app deletes the posting's score when it replaces the mail text. The app keeps the rating. The run row states both after the run.
- An alert run saves a paid search. Today the run lets the model search the web for the posting when it cannot read the posting's page. The run now stores the mail text instead and skips this search. The run still searches for a new posting in three cases:
  - The app has no usable mail text for the entry. Examples are an entry without a login address, a mail that states only the title, and a text of more than 3,000 characters.
  - The page says that the posting is closed or no longer exists.
  - One attempt reports that the page does not exist, and another attempt fails for a different reason, such as a server error.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `posting-intake`: the app takes the mail text from the mail, stores it, reads the page of such a posting again and replaces the text.
- `data-repository`: the format accepts the source type "mail". The app does not store a score or a screening result that belongs to an earlier text.
- `posting-pool`: the pool names and filters postings with a mail text. The availability check does not cover them, because their page requires a login. The job board answers the check with a sign-in page and HTTP 200, and the check would report a closed posting as available.
- `web-ui`: the UI shows the mark, the posting page, the pick list, the run rows and both filters.

## Non-goals

- The user cannot replace a mail text by pasting the full text, and cannot correct a stored text (#217).
- The app does not read a posting with a mail text again without a new mail, neither from a link that the user adds by hand nor on a schedule (#183).
- The app does not keep a session of the user's own login (#214).
- The app takes no mail text for an entry without a login address, such as an entry of a mail that a fixed rule reads.
- The app does not set a stored posting to closed when the read for the full text finds that the link is gone.
- The app does not score short texts differently. The judge gets the mail text like any posting text.
- This change does not repair the read through the login address.

## Impact

- Backend: `intake/alert_mail.py`, `alert_runs.py`, `mailbox_checks.py`, `postings.py`, `availability.py`, `pool.py`, `triage/graph.py`, `tools/guard.py`, `data/models.py`, `data/writer.py`, `data/fill_company_facts.py`, `evals/alert_mail.py` and the generated posting schema.
- Frontend: `api.ts`, `lib/alert.ts`, `lib/alert-run.ts`, `components/alert-pick.tsx`, `alert-run.tsx`, `posting.tsx`, `views/PostingPage.tsx`, `PoolView.tsx`, `AlertMailView.tsx`.
- API: the preview, the run state and the pool row get new fields. The run state gets the new value `completed`. The change removes no field.
- Data: an older app version cannot load a data repository that holds a posting with the source type "mail".
- Eval: the finder's prompt and answer change, so the alert mail eval gets new metrics and fixtures.
