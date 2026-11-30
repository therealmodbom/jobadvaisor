# 0021. Links added for a text duplicate, recorded apart

## Status

Accepted, 2026-11-30.

## Context

When intake reads a link whose page duplicates a stored posting by text, it returns the stored posting and drops the link (#189 (Intake: a link added for a stored posting is dropped, so a closed posting stays closed)). The availability check already keeps a posting available while one of its links shows it, but it only sees the links the posting was stored with. A text match can also be wrong: two distinct postings of one employer can share most of their text, so the user needs a way to undo a match.

## Decision

A link that duplicates a stored posting by text is added to that posting's `urls`, and also named in a new optional field `added_urls`. The check reads `urls` as before, so an added live link keeps the posting available. `added_urls` tells the links the posting was stored with from those a text match brought in: only an added link can be moved to a posting of its own on request, and the list import does not treat an added link as the entry's listed link.

## Alternatives considered

- **Keep dropping the link:** rejected, it is the defect: a posting closed on one board stays closed while the employer still lists it.
- **Store the page as a posting of its own and link the two:** rejected, it doubles the posting in the pool, in passes and in ratings, which the duplicate detection exists to prevent.
- **Tell the links apart by position in `urls` (the first one is the original):** rejected, because a posting can be stored with two links (the submitted one and a redirect target), and the list import cannot see on a later upload which links were added.
- **Turn `urls` into records with their origin:** rejected, every reader of `urls` (check, duplicate detection, UI, schema) would change for a fact only two places need.

## Consequences

- A posting file can carry `added_urls`, each also in `urls`. The field is optional and keeps the schema version, so existing files stay valid; a version of the app from before this change rejects a file that carries it.
- Moving a link out takes it from both fields in one write.
- A later change that lists all of a posting's links can show which ones a text match added.
