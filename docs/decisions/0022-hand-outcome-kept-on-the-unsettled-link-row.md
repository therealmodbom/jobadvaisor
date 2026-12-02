# 0022. Hand outcome kept on the unsettled link's row

## Status

Accepted, 2026-12-02.

## Context

The user opens a link from „Offene Links“ and sees that the posting is closed or the page is gone ([#169 (Unsettled links, step 2: set a link's outcome by hand)](https://github.com/therealmodbom/jobadvaisor/issues/169)). The app must then keep every later alert run from fetching the link, mark the link in a later pick list, and let the user undo the outcome. A later step ([#166 (Unsettled links, step 4: remember links a run judged closed)](https://github.com/therealmodbom/jobadvaisor/issues/166)) records links a run judged closed for the same purpose. [ADR 0020](0020-unsettled-links-kept-apart-from-their-mail.md) made `unsettled-links.json` the place where a link waits for the user.

## Decision

The hand outcome is a field on the link's own row in `unsettled-links.json`, keyed like the row (`normalize_url`). The row keeps its last state beside it, so an undo only clears the field. Alert runs and pick lists read the same row to skip and to mark the link.

## Alternatives considered

- **A stub posting that holds only the URL, marked closed:** rejected. Every reader of postings would treat it as a real posting: the availability check fetches every open posting again, a scoring pass would score one that reopened, about 25 readers would need a filter, the posting schema requires text, title and company, and a link the user types in later would end as „Schon gespeichert“.
- **A separate file of settled links:** rejected. A link would then live in two files, every reader would join them, and #166 would add a third source to the join instead of filling the same field.
- **Drop the row and remember the link elsewhere:** rejected. Undo would need a second store, and a mis-click would stay forever unless a later mail offered the link again.

## Consequences

- Runs, pick lists and the list view read one file and one key to decide whether a link is settled.
- #166 fills the same field with its own source of the outcome.
- An older release rejects a row with the new field (unknown fields fail validation), so a rollback needs the hand outcomes undone first.
