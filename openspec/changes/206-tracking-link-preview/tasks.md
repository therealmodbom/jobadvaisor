# Tasks

## 1. Policy and editor

- [ ] 1.1 Add failing schema and API tests for absent, null, empty and populated lists, normalization, invalid replacements, preservation of other settings and removal. Implement the field, regenerate the schema and add the gated writer and GET/PUT routes. Run the drift check and policy tests.
- [ ] 1.2 Add failing IntakeView tests for the click warning, add, validation and removal. Implement the editor beside the login-wall list and rerun the tests. Document the update order in README „Update“.

## 2. Preview and run

- [ ] 2.1 Add failing default pytest cases with the unknown-redirect fixture, fake model and recording HTTP transport. Assert distinct cleaned targets after a live policy save, unchanged unlisted behavior after removal, matching titles, ambiguity, fixed-rule links retaining their existing behavior without tracking requests, mail order and truncation. Assert selected links only, host boundaries, relative hops, sequential requests, disabled redirects and zero target requests. Implement resolution and grouping in the shared preview path and update its documentation. Rerun the cases.
- [ ] 2.2 Add failing paste and mailbox tests for every condition and reason in the design, including the last allowed hop, missing Location and excluded paths. Implement locked entries and skip their URL lookups. Verify a later good entry survives.
- [ ] 2.3 Add failing integration tests for handled mails with each locked reason, duplicate and settled targets, login-wall selection and search, cross-mail offers, finish validation and cleaned run and list keys. Wire both mailbox paths and verify the tests.
- [ ] 2.4 Add failing tests for direct submissions with query or path markers, legacy tracking entries, redirects and secondary requests. Assert failed state and reason with no fetcher call for listed entries. Implement submission sanitization before waiting rows and run state, linkless failure rendering and run guards and verify unrelated intake still works.
- [ ] 2.5 Add failing secrecy tests with synthetic query markers on tracking and destination URLs, including errors. Check paste responses, mailbox state, preview JSONL, debug logs including HTTP libraries, exceptions, model inputs and traces, run responses, repository files and unsettled-links.json after a run. Close leaks and rerun without network access.

## 3. Pick lists and verification

- [ ] 3.1 Add failing frontend tests for both pick lists and the refused direct-submission run row covering each reason, locked badge, no link, text action, bulk selection, successful links and login-wall defaults. Update API types, selection and rendering. Rerun the tests.
- [ ] 3.2 Run backend ruff and pytest, frontend lint, tests and build, browser walkthroughs. Verify both README images remain unchanged.
- [ ] 3.3 Set ADR 0024 to Accepted with the implementation date and verify its index link, sync any changed deltas and validate the change and baseline specs.
