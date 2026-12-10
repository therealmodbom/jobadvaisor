# Proposal

## Why

The application status knows three values: open, „beworben“ and „erledigt“. A posting the user is preparing an application for stays open and is listed among the postings the user has not decided on yet. „erledigt“ covers a rejection as much as every other end, and „beworben“ does not show whether the employer has replied. The user can therefore not tell from the pool where each application stands.

The pool also offers no filter that lists every posting. To find a posting whose status the user does not remember, the user tries the filters one by one.

This change implements [#177 (Application status: in progress, waiting for a reply, rejected instead of a broad erledigt)](https://github.com/therealmodbom/jobadvaisor/issues/177) and [#171 (Pool: a filter "Alle" that shows every posting)](https://github.com/therealmodbom/jobadvaisor/issues/171).

## What Changes

- **Six application statuses.** The status menu offers, in this order: „offen“, „in Arbeit“, „wartet auf Antwort“, „im Auswahlverfahren“, „abgelehnt“, „erledigt“.
  - „in Arbeit“ is new: the user prepares an application.
  - „wartet auf Antwort“ is today's „beworben“ under a new name. The stored value stays `applied`.
  - „im Auswahlverfahren“ is new: the employer has invited the user, until an offer or a rejection, waiting between rounds included.
  - „abgelehnt“ is new: the application ended with a no, from the employer or from the user.
  - „erledigt“ stays for every other end.
- **Stored postings keep their status.** A posting stored as „erledigt“ stays „erledigt“, and the user sets another status by hand where it applies. No data migration.
- **Only a newer app reads the new statuses.** The posting format stays at schema version 2 and allows the new values. An app version older than this change cannot load a data repository that holds a posting with a new status or a recorded status change, or an import mapping with a new status: its loader rejects the whole repository. The new version therefore has to be deployed everywhere the data repository is read before the user changes any status.
- **One filter select.** The pool's filter buttons become one select „Filter“, first in the filter row. Its first option is „Alle“, followed by three groups: „Zum Entscheiden“ („Offen“, „Noch nicht bewertet“, „Bewertet“), „Bewerbung“ (one filter per status other than open) and „Weitere“ („Stelle geschlossen“, „Herkunft“). „Offen“ stays the default.
- **„Alle“.** The filter lists every posting, whatever its status, availability or origin. The text filter, the score range and the sort apply to it as to every filter.
- **Default view unchanged.** The default view and the agent's list of the best open postings keep listing only open postings. A posting set to „in Arbeit“ leaves the default view.
- **The availability check also checks postings „in Arbeit“.** „Stelle geschlossen“ lists closed postings with the status open or „in Arbeit“.
- **The list import maps to every status.** The mapping form offers each status next to „überspringen“.
- **Status changes are recorded.** Each change of a posting's status is added with its time to the posting's list of status changes, and earlier entries stay, so a later change can compute how long each step of an application took. Postings stored before this change have no entry for their current status, and a status set by an import carries the time of the import.

The design was approved in the design review on 2026-12-10: [Bewerbungsstatus: in Arbeit, wartet auf Antwort, abgelehnt (#177)](https://claude.ai/artifact/5BqB8G9JQ4gymH5qGCQP6w).

## Non-goals

- A view or statistics of the recorded status changes. A later issue builds them on the stored entries.
- Reminders for a pending reply.
- Counts per filter: [#122 (Pool: a count on every filter, and shown of total)](https://github.com/therealmodbom/jobadvaisor/issues/122).
- Several filters at once. The select allows one filter; buttons are only useful when several filters can be active at once.
- Search in the posting text. The text filter stays on title and company.
- The keyboard overview on a phone: [#88 (Pool: keyboard shortcut overview takes too much space, especially on a phone)](https://github.com/therealmodbom/jobadvaisor/issues/88).
- The list and posting in one view: [#198 (Redesign: read, rate and ask about postings in one view, like a mail program)](https://github.com/therealmodbom/jobadvaisor/issues/198).
- A status the agent sets. The agent still sets no status.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `posting-pool`: „Application status“ (six values), „Ranking by fit“ and „Filters“ (a filter per status, „Alle“), „What a check covers“ (also „in Arbeit“), „Unknown never reopens a closed posting“ and „Availability of a posting“ (scenario texts).
- `web-ui`: „Pool view“ and „Score range and sort controls“ (the filter select), „Filter Stelle geschlossen“, „Import view“ (a choice per status), „Posting no check can read, on its page“ (a hand setting of a posting „in Arbeit“ promises the next check), „Availability check button“ (counts postings „in Arbeit“), „Availability on the posting page“ (scenario text); adds „Filter select“ and „Application status menu“.
- `posting-intake`: „Import from a job list“ (the mapping names every status), „Closed page text stored as closed“ (scenario text).
- `data-repository`: adds „New statuses need the new app version“ (the schema version stays 2) and „Status changes stored with the posting“.
- `job-agent`: „Best-fitting open postings over the pool“ (statuses other than open only when asked), „No silent data changes“ (label in a scenario).

## Impact

- **Data repository:** a posting's `status` and the values of the import mapping in `policy-pack.json` allow `in_progress`, `interview` and `rejected`, and a posting gains the optional list of its status changes. The posting keeps schema version 2 and the policy pack version 1; `schemas/posting.schema.json` and `schemas/policy-pack.schema.json` are regenerated.
- **Backend:** `data/models.py` (one status type), `api/app.py` (`PATCH /postings/{id}` body, the statuses `GET /pool` serves), `intake/entries.py`, `availability.py`, `agent/__init__.py` (the tool description and the system prompt).
- **Frontend:** `api.ts`, `lib/german.ts`, `views/PoolView.tsx`, `views/PostingPage.tsx` (the note below the availability), `views/ImportView.tsx`, `components/check.tsx` (the „nothing to check“ text), `components/posting.tsx` (docstring).
- **Evals:** one agent eval case for a question about the postings „in Arbeit“, since the agent's tool description and system prompt change.
- **Docs:** README where it names the statuses or filters; `scripts/readme_images.py` picks the filter in the select; `AGENTS.md` „Current state“.
- **Tests:** backend tests for the model, the API, the import mapping, the check's batch and the agent tool; frontend tests for the status menu, the filter select, „Alle“ and the import form; the e2e walkthroughs that pick a pool filter.
