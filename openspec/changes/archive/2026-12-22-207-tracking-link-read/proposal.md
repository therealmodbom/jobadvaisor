# Read a posting through its fresh tracking link

## Why

A posting behind a tracking link of a login-walled platform stays in „Offene Links“. The run fetches the posting's cleaned link (#206) and reaches the sign-in page. [ADR 0025](../../../../docs/decisions/0025-a-run-reads-through-the-first-redirect-address-of-a-tracking-link.md) holds the decision that solves this, its limits and the rejected alternatives. This proposal does not repeat them.

## What Changes

- An alert run reads an entry through the first redirect address of its tracking link (the entry's login address), as ADR 0025 decides. The entry takes today's path when that read fails.
- The policy pack holds optional cut rules per host: a start marker and an optional end marker. The app cuts the matching part from a page's text before the content guard, the intake model and the data repository see it.
- An entry with a held login address shows preselected in the pick list, also when its host is login-walled.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `posting-intake`: holds the login address, reads through it, cuts personal page parts, and narrows the rule on personal parameters and the tracking confidentiality rule.
- `data-repository`: the policy pack accepts cut rules.
- `web-ui`: the pick list preselects an entry with a held login address; the attempts name the new read step; the tracking host editor names the read and the login on the user's account.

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
- No API body changes.
- No prompt changes, so no eval changes.
