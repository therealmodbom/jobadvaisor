# Design

## Context

`POST /postings` (`add_posting` in `backend/jobadvaisor/api/app.py`) takes exactly one of `text`, `url` or `file`. It passes text and PDFs to `add_submission` (`intake/postings.py`) with an empty `Submission.urls`.

`AlertRuns` (`intake/alert_runs.py`) owns the list of unsettled links. `remove(url)` drops a row and `remove_locked(title)` drops a locked entry. `remove` raises `LinkInRunError` for a link that the computing run still has to fetch.

In the frontend, `IntakeView` holds the chosen source. `UnsettledLinksView`, `AlertMailView` and `MailboxView` call `onText()` and `onPdf()` without an argument, so the source switch loses the entry. The text and the file stay in their fields after an add.

`Posting.urls` is allowed for every `source_type`, so the data repository's schema stays as it is.

## Goals / Non-Goals

The goals and non-goals are in the [proposal](proposal.md).

## Decisions

### D1: The server removes the entry in the request that stores the posting

`POST /postings` takes two optional form fields: `open_link` (the link of a row) and `locked_title` (the title of a locked entry). Both are valid only with `text` or `file`, and only one of them at a time. Anything else answers 422 `invalid request`. `open_link` has to be an http(s) address on a public host (`HTTP_URL` and `public_link`, as `AlertRunEntryBody` checks it).

Rejected: the client stores the posting and then calls `DELETE /unsettled-links`. The row stays open when the client closes or loses the connection between the two calls, and the link would still need a way into the posting.

### D2: Order of the steps

The route runs these steps for a named entry:

1. It validates the fields (422).
2. It reads the list of unsettled links. An unreadable list answers 503 `unsettled links unreadable`.
3. It answers 409 `link in run` when the computing run still has to fetch the link.
4. It stores the posting or finds the duplicate (`add_submission`).
5. It removes the row or the locked entry.

Steps 1 to 3 store nothing and call no model. An entry that is missing in step 5 (`KeyError`) counts as removed. `LinkInRunError` or `DataRepositoryError` in step 5 does not fail the request: the route logs the error's type and answers `removed: false`. The posting is stored at that point, and an error answer would tell the user the opposite. A run that started between step 3 and step 5 finds the link on the stored posting and removes the row itself. A link on a tracking host (D4) is not on the posting, so its row stays until the user removes it.

The route must not hold `AlertRuns`' lock or `write_gate` across step 4, because that step can call a model.

Step 3 needs a read-only check. `AlertRuns` gets a method for it that shares the condition of `remove` and `settle` (state `waiting` and the link's key in `_holding`), so the three cannot differ.

### D3: The link goes through `Submission.urls`

The route sets `Submission.urls` to `[clean_link(open_link)]`. `add_submission` then does the rest:

- A new posting is stored with the link in `urls`. It is a link the posting was stored with (`stored_with`), not an added one.
- A duplicate by text gets the link in `urls` and `added_urls`.
- A stored posting that holds the link already is a duplicate by `url` and stays as it is.

One line has to change. `_recheck` sets the availability to available for every submission with links that is not `closed`. It has to do so only for `source_type` `url`, because the app read no page for a text or a PDF. `reopened` stays false in that case. `_prepare` distinguishes the source type already. The docstrings of `Submission` and `add_submission` say so.

The company lookup (`look_up`) stays in `add_from_url` and does not run for a text or a PDF.

### D4: Tracking hosts

A row can hold a link on a host that the user listed as a tracking host later. The availability check does not exclude tracking hosts, so a stored tracking link would be requested. The route therefore leaves the link out of `Submission.urls` when the submitted or the cleaned link is on a listed host (`tracking_entry(...).tracking`), and still removes the row. A policy pack that cannot be read answers 503 `policy pack unreadable` before anything is stored, as `run_entries` does.

### D5: Answer

`stored_answer` gets the field `entry`. It is `null` for an add without a named entry, and otherwise `{"removed": bool, "linked": bool}`:

- `removed`: the list no longer holds the entry.
- `linked`: the answered posting holds the open link (compared by `normalize_url`). It is always false for a locked entry.

### D6: The form holds the entry

`IntakeView` holds the named entry in its state: `{ url, title }` for an open link, `{ title }` for a locked entry, or `null`. `onText` and `onPdf` of `UnsettledLinksView`, `AlertMailView`, `MailboxView` and `AlertRunView` take an optional entry and pass it on. `PickRow`, `FailedLink` and `BatchResults` pass none.

- **Opening the form with an entry** clears the text and the file, and moves the focus to the text field or the file field. Without this step, the text of the first entry is still in the field when the user opens the second one. Adding it would put the second link on the first posting and remove the second row.
- **Switching between „Text einfügen“ and „PDF“** by the source buttons keeps the entry. Every other source clears it.
- **A successful add** clears the entry and calls `notifyUnsettledLinks()`, so the tab and the badges read the list again. A failed add keeps the entry, the text and the file, and „Erneut versuchen“ sends them again.

`RunRow` passes its entry only when it shows a link (`entry.url` is not empty).

### D7: Look and words

The change reuses elements that the app already has.

- **Button in `LinkRow`:** the `ClipboardPaste` button of `LockedRow` with the class `STACKED`, as the second button of the column. The disabled state uses `link.in_run` and the row's info icon. The icon's text becomes „Der laufende Lauf hat diesen Link noch vor sich. Danach kannst du ihn erneut versuchen, seinen Text einfügen, ihn entfernen oder von Hand erledigen.“.
- **Note in the form:** a box with `rounded-[10px] bg-muted px-3.5 py-3`, as the content guard's note in `IntakeResult`, above the field's label:
  - Open link: „Für den offenen Link „<Titel>““, the link as `OriginalLink`, then „Nach dem Speichern verschwindet er aus „Offene Links“, und die Anzeige bekommt diesen Link.“
  - Locked entry: „Für den Eintrag „<Titel>“ ohne Link“, then „Nach dem Speichern verschwindet er aus „Offene Links“.“
  - Below it the outline button „Zuordnung lösen“ (`size="sm"`).
  - A row without a title shows its link in place of the title.
- **Result in `IntakeResult`:**
  - `removed` and `linked`: „Die Anzeige hat den Link bekommen, und der Eintrag ist aus „Offene Links“ verschwunden.“
  - `removed` without `linked`: „Der Eintrag ist aus „Offene Links“ verschwunden.“
  - Not `removed`: „Der Eintrag steht noch unter „Offene Links“. Entferne ihn dort.“
  - Each with `OpenLinksAnchor`.
  - A duplicate by text with `linked` uses the sentence for an added link that a single link shows today, and the similarity meter, without `StoreAsOwn`.
- **Refused add:** 409 `link in run` shows „Ein Lauf ruft diesen Link gerade ab. Danach kannst du den Text hinzufügen.“. An unreadable list shows `UNREADABLE_LIST`.

## Risks / Trade-offs

- **A wrong match by similar text puts the link on the wrong posting, and the row is gone.** The result names the matched posting and shows the similarity. The app offers no undo, because „Als eigene Anzeige speichern“ fetches the page again, and the app could not read it before. Pasted text has the same limit today without a link.
- **The next availability check fetches a link that a run could not read.** The check leaves the availability unknown when the host refuses the request, and it skips hosts on the login-wall list.

## Migration Plan

The change needs no migration. A client that sends neither new field gets the behaviour of today.

## Open Questions

None.
