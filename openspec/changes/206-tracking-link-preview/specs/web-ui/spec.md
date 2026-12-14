## MODIFIED Requirements

### Requirement: Alert mail pick list
The view SHALL list titles and available cleaned links before the run. The view SHALL preselect new selectable postings except on login-walled hosts and mark those hosts. The view SHALL mark and lock stored postings with a link to the stored posting and ambiguous entries with the text option. The user SHALL be able to change the selection and add selected entries in one action.

#### Scenario: Mail with a stored posting
- **WHEN** a mail lists five postings and one of them is already stored
- **THEN** the view lists five entries, four of them selected, and the stored one is marked with a link to its posting

#### Scenario: Login-walled host
- **WHEN** one of the found postings is on a login-walled host
- **THEN** it is marked as such and is not selected until the user selects it

## ADDED Requirements

### Requirement: Tracking host editor
The add page SHALL let the user add and remove tracking hosts beside „Seiten mit Login-Pflicht“. The editor SHALL explain before saving that a preview can register clicks and SHALL display validation errors.

#### Scenario: Last host removed
- **WHEN** the user removes the last tracking host and saves
- **THEN** the next preview makes no tracking request and the editor stays empty after reload

### Requirement: Locked tracking entry
Both pick lists SHALL show a failed resolution with its title, „Kein Stellenlink“, the reason and „Text einfügen“. The view SHALL omit the address and exclude the entry from individual and bulk selection.

#### Scenario: No redirect
- **WHEN** the tracking service returns no redirect
- **THEN** the row says „Der Link leitet nicht weiter.“ and offers text entry only
