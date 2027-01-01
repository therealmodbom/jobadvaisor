# Architecture Decision Records

One file per significant decision: `NNNN-<kebab-title>.md`, numbered in order, never renumbered.

Each ADR has the sections Status, Context, Decision, Alternatives considered, Consequences. A superseded ADR stays and links its successor.

## Index

| # | Title | Status |
|---|---|---|
| 0001 | [Git repository as the user data store](0001-git-repository-as-user-data-store.md) | Accepted, "the app never commits" superseded by 0010 |
| 0002 | [Legacy exporter outside the app](0002-legacy-exporter-outside-the-app.md) | Accepted |
| 0003 | [Provider-agnostic LLM access through LangChain](0003-provider-agnostic-llm-access-through-langchain.md) | Accepted |
| 0004 | [SQLite and Chroma locally, Postgres as the later adapter](0004-sqlite-and-chroma-locally-postgres-later.md) | Accepted |
| 0005 | [Hybrid agent design: fixed triage graph plus a free agent over the same tools](0005-hybrid-agent-design.md) | Accepted |
| 0006 | [Pydantic models as the single source of the data repository's JSON Schemas](0006-pydantic-models-as-schema-source.md) | Accepted |
| 0007 | [Layout-free list import with a stored mapping](0007-layout-free-list-import-with-a-stored-mapping.md) | Accepted |
| 0008 | [Rating strength as a second label field, not a wider verdict](0008-rating-strength-as-a-second-label-field.md) | Accepted |
| 0009 | [A release image from GHCR, published to the private network from the loopback port](0009-container-from-ghcr-behind-tailscale-serve.md) | Accepted, hand commit and push superseded by 0010 |
| 0010 | [The app commits and pushes the data repository](0010-the-app-commits-and-pushes-the-data-repository.md) | Accepted |
| 0011 | [Alert mails read by link rules, and a model that picks link numbers](0011-alert-mails-read-by-link-rules-and-a-model-that-picks-link-numbers.md) | Accepted |
| 0012 | [Links from a mail cleaned by an allow-list, not a deny-list](0012-links-from-a-mail-cleaned-by-an-allow-list.md) | Accepted; exceptions in [0024](0024-tracking-requests-in-mail-previews.md) and [0025](0025-a-run-reads-through-the-first-redirect-address-of-a-tracking-link.md) |
| 0013 | [Pass progress and cancel kept in memory, beside the checkpoint](0013-pass-progress-and-cancel-in-memory-beside-the-checkpoint.md) | Accepted |
| 0014 | [Closed rules add to the code defaults](0014-closed-rules-add-to-the-code-defaults.md) | Accepted |
| 0015 | [Hard delete, with git history as the way back](0015-hard-delete-with-git-history-as-the-way-back.md) | Accepted |
| 0016 | [Mailbox password encrypted in the state directory, with the key from the secret configuration](0016-mailbox-password-encrypted-in-the-state-directory.md) | Accepted |
| 0017 | [IMAPClient over the standard library's imaplib](0017-imapclient-over-imaplib.md) | Accepted |
| 0018 | [A link counts as closed only on undisputed evidence](0018-closed-only-on-undisputed-evidence.md) | Accepted |
| 0019 | [A mail counts as handled by the outcome of its entries](0019-a-mail-counts-as-handled-by-the-outcome-of-its-entries.md) | Accepted, marking by outcome superseded by 0020 |
| 0020 | [Unsettled links kept apart from their mail](0020-unsettled-links-kept-apart-from-their-mail.md) | Accepted |
| 0021 | [Links added for a text duplicate, recorded apart](0021-links-added-for-a-text-duplicate-recorded-apart.md) | Accepted |
| 0022 | [Hand outcome kept on the unsettled link's row](0022-hand-outcome-kept-on-the-unsettled-link-row.md) | Accepted |
| 0023 | [Long-failing link judged by its time in the list and its tries](0023-long-failing-link-judged-by-time-in-the-list-and-tries.md) | Accepted |
| 0024 | [Tracking requests in mail previews](0024-tracking-requests-in-mail-previews.md) | Accepted, discarding the first redirect address amended by 0025 |
| 0025 | [A run reads through the first redirect address of a tracking link](0025-a-run-reads-through-the-first-redirect-address-of-a-tracking-link.md) | Accepted |
| 0026 | [The model names the mail lines of a posting](0026-the-model-names-the-mail-lines-of-a-posting.md) | Proposed |
