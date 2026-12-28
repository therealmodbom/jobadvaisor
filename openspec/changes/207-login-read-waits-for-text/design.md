# Design

## Context

`fetch.download_rendered` waits for Playwright's `networkidle`: no request for 500 ms. A page that loads many script files and then evaluates them sends no request for longer than that. How long depends on the host's CPU, so the same page can be read on one machine and be empty on another.

## Decisions

### D1: Wait for the text, not for a fixed time

`download_rendered` takes an optional `text_at(address, html)`. `_late_content` asks it every 500 ms and returns the page once the text has at least `MIN_PAGE_TEXT` characters and has not changed for `STEADY_TEXT_SECONDS` (2). `LATE_TEXT_SECONDS` (15) bounds the wait.

- `read_through_login` passes `text_at`, which uses `page_from_html`. The wait and the read therefore use the same rule for what counts as posting text, cut rules included.
- `text_at` returns `None` when the page is not at the entry's link. The wait then ends at once, so an expired login address costs no extra time.
- Rejected: a fixed pause. It slows every read by the slowest case and still fails on a slower host.
- Rejected: a CSS selector for the posting. It would tie the code to one platform's markup.

### D2: One second try

`read_through_login` makes one more try after `no posting text` and `browser failed`. Each try starts a browser of its own. The other outcomes (another address, a closed page, a refused redirect, an HTTP status) are clear answers, and a second try would not change them.

- The attempts list holds one attempt for the read, with the outcome of the last try.
- The login address stays inside `read_through_login`. ADR 0025 still holds: a run uses each login address for one read of one entry.
- Rejected: `page.reload()`. It keeps the browser whose connections or scripts failed.

## Risks

- A platform can accept a login address only once. The second try then ends on the sign-in page, and the entry fails as it does without the second try.
- A page whose text changes all the time is read after 15 seconds as it is.
- Text that comes more than 2 seconds after the text before it is missing from the stored posting.
