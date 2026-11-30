# Proposal

## Why

A posting is often listed in more than one place: on a job board and on the employer's own applicant-tracking page. When the user adds the second link for a posting that is already stored, intake finds the stored posting by its text, answers „Schon gespeichert“ and drops the new link ([#189 (Intake: a link added for a stored posting is dropped, so a closed posting stays closed)](https://github.com/therealmodbom/jobadvaisor/issues/189)). Once the first page closes, the availability check closes the posting and every later check closes it again, although the role is still open at the second link. The rule „one live link keeps a posting available“ already exists in the check; it never sees the second link.

## What Changes

- **A link that duplicates a stored posting by text is added to it.** On every intake path that reads a link (a single link, several links, an alert run entry, a list import), a page whose text equals or resembles a stored posting adds the link, and any other address the text came from, to that posting's links instead of dropping it. A link the posting already has changes nothing, as today. The posting records which of its links were added this way, apart from the links it was stored with.
- **Side effect: the stored posting turns available.** The page was just read live, so the posting is stored as available, set by a check at that time, like the next check would. This replaces a closed state and a hand setting alike. A page that shows a closed notice beside its text adds its link but leaves the availability as it is, so one closed page among several never closes a posting.
- **The similarity is reported.** A duplicate by text carries how alike the two texts are, in percent: 100 for the same text, otherwise the share of the shorter text found in the other (80 to 99). The single-add result and the alert run row show it as a meter from 80 % (orange) to 100 % (green), with the number beside it, the ends labelled and a hint why the scale starts at 80.
- **„Als eigene Anzeige speichern“ moves the link.** It replaces „Trotzdem als neue Anzeige speichern“ in the alert run row and is new in the single-add result (`POST /postings` takes a `force` field for a link). After a confirmation, the page is fetched again and stored as a new posting, and its links leave the posting they were added to. Side effects, each named in the confirmation: the second fetch, and the old posting losing the link; its availability stays until the next check. It is refused, as today, only for a link the stored posting was stored with.
- **Texts.** The alert run row and the single-add result say that the link was added to the stored posting; the single-add result also says when the add turned the posting available again. A row of several links reads „Schon gespeichert, Link übernommen“ when its link was added. The approved design is the canvas [Duplikat: Link übernehmen und Ähnlichkeit (#189)](https://claude.ai/artifact/TXLKHv2DK9RxfSBaYW5Byt), version „Skala 80–100 % beschriftet“.

## Non-goals

- Looking for other links of a posting on its own ([#3 (Find login-walled postings on applicant-tracking boards)](https://github.com/therealmodbom/jobadvaisor/issues/3)): only links the user adds count.
- Listing all of a posting's links on the posting page: it keeps showing the first one. So the undo is offered only in the alert run row and the single-add result that added the link, not later, not in the row of several links and not in the import report.
- Showing the similarity in the list of several links, in the list import report or for a pasted text or PDF duplicate: they keep their outcome words; the import counts the entry under „Schon vorhanden“ as today.
- Adding a link from pasted text or a PDF: they carry none.
- Dark-mode colours of the meter: it uses the same two colours in both themes.
- Changing the duplicate thresholds or the comparison itself.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `posting-intake`:
  - Modifies „A text duplicate stored anyway on request“ (the link moves; also from a single add) and „Import from a job list“ (an added link is not the entry's listed link for the origin mark and status discrepancy).
  - Adds „A link for a stored posting is added to it“, „A stored posting read live through an added link is available“ and „Similarity of a text duplicate“.
- `data-repository`: adds „Added links stored with the posting“.
- `posting-pool`: modifies „A hand setting lasts until the next check“ (an intake that adds a live link replaces it too).
- `web-ui`:
  - Modifies „Alert mail duplicate by text“ (texts, meter, button and confirmation) and „Several links at once“ (the added link named).
  - Adds „Text similarity meter“, „Link added after a single add“ and „Confirmation before a link is stored as its own posting“.

## Impact

- **Data repository:** posting files gain an optional field for the added links; `schemas/posting.schema.json` is regenerated. No schema version change; every existing posting file stays valid.
- **Backend:**
  - `intake/duplicates.py`: `duplicate_of` also returns the similarity.
  - `intake/postings.py`: `add_submission` adds the link to the duplicate, with the availability, in one `update_posting` under `write_gate`, and the forced add moves it; on a forced add, `add_from_url` no longer stops at a link that was only added.
  - `intake/imports.py`: the listed-link test reads only the links a posting was stored with.
  - `intake/alert_runs.py` and `api/app.py`: the similarity in the run entry and in the single-add answer, `reopened` in the single-add answer, `duplicate_by` in the batch results; `force` on `POST /postings`.
- **Frontend:** a meter component, `components/alert-run.tsx` (duplicate row), `views/IntakeView.tsx` (single-add result, row of several links), `api.ts`.
- **Docs:** ADR 0021 (links added for a text duplicate, recorded apart), `AGENTS.md` (Current state).
- **Tests:** backend regression tests for the add, the availability, the move, the import and the similarity; frontend tests for the meter and texts; the e2e walkthroughs that store a text duplicate anyway. No eval: no model input changes.
