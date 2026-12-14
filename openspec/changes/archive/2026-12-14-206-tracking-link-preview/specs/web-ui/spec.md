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
Below the mailbox pick list, the view SHALL say that every mail of the pick list counts as handled once its entries are being added, that a mail from which nothing is added counts as handled at once, and that a link that a run could not read is kept under „Offene Links“ instead of bringing its mail back. The note SHALL say that locked entries without links are not kept there.

#### Scenario: Note below the pick list
- **WHEN** a check ends with a pick list
- **THEN** the note below it says that its mails count as handled once their entries are being added, and that a link that a run could not read is kept under „Offene Links“

#### Scenario: Locked entry in a finished pick list
- **WHEN** an entry has no link after a resolution failure
- **THEN** the note says the entry is not kept in „Offene Links“

## ADDED Requirements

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
