# 0022. Hand outcome kept on the unsettled link's row

## Status

Accepted, 2026-12-02.

## Context

The user opens a link from „Offene Links“ and sees that the posting is closed or the page is gone ([#169 (Unsettled links, step 2: set a link's outcome by hand)](https://github.com/therealmodbom/jobadvaisor/issues/169)). The app must then keep every later alert run from fetching the link, mark the link in a later pick list, and let the user undo the outcome. A later change ([#166 (Unsettled links, step 4: remember links a run judged closed)](https://github.com/therealmodbom/jobadvaisor/issues/166)) records closed links for the same purpose, this time from a run's own judgement. [ADR 0020](0020-unsettled-links-kept-apart-from-their-mail.md) made `unsettled-links.json` the file that holds every link the user still has to handle.

## Decision

The app stores the hand outcome as a field on the link's own row in `unsettled-links.json`, under the row's key (`normalize_url`). The row keeps its last state next to that field, so an undo only clears the field. Alert runs and pick lists read the same row to skip the link and to mark it.

## Alternatives considered

- **A stub posting that holds only the URL, marked closed:** rejected. Every reader of postings would treat the stub as a real posting, and about 25 readers would need a filter. The availability check would fetch the stub again with every open posting. A scoring pass would score the stub once the availability check reopened it. The posting schema requires text, title and company, which a stub does not have. The app would also answer „Schon gespeichert“ when the user later enters the link by hand.
- **A separate file of settled links:** rejected. Every reader would join two files to learn the state of one link. The change for #166 would then add a third source to that join instead of filling the same field.
- **Drop the row and remember the link elsewhere:** rejected. The app would need a second store for the undo. Without that store, the user could not correct a wrong choice.

## Consequences

- Runs, pick lists and the list view read one file and one key to decide whether a link is settled.
- The change for #166 fills the same field and adds the source of the outcome.
- An older release rejects a row with the new field, because its models refuse unknown fields. The user must therefore undo every hand outcome before a rollback.
