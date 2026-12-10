## MODIFIED Requirements

### Requirement: Pool view
The UI SHALL show the pool ranked by fit, with the filter select and the text filter, each row showing title, company, score, the user's rating, application status and, where it applies, the exploration mark or the import origin. The user SHALL be able to rate a posting, change a rating and set the application status from the list. The view SHALL show the pass button, the correction counter, the share of corrections and the hint of the pool, and SHALL show a pass's progress. It SHALL name no run.

#### Scenario: Rate from the pool
- **WHEN** the user rates a posting in the list
- **THEN** the rating is stored and the posting shows as rated, with the counter updated

#### Scenario: Start a pass
- **WHEN** the user presses the main part of the pass button
- **THEN** the pass button turns into its cancel button, the pass's progress shows below it, and the new scores appear in the ranking when the pass ends

#### Scenario: Unscreened postings in a pass
- **WHEN** a pass pauses because it holds postings the content guard never checked
- **THEN** the view names those postings and offers to continue with them or abort the pass

#### Scenario: Change the hint settings
- **WHEN** the user opens „Einstellungen“ in the header, sets the threshold to 5 and saves
- **THEN** the hint appears from 5 corrections on

### Requirement: Score range and sort controls
The pool view SHALL show the filter select, the text filter, the score range and the sort choice in one row, in this order, stacked at a phone's width. All four SHALL be operable by keyboard alone and usable at a phone's width without scrolling sideways.

#### Scenario: Keyboard only
- **WHEN** the user sets the range and the sort using only the keyboard
- **THEN** the list follows each choice, and focus stays on the control that changed

#### Scenario: Phone width
- **WHEN** the pool view is shown 390 pixels wide
- **THEN** the filter, the range and the sort are fully visible and usable, and the page does not scroll sideways

### Requirement: Filter Stelle geschlossen
The pool view SHALL offer the state filter „Stelle geschlossen“, listing the closed postings with application status open or „in Arbeit“. The filters „Offen“, „Noch nicht bewertet“ and „Bewertet“ SHALL NOT list closed postings.

#### Scenario: Closed posting moves to its filter
- **WHEN** a check closes an unrated posting
- **THEN** „Noch nicht bewertet“ no longer lists it, and „Stelle geschlossen“ does

#### Scenario: Closed posting in progress
- **WHEN** a check closes a posting with the status „in Arbeit“
- **THEN** „Stelle geschlossen“ and „In Arbeit“ both list it, each row marked „Stelle geschlossen“

### Requirement: Import view
The UI SHALL offer the import as the source "Liste" of the view for adding postings, next to link, text and PDF, not as a separate entry of the main navigation, and SHALL keep a running import and its report when the user switches to another source or view. It SHALL let the user upload a job list file and SHALL then show the entry tables found and the import mapping as a form: the status column, a choice of each application status („offen“, „in Arbeit“, „wartet auf Antwort“, „im Auswahlverfahren“, „abgelehnt“, „erledigt“) or "überspringen" for each of its values, and an optional assessment column, prefilled from the stored mapping. The form SHALL mark each table that lacks the chosen status column as not imported, SHALL mark each status value the stored mapping does not name as new, and SHALL warn when no status column is chosen although the stored mapping names one, since every table with links is then imported with every entry open. Confirming the form stores the mapping and starts the import. The UI SHALL show the import's progress while it runs and, when it ends, the report: the counts (imported, duplicate, skipped by status, skipped as link gone, failed), every entry not imported with its row text, link and reason, each table left out for lacking the status column with its number of entries, and each already stored posting whose application status differs from the list's, with its title, company and both statuses, letting the user take the list's status or keep the app's. The import SHALL NOT be started or inspected by any means other than the UI.

#### Scenario: Upload a list
- **WHEN** the user uploads a list with 20 entries and confirms the mapping
- **THEN** the view shows progress, and at the end the counts per outcome, which add up to 20, and lists the entries that were not imported

#### Scenario: Mapping remembered
- **WHEN** the user uploads a list again after an earlier import
- **THEN** the form shows the mapping stored by the earlier import

#### Scenario: New status value
- **WHEN** the list holds a status value the stored mapping does not name
- **THEN** the form marks that value as new, with "offen" chosen until the user picks another

#### Scenario: Map to a new status
- **WHEN** the list holds the status value "Zweites Gespräch" and the user maps it to „im Auswahlverfahren“
- **THEN** the mapping stores that choice, and an imported entry with that value gets the status „im Auswahlverfahren“

#### Scenario: Table without the status column
- **WHEN** one table of the list lacks the chosen status column
- **THEN** the form marks it as not imported, and the report names it with its number of entries

#### Scenario: Upload again after an interruption
- **WHEN** the application restarted during an import and the user uploads the same file again
- **THEN** entries already stored count as duplicates and the rest is imported

#### Scenario: Status differs from the list
- **WHEN** the list gives „wartet auf Antwort“ for a stored posting whose status in the app is open
- **THEN** the report lists that posting with "App: offen · Liste: wartet auf Antwort", and taking the list's status stores „wartet auf Antwort“ while keeping the app's changes nothing

### Requirement: Posting no check can read, on its page
A posting no check can read is never checked: one added as pasted text or a PDF, and one whose links are all login-walled or not on a public host. The note below its availability on the posting page SHALL say so and SHALL NOT promise a next check, also after a hand setting. A check covers only postings with application status open or „in Arbeit“, so for a posting with any other application status the note of a hand setting SHALL NOT promise a next check either.

#### Scenario: Posting without a link
- **WHEN** the user opens a posting added as pasted text and sets it to closed
- **THEN** the note says it was set by hand and promises no check

#### Scenario: Only a login-walled link
- **WHEN** the user opens a posting whose only link is on a login-walled host
- **THEN** the note says no link can be checked

#### Scenario: Applied posting set by hand
- **WHEN** the user sets a posting with application status „wartet auf Antwort“ to closed
- **THEN** the note says it was set by hand and promises no check

#### Scenario: Posting in progress set by hand
- **WHEN** the user sets a posting with application status „in Arbeit“ and a checkable link to closed
- **THEN** the note says it was set by hand and that the next check replaces it

### Requirement: Availability check button
The pool view SHALL offer „Verfügbarkeit prüfen“ beside the pass button, naming how many postings the check will cover. When it covers none, the button SHALL be disabled, with a visible, focusable info icon that says why.

#### Scenario: Nothing to check
- **WHEN** no posting with application status open or „in Arbeit“ has a link the check can fetch
- **THEN** the button is disabled, and its info icon says there is nothing to check

#### Scenario: Only a posting in progress to check
- **WHEN** the only posting with a link the check can fetch has the application status „in Arbeit“
- **THEN** the button reads „Verfügbarkeit prüfen (1)“ and is enabled

### Requirement: Availability on the posting page
The posting page SHALL show the posting's availability under the title, beside „Bearbeiten“ and the application status, as a field the user can set to closed or to available. Below it the page SHALL say when the availability was set and whether a check or the user set it, or that it was never checked. For a hand setting, the note SHALL say that the next check replaces it.

#### Scenario: Close by hand
- **WHEN** the user sets an open posting to closed on its page
- **THEN** the page shows it as closed, set by hand, and the pool lists it under „Stelle geschlossen“ and no longer under „Offen“

#### Scenario: Reopen by hand
- **WHEN** the user sets a closed posting to available on its page
- **THEN** the page shows it as available, set by hand, with the note that the next check replaces it

## ADDED Requirements

### Requirement: Filter select
The pool view SHALL offer its state filters as one select labelled „Filter“, first in the filter row. The select SHALL list „Alle“ first, then three groups: „Zum Entscheiden“ („Offen“, „Noch nicht bewertet“, „Bewertet“), „Bewerbung“ („In Arbeit“, „Wartet auf Antwort“, „Im Auswahlverfahren“, „Abgelehnt“, „Erledigt“) and „Weitere“ („Stelle geschlossen“, „Herkunft“). Exactly one filter SHALL be active, „Offen“ when the view opens and after „Filter zurücksetzen“.

#### Scenario: Pick a filter by keyboard
- **WHEN** the user tabs to „Filter“ and chooses „Abgelehnt“ with the arrow keys
- **THEN** the list shows only postings with the status „abgelehnt“, and focus stays on the select

#### Scenario: All postings
- **WHEN** the user chooses „Alle“ and types a company name into the text filter
- **THEN** the list shows every posting of that company, whatever its status, availability or origin

#### Scenario: Default filter
- **WHEN** the user opens the pool view
- **THEN** „Filter“ reads „Offen“

#### Scenario: Shortcuts stay off in the select
- **WHEN** „Filter“ has focus and the user presses a rating key, j, k or Enter
- **THEN** no rating is stored and the selected posting stays as it was

### Requirement: Application status menu
The application status SHALL be a select on each pool row and on the posting page, offering in this order: „offen“, „in Arbeit“, „wartet auf Antwort“, „im Auswahlverfahren“, „abgelehnt“, „erledigt“. A change of the status SHALL be stored at once, and a row whose new status no longer fits the active filter SHALL leave the list as „Changed postings keep their place“ states.

#### Scenario: Set in progress from the pool
- **WHEN** the filter is „Offen“ and the user sets a row to „in Arbeit“
- **THEN** the status is stored, the row leaves the list, and „In Arbeit“ lists it

#### Scenario: Posting page shows the new status
- **WHEN** the user opens the page of a posting with the status „im Auswahlverfahren“
- **THEN** the field „Bewerbungsstatus“ reads „im Auswahlverfahren“
