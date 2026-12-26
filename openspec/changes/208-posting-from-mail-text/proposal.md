# Store a posting from the mail's text

## Why

A tracking link in an alert mail can lead to a page behind a login. The run reads such a page through the entry's login address ([ADR 0025](../../../docs/decisions/0025-a-run-reads-through-the-first-redirect-address-of-a-tracking-link.md)). That read fails when the address no longer logs in, and the cleaned link then shows only a sign-in page. The posting ends in „Offene Links“ without a text, although the mail states its title, company, place and other facts. The user cannot rate or score it there.

## What Changes

- The intake model names, for each posting it picks from a mail, the numbers of the lines that describe the posting. The app copies these lines from its own copy of the mail ([ADR 0026](../../../docs/decisions/0026-the-model-names-the-mail-lines-of-a-posting.md)).
- An alert run stores an entry from this mail text when neither the login address nor the cleaned link gives a posting text. The posting has the new source type "mail".
- The UI marks such a posting with „Nur Mailtext“, and the pool gets a filter of that name.
- A later mail that lists the posting with a fresh tracking link lets the run read the page once more. The full text then replaces the mail text.
- **User action with a side effect:** adding such an entry deletes the posting's score when the full text replaces the mail text. The rating stays. The run row says so after the run.
- The run starts no intake loop for an entry that has a mail text, unless its link is gone or cannot be judged.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `posting-intake`: takes the mail text, stores it, reads such a posting again and replaces the text.
- `data-repository`: accepts the source type "mail", and stores no score or screening result of an earlier text.
- `posting-pool`: names and filters postings with a mail text, and leaves them out of the availability check.
- `web-ui`: the mark, the posting page, the pick list, the run rows and both filters.

## Non-goals

- Replacing a mail text by pasting the full text, or correcting a stored text (#217).
- Reading a posting with a mail text again without a new mail, from a link the user adds by hand or on a schedule (#183).
- A session of the user's own login kept by the app (#214).
- A mail text for an entry without a login address, such as a mail that a fixed rule reads.
- Setting a stored posting to closed when the read for the full text finds its link gone.
- A different scoring for short texts. The judge gets the mail text like any posting text.
- Repairing the read through the login address.

## Impact

- Backend: `intake/alert_mail.py`, `alert_runs.py`, `mailbox_checks.py`, `postings.py`, `availability.py`, `pool.py`, `triage/graph.py`, `tools/guard.py`, `data/models.py`, `data/writer.py`, `data/fill_company_facts.py`, `evals/alert_mail.py` and the generated posting schema.
- Frontend: `api.ts`, `lib/alert.ts`, `lib/alert-run.ts`, `components/alert-pick.tsx`, `alert-run.tsx`, `posting.tsx`, `views/PostingPage.tsx`, `PoolView.tsx`, `AlertMailView.tsx`.
- API: new fields in the preview, the run state and the pool row, and the new run state `completed`. No field is removed.
- Data: an older app version cannot load a repository that holds a posting with the source type "mail".
- The finder's prompt and answer change, so the alert mail eval gets new metrics and fixtures.
