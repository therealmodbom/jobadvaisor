# Login read waits for the posting text

## Why

A read through a login address takes the page as soon as the network is idle. A page that renders by script can compute for several seconds without a request before it shows its text. The read then finds an empty page at the right address and reports `no posting text`, although the login worked (#207).

## What Changes

- The read waits until the page's posting text is there and no longer grows, for at most 15 seconds after the network is idle.
- The read is tried a second time in a new browser when it ends without posting text or with a browser failure.
- A successful read takes at least 2 seconds longer. A read of a page that stays empty can take more than a minute before the run goes on with the entry's link.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `posting-intake`: three requirements are added: text that comes late, a navigation during the wait, and the second try.

## Impact

- `backend/jobadvaisor/intake/fetch.py` (`download_rendered`, `_late_content`) and `backend/jobadvaisor/intake/ladder.py` (`read_through_login`).
- No API, data format, setting or frontend change. No model call changes, so no eval is needed.
- The rendered fetch without a login address stays as it is.
