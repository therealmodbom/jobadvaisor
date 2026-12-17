# Design

## Context

`POST /postings` (`add_posting` in `backend/jobadvaisor/api/app.py`) takes exactly one of `text`, `url` or `file`. It passes text and PDFs to `add_submission` (`intake/postings.py`) with an empty `Submission.urls`.

`AlertRuns` (`intake/alert_runs.py`) owns the list of unsettled links. `remove(url)` drops a row and `remove_locked(title)` drops a locked entry. `remove` raises `LinkInRunError` for a link that the computing run still has to fetch.

`IntakeView` in the frontend holds the chosen source. `UnsettledLinksView`, `AlertMailView` and `MailboxView` call `onText()` and `onPdf()` without an argument, so the source switch loses the entry. The text and the file stay in their fields after an add.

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
2. It reads the policy pack for an open link (D4) and the list of unsettled links. An unreadable file answers 503 `policy pack unreadable` or `unsettled links unreadable`.
3. It answers 409 `link in run` when the computing run still has to fetch the link.
4. It stores the posting or finds the duplicate (`add_submission`, or case 1 of D4).
5. It removes the row or the locked entry.

Steps 1 to 3 store nothing and call no model. The route treats a missing entry (`KeyError`) in step 5 as removed. It does not fail the request on `LinkInRunError` or `DataRepositoryError` in step 5: it logs the error's type and answers `removed: false`. The posting is stored at that point, and an error answer would tell the user the opposite.

A run can start with the same link between step 3 and step 5. The outcome depends on when the run ends the link:

| The run | Step 5 | The row afterwards |
|---|---|---|
| ended the link before step 5 | removes a row that is left (`unread`, `unclear`) and answers `removed: true` | gone |
| reaches the link after step 4 | `LinkInRunError`, answers `removed: false` | The run finds the link on the stored posting (`duplicate_of` in `add_from_url`), fetches nothing and drops the row. |
| checked for duplicates before step 4, and its fetch yields the posting or a closed page after step 5 | `LinkInRunError`, answers `removed: false` | The run drops the row. `_recheck` finds the stored posting by its link, so no second posting is stored. |
| checked for duplicates before step 4, and its fetch fails after step 5 | `LinkInRunError`, answers `removed: false` | The row stays as a failed try. The answer told the user so. The next retry finds the link on the stored posting, fetches nothing and drops the row. |

A run never requests a link on a tracking host and records a failed try without a duplicate check (`add_entry`). The row of such a link therefore stays until the user removes it, also when a stored posting holds the link.

Rejected: step 5 removes the row although the run holds the link. `_settled` writes a missing row again when the link fails, so the row would come back after the app reported it as gone.

The route must not hold `AlertRuns`' lock or `write_gate` across step 4, because that step can call a model.

Step 3 needs a read-only check. `AlertRuns` gets a method for it that shares the condition of `remove` and `settle` (state `waiting` and the link's key in `_holding`), so the three cannot differ.

### D3: The link goes through `Submission.urls`

The route sets `Submission.urls` to `[clean_link(open_link)]`. `add_submission` then does the rest:

- A new posting is stored with the link in `urls`. It is a link the posting was stored with (`stored_with`), not an added one.
- A duplicate by text gets the link in `urls` and `added_urls`.
- A stored posting that holds the link already is a duplicate by `url` and stays as it is, whatever the added text says.

One line has to change. `_recheck` sets the availability to available for every submission with links that is not `closed`. It has to do so only for `source_type` `url`, because the app read no page for a text or a PDF. `reopened` stays false in that case. `_prepare` distinguishes the source type already. The docstrings of `Submission` and `add_submission` say so.

The company lookup (`look_up`) stays in `add_from_url` and does not run for a text or a PDF.

### D4: Tracking hosts

A row can hold a link on a host that the user listed as a tracking host later. The availability check does not exclude tracking hosts, so it would request a stored tracking link. The route therefore handles a link on a listed host (`tracking_entry(...).tracking`, for the submitted or the cleaned link) in this order, and still removes the row:

1. A stored posting already holds the link, for example since a time before the user listed the host. The route answers that posting as a duplicate by `url` (`duplicate_of` with the link, then `read_posting`, as `add_from_url` does) and does not call `add_submission`. It changes nothing on the posting. Without this step, a different text would be stored as a second posting.
2. No stored posting holds the link. The route calls `add_submission` with empty `Submission.urls`. It answers `linked: false`, and the result shows the link and the reason (D7), because the row was the only place that showed it.

The route answers 503 `policy pack unreadable` for a policy pack that it cannot read, before it stores anything, as `run_entries` does.

### D5: Answer

`stored_answer` gets the field `entry`. It is `null` for an add without a named entry, and otherwise `{"removed": bool, "linked": bool}`:

- `removed`: the list no longer holds the entry.
- `linked`: the answered posting holds the open link (compared by `normalize_url`). It is true for a duplicate by `url`, also for a link on a tracking host. It is false for an open link only in case 2 of D4, and it is always false for a locked entry.

### D6: The form holds the entry

`IntakeView` holds the named entry in its state: `{ url, title }` for an open link, `{ title }` for a locked entry, or `null`. `onText` and `onPdf` of `UnsettledLinksView`, `AlertMailView`, `MailboxView` and `AlertRunView` take an optional entry and pass it on. `PickRow`, `FailedLink` and `BatchResults` pass none.

- **Opening the form with an entry** clears the text and the file, and moves the focus to the text field or the file field. The text of the first entry would otherwise still be in the field when the user opens the second one. An add would then put the second link on the first posting and remove the second row.
- **Switching between „Text einfügen“ and „PDF“** by the source buttons keeps the entry. Every other source clears it.
- **A successful add** clears the entry in the form, hands it to the result (D7) and calls `notifyUnsettledLinks()`, so the tab and the badges read the list again. A failed add keeps the entry, the text and the file, and „Erneut versuchen“ sends them again.

`RunRow` passes its entry only when it shows a link (`entry.url` is not empty).

### D7: Look and words

The change reuses elements that the app already has.

- **Button in `LinkRow`:** the `ClipboardPaste` button of `LockedRow` with the class `STACKED`, as the second button of the column. The disabled state uses `link.in_run` and the row's info icon. The icon's text becomes „Der laufende Lauf hat diesen Link noch vor sich. Danach kannst du ihn erneut versuchen, seinen Text einfügen, ihn entfernen oder von Hand erledigen.“.
- **Note in the form:** a box with `rounded-[10px] bg-muted px-3.5 py-3`, as the content guard's note in `IntakeResult`, above the field's label:
  - Open link: „Für den offenen Link „<Titel>““, the link as `OriginalLink`, then „Nach dem Speichern verschwindet er aus „Offene Links“. Die Anzeige bekommt diesen Link, außer er liegt auf einem Tracking-Host.“
  - Locked entry: „Für den Eintrag „<Titel>“ ohne Link“, then „Nach dem Speichern verschwindet er aus „Offene Links“.“
  - Below it the outline button „Zuordnung lösen“ (`size="sm"`).
  - A row without a title shows its link in place of the title.
- **Result in `IntakeResult`:** one sentence about the link and one about the entry, then `OpenLinksAnchor`.
  - Link, only for an open link:
    - `linked`, and `duplicate_by` is `url`: „Die Anzeige hat diesen Link schon.“
    - `linked` otherwise: „Die Anzeige hat den Link bekommen.“
    - Not `linked`: „Die Anzeige hat den Link nicht bekommen, weil er auf einem Tracking-Host liegt.“, then the link as `OriginalLink`.
  - Entry:
    - `removed`: „Der Eintrag ist aus „Offene Links“ verschwunden.“
    - Not `removed`: „Der Eintrag steht noch unter „Offene Links“. Entferne ihn dort.“
  - A duplicate by text with `linked` shows the sentence for an added link that a single link shows today in place of the link sentence, and the similarity meter, without `StoreAsOwn`. Every other duplicate keeps the sentence that a pasted duplicate shows today, without the meter.
- **Refused add:** 409 `link in run` shows „Ein Lauf ruft diesen Link gerade ab. Danach kannst du den Text hinzufügen.“. An unreadable list shows `UNREADABLE_LIST`. 503 `policy pack unreadable` shows „Die Regeln (policy-pack.json) sind nicht lesbar. Es wurde nichts hinzugefügt.“.

## Risks / Trade-offs

- **A wrong match by similar text puts the link on the wrong posting, and the row is gone.** The result names the matched posting and shows the similarity when the posting got the link. The app offers no undo, because „Als eigene Anzeige speichern“ fetches the page again, and the app could not read it before. A pasted text without an open link has the same limit today.
- **The next availability check fetches a link that a run could not read.** The check leaves the availability unknown when the host refuses the request, and it skips hosts on the login-wall list.

## Migration Plan

The change needs no migration. A client that sends neither new field gets the behaviour of today.

## Open Questions

None.
