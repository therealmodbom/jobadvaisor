# 0025. A run reads through the first redirect address of a tracking link

## Status

Accepted, 2026-12-22.

## Context

[ADR 0012](0012-links-from-a-mail-cleaned-by-an-allow-list.md) removes personal parameters from a mail's link before any fetch, and refuses a redirect to an address with such parameters. [ADR 0024](0024-tracking-requests-in-mail-previews.md) lets the preview send a tracking link to its listed host and states that the app discards the raw addresses.

A tracking link of some platforms redirects to a posting address with a login token. That first redirect address, while it is fresh, logs the visitor in and shows the posting text. The cleaned address shows only a sign-in page. The user allowed the app to follow the link.

## Decision

The preview keeps the first redirect address of a resolved tracking link in server memory. An alert run reads the entry through that address in one read, in a browser of its own, and judges the read by its outcome: the page counts only when its final address, cleaned, equals the entry's link.

The run's redirect guard lets a hop on the host of the entry's link carry parameters during that read. Every other refusal stays: tracking hosts, closed redirects, non-public addresses and personal parameters on any other host.

The address never leaves memory. No response, run state, attempt, file, log, error or model input holds it, and a restart loses it.

## Alternatives considered

- **Start the read at the raw tracking link.** Rejected. The run would need an exception to its refusal of tracking hosts in every fetch guard, and the tracking service would register a second click.
- **Drop the parameter rule for the whole read.** Rejected. A redirect to another host, such as an analytics or a partner address, would then receive the login token.
- **Keep a session of the user's own login on the server** (#214, approach 1). Rejected for now. It keeps a secret on the server and needs a sign-in flow, while a fresh link needs neither.
- **Judge a link by its age.** Rejected. Links of one mail type log in for days and links of another fail within days, so no fixed age holds.

## Consequences

- ADR 0012 gains a second exception: the read through a login address. ADR 0024's statement that the app discards the raw addresses no longer holds for the first redirect address.
- The platform registers each read as a click and a login on the user's account. The user accepts this. Since 2026-12-28 a read opens the address a second time when the page stays empty or the browser fails, so the platform can register two.
- Each login address serves one read. A later run of the same link reads the cleaned link and reaches the sign-in page.
- The logged-in page holds personal parts of the user's account. The app has to remove them before it screens, reads or stores the text.
