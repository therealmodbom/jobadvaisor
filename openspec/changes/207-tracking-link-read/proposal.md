# Read a posting through its fresh tracking link

## Why

Since #206, a posting behind a tracking link has its own cleaned link. On some platforms that link shows the posting only to a logged-in visitor. The run fetches the cleaned link, reaches the sign-in page and leaves the entry in „Offene Links“. The first redirect address of a fresh tracking link logs the visitor in and shows the posting text. The user allowed the app to follow it (#115, decision 1).

## What Changes

- The preview keeps the first redirect address of each resolved tracking link in server memory, beside its pick list or its pasted preview, and finds it by the entry's cleaned link. API bodies stay as they are.
- An alert run reads an entry through that login address first, in a browser of its own. The read counts only when its final address, cleaned, equals the entry's link. Otherwise the entry takes today's path.
- The run's redirect guard lets a hop on the entry's own host carry parameters during that read. It still refuses tracking hosts, closed redirects and non-public addresses.
- The policy pack holds optional cut rules per host: a start marker and an optional end marker. The app cuts the matching part from a page's text before the content guard, the intake model and the data repository see it.
- An entry with a held login address shows preselected in the pick list, also when its host is login-walled.
- ADR 0025 records the exception to ADR 0012 and ADR 0024.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `posting-intake`: holds the login address, reads through it, cuts personal page parts, and narrows the rule on personal parameters and the tracking confidentiality rule.
- `data-repository`: the policy pack accepts cut rules.
- `web-ui`: the pick list preselects an entry with a held login address; the attempts name the new read step.

## Non-goals

- The fallback to the mail's text (#208).
- A session of the user's own login kept by the app (#214, approach 1).
- Keeping login addresses across a restart (#179 must never persist them).
- An editor for the cut rules (#146).
- A read through the login address for a retry from „Offene Links“ or for a text duplicate stored anyway.

## Impact

- Backend: `intake/alert_mail.py`, `alert_runs.py`, `mailbox_checks.py`, `fetch.py`, `ladder.py`, `postings.py`, `loop.py`, `api/app.py`, `data/models.py` and the generated policy pack schema.
- Frontend: one step label and one reason label in `components/attempts.tsx`.
- The policy pack keeps schema version 1. An older app rejects a pack that holds cut rules, as it rejects one with tracking hosts.
- The platform registers each read through a login address as a click and a login.
- No prompt changes, so no eval changes.
