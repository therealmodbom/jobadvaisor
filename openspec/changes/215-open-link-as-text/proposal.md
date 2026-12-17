# Proposal

This file is the entry point of the change. The requirements are in [`specs/web-ui/spec.md`](specs/web-ui/spec.md) and [`specs/posting-intake/spec.md`](specs/posting-intake/spec.md), the technical approach is in [`design.md`](design.md), and the work steps are in [`tasks.md`](tasks.md).

## Why

„Offene Links“ lists the links that an alert run could not settle. Some of these links lead to a page that needs a login, so the app cannot read them. The user then copies the posting's text from the browser and adds it through „Text einfügen“.

The app stores that posting, but it does not know which open link the text belongs to. The link stays in the list, and „Alle erneut versuchen“ tries it again. The user has to remove each row by hand. The stored posting has no link, so the user cannot open it from the app.

An open link's row does not offer „Text einfügen“ either. The button appears only after another failed try.

This change implements [#215 (Offene Links: a link stays open after its posting was added as text)](https://github.com/therealmodbom/jobadvaisor/issues/215).

## What Changes

- **„Text einfügen“ on each open link.** Each open row of „Offene Links“ gets the button „Text einfügen“. The entries under „Ohne Link“ already have it.
- **The form knows the entry.** The text form names the entry that the user came from. The user can paste the text or switch to „PDF“, and can detach the entry with „Zuordnung lösen“.
- **The entry leaves the list.** The app removes the entry from „Offene Links“ when it has stored the posting. This holds for an open link and for an entry under „Ohne Link“.
- **The posting gets the link.** The stored posting holds the open link, so the user can open it from the posting page. An entry under „Ohne Link“ has no link to give.
- **A posting that is already stored.** The app stores no second posting when the text matches a stored one. The stored posting gets the link, and the entry leaves the list. The result shows which posting that is.
- **The same from a run's failed entry.** „Text einfügen“ and „PDF hochladen“ of a failed entry in a run view carry that entry's link too.
- **Side effect: the availability check covers the posting.** A posting added as text has no link today, so no check reads it. The next check reads a posting that holds the open link, unless the link's host is on the login-wall list. The app sets no availability when it stores the text.
- **Exception: a link on a tracking host.** The app does not store a link on a listed tracking host, because the check would request it. The entry still leaves the list, and the result shows the link and says that the posting did not get it. A posting that already holds such a link keeps it.

## Non-goals

- Matching a text to an open link without the user's choice. A text or PDF that the user adds from the add page itself changes no entry of „Offene Links“.
- „Als eigene Anzeige speichern“ for a text or PDF that the app matched to a stored posting. The result names the matched posting, but the app offers no way to undo a wrong match.
- Adding or removing links on the posting page: [#205 (Posting page: attach any number of links to a stored posting by hand)](https://github.com/therealmodbom/jobadvaisor/issues/205).
- A link that the user enters by hand and that is already open: [#192 (Unsettled links: a link entered by hand that is already open)](https://github.com/therealmodbom/jobadvaisor/issues/192). A failed single link or a failed link among several links on the add page keeps its „Text einfügen“ without a link.
- „Text einfügen“ in a pick list. Its entries are not in „Offene Links“ yet.
- A company lookup for the posting. The app looks a company up only for a posting that it read from a link.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `posting-intake`: adds „Text or PDF added for an open link“, „Entry removed with the add“, „Text or PDF for a stored posting adds the open link“, „Text or PDF added for a locked entry“, „Open link on a tracking host is not stored“, „Refused add for an entry of the list“, „Run that starts during an add“ and „Entry kept when its add fails“.
- `web-ui`: adds „Entry named in the text and PDF form“, „How long the form names the entry“, „Result of an add for an entry of „Offene Links““, „Duplicate by text for an open link“, „Refused add for an entry in the form“ and „Failed run entry hands over its link“. Changes „Buttons of an open unsettled link's row“, „Actions on a locked entry“, „Count of unsettled links“, „Text similarity meter“ and „Posting no check can read, on its page“.

## Impact

- **API:** `POST /postings` takes the optional form fields `open_link` and `locked_title`, and its answer gets the field `entry`.
- **Backend:** `api/app.py`, `intake/postings.py`, `intake/alert_runs.py`.
- **Frontend:** `views/IntakeView.tsx`, `views/UnsettledLinksView.tsx`, `views/AlertMailView.tsx`, `views/MailboxView.tsx`, `components/alert-run.tsx`, `api.ts`.
- **Data repository:** no schema change. A posting with the source type `text` or `pdf` can hold `urls` already.
- **Docs:** the README section „Open links“.
- **Evals:** none. The change adds no model call and changes no prompt.
