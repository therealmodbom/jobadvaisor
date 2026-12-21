# 0024. Tracking requests in mail previews

## Status

Accepted, 2026-12-14.

[ADR 0025](0025-a-run-reads-through-the-first-redirect-address-of-a-tracking-link.md) keeps the first redirect address in memory, so the statement that the app discards the raw addresses no longer holds for that address.

## Context

The app removes personal parameters from a mail's link before a fetch ([ADR 0012](0012-links-from-a-mail-cleaned-by-an-allow-list.md)). A tracking service can use those parameters alone to distinguish postings. The service can register a click and its redirect can contain a login token.

## Decision

The preview may send a selected tracking link with its parameters to its own listed host. This exception to ADR 0012 ends at the first unlisted destination.

The user authorizes hosts explicitly. The preview reads redirect headers before grouping.

## Alternatives considered

- **Recognize a tracking link by its shape or a missing posting ID:** Rejected. Either heuristic could register clicks on hosts the user never chose.
- **Resolve during the run:** Rejected. Grouping and mailbox selection would already have lost the distinction between postings.

## Consequences

The service can count a click even if the user picks nothing. The preview never requests the destination. The app discards the raw addresses and applies the existing cleaning rules to the destination.
