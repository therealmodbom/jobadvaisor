# Tracking links in alert previews

## Why

The finder removes personal parameters before grouping postings. Two titles behind one tracking path can therefore share an unusable address. The preview offers a single posting behind such an address as addable. The run then fetches that address, fails and leaves a row in „Offene Links“.

## What Changes

The user lists tracking hosts on the add page. Paste and mailbox previews read redirect headers for selected links on those hosts. The app groups postings by cleaned destination and explains why a link cannot be used. Alert runs refuse listed tracking addresses.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `posting-intake` resolves selected links and protects personal parameters.
- `data-repository` stores the optional host list.
- `web-ui` edits the list and locks unresolved entries.

## Non-goals

This change excludes authenticated reads, extraction from mail text, host suggestions, moving settings, single-link intake and list import.

## Impact

The policy API gains a host editor endpoint. Both previews gain a failure reason and allow a missing destination. A preview can register clicks and take longer. The policy pack keeps schema version 1, and the app uses existing HTTP support.
