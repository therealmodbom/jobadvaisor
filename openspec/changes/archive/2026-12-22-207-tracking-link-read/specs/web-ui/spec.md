## MODIFIED Requirements

### Requirement: Alert mail pick list
The view SHALL list the postings found in the mail with their titles and available links before the run. The view SHALL preselect new selectable ones. The view SHALL mark ones already stored, link them to the stored posting and make them not selectable. The view SHALL mark ones on a login-walled host and SHALL not preselect them, unless the app holds a login address for them. The view SHALL mark ones whose link does not tell them apart, make them not selectable and offer the text option. The user SHALL be able to change the selection and add the selected entries with one action.

#### Scenario: Mail with a stored posting
- **WHEN** a mail lists five postings and one of them is already stored
- **THEN** the view lists five entries, four of them selected, and the stored one is marked with a link to its posting

#### Scenario: Login-walled host
- **WHEN** one of the found postings is on a login-walled host and the app holds no login address for it
- **THEN** it is marked as such and is not selected until the user selects it

#### Scenario: Login-walled host with a login address
- **WHEN** one of the found postings is on a login-walled host and the app holds a login address for it
- **THEN** the view shows it without the login-wall mark and selects it

### Requirement: Attempt reasons in German
The view SHALL show each attempt's step and reason in German wherever it lists attempts (a single link, several links, an alert run). The view SHALL show an HTTP status as „HTTP“ with its code. The view SHALL show a reason that it does not know as it came and SHALL never leave it out.

#### Scenario: No posting text
- **WHEN** an attempt reports that the page held no posting text
- **THEN** its line reads „fehlgeschlagen (kein Anzeigentext gefunden)“

#### Scenario: Rate-limited
- **WHEN** an attempt reports HTTP 429
- **THEN** its line reads „fehlgeschlagen (HTTP 429)“

#### Scenario: Unknown reason
- **WHEN** an attempt reports a reason the view does not know
- **THEN** its line shows that reason as it came

#### Scenario: Read through a login address ended elsewhere
- **WHEN** an attempt reports that the read through a login address ended on another address than the entry's link
- **THEN** its line names the step „Abruf über den Login-Link der Mail“ and reads „fehlgeschlagen (Login-Link führte nicht zur Anzeige)“

### Requirement: Tracking host editor
The add page SHALL let the user add and remove tracking hosts beside „Seiten mit Login-Pflicht“. The editor SHALL explain what a tracking host is and how a user recognises one in a mail. The editor SHALL explain before saving that a preview can register clicks, and that a run then reads the posting through the address that the link redirects to, which the posting's site registers as a click and a login on the user's account. The editor SHALL display validation errors.

#### Scenario: Last host removed
- **WHEN** the user removes the last tracking host and saves
- **THEN** the next preview makes no tracking request and the editor stays empty after reload

#### Scenario: Login read named before saving
- **WHEN** the user opens the tracking host editor
- **THEN** the editor says that a run reads the posting through the redirect address, and that the site registers a click and a login on the user's account
