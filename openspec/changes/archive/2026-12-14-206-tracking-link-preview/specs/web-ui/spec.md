## MODIFIED Requirements

### Requirement: Alert mail pick list
The view SHALL list the postings found in the mail with their titles and available links before the run. New selectable ones SHALL be preselected. Ones already stored SHALL be marked, linked to the stored posting and not selectable. Ones on a login-walled host SHALL be marked and not preselected. Ones whose link does not tell them apart SHALL be marked and not selectable, with the text option. The user SHALL be able to change the selection and add the selected entries with one action.

#### Scenario: Mail with a stored posting
- **WHEN** a mail lists five postings and one of them is already stored
- **THEN** the view lists five entries, four of them selected, and the stored one is marked with a link to its posting

#### Scenario: Login-walled host
- **WHEN** one of the found postings is on a login-walled host
- **THEN** it is marked as such and is not selected until the user selects it

### Requirement: Note on handled mails below the pick list
Below the mailbox pick list, the view SHALL say that every mail of the pick list counts as handled once its entries are being added, that a mail from which nothing is added counts as handled at once, and that a link that a run could not read is kept under „Offene Links“ instead of bringing its mail back. The note SHALL say that locked entries without links stay there by their title, so the user can paste their text.

#### Scenario: Note below the pick list
- **WHEN** a check ends with a pick list
- **THEN** the note below it says that its mails count as handled once their entries are being added, and that a link that a run could not read is kept under „Offene Links“

#### Scenario: Locked entry in a finished pick list
- **WHEN** an entry has no link after a resolution failure
- **THEN** the note says the entry stays in „Offene Links“ by its title

### Requirement: Count of unsettled links
The source tab „Offene Links“ and the navigation item „Anzeige hinzufügen“ SHALL each show, as a badge, the number of unsettled links that need attention: every link of the list except those a computing run still has to fetch and the hand-settled ones, and every locked entry. At 0 there SHALL be no badge. The number SHALL be part of the accessible name of both. It SHALL be read when the app loads and when the tab is opened, and again when a run starts, each time it ends an entry, when it ends, after a link was removed, settled by hand or undone, and every few seconds while an alert run computes.

#### Scenario: Open links after a run
- **WHEN** a run has ended with 12 links unsettled and the list was empty before
- **THEN** the navigation item „Anzeige hinzufügen“ and the tab „Offene Links“ show a badge with 12, and a screen reader announces the number with each name

#### Scenario: Waiting links not counted
- **WHEN** a mailbox run over 100 links starts and the list was empty before
- **THEN** no badge shows, and each link that ends not read or not judgeable raises both badges by one

#### Scenario: No open link
- **WHEN** the list of unsettled links is empty
- **THEN** neither the navigation item nor the tab shows a badge

#### Scenario: Reload
- **WHEN** the user reloads the app with five links open
- **THEN** both badges show 5

#### Scenario: Run of another device ends
- **WHEN** the user opens „Offene Links“ while a run started on another device computes, and that run ends
- **THEN** within a few seconds the retry buttons and „Entfernen“ are enabled again and both badges count the links that need attention, without a reload

#### Scenario: Settled links not counted
- **WHEN** the list holds five links and the user settles two of them by hand
- **THEN** both badges show 3

#### Scenario: Locked entries counted
- **WHEN** the list holds one open link and two locked entries
- **THEN** both badges show 3

## ADDED Requirements

### Requirement: Locked entries in „Offene Links“
„Offene Links“ SHALL list the locked entries below the open links in a section „Ohne Link (n)“, newest first. Each row SHALL show „Kein Stellenlink“, the title, the German reason, „Postfach · offen seit <date>“, „Text einfügen“ and „Entfernen“. A row SHALL show no link and SHALL offer no retry, no hand outcome and no long-failing hint. The head's link count and „Alle erneut versuchen“ SHALL leave the locked entries out.

#### Scenario: Locked entry shown
- **WHEN** the list holds one open link and two locked entries
- **THEN** the section „Ohne Link (2)“ lists both without a link, and „Alle erneut versuchen (1)“ sends the open link only

### Requirement: Actions on a locked entry
„Text einfügen“ of a locked entry SHALL open the text source. „Entfernen“ SHALL remove the entry at once, announce it and move the focus to the next locked entry's „Entfernen“, else to the heading.

#### Scenario: Paste the text of a locked entry
- **WHEN** the user chooses „Text einfügen“ on a locked entry
- **THEN** the intake view shows the text source

#### Scenario: Remove a locked entry
- **WHEN** the user removes the first of two locked entries
- **THEN** the section counts one, the view announces the removal, and the focus is on the remaining entry's „Entfernen“

### Requirement: Tracking host editor
The add page SHALL let the user add and remove tracking hosts beside „Seiten mit Login-Pflicht“. The editor SHALL explain what a tracking host is and how a user recognises one in a mail. The editor SHALL explain before saving that a preview can register clicks and SHALL display validation errors.

#### Scenario: Last host removed
- **WHEN** the user removes the last tracking host and saves
- **THEN** the next preview makes no tracking request and the editor stays empty after reload

### Requirement: Locked tracking entry
Both pick lists SHALL show a failed resolution with its title, „Kein Stellenlink“, the reason and „Text einfügen“. The view SHALL omit the address and exclude the entry from individual and bulk selection.

#### Scenario: No redirect
- **WHEN** the tracking service returns no redirect
- **THEN** the row says „Der Link leitet nicht weiter.“ and offers text entry only

### Requirement: Refused tracking submission in a run
The run view SHALL show a refused direct tracking submission with its fixed failure reason and without a link.

#### Scenario: Direct tracking submission
- **WHEN** a client submits a new address on a listed tracking host to an alert run
- **THEN** the run row reports the failure and exposes no address
