## MODIFIED Requirements

### Requirement: Alert mail pick list
The view SHALL list the postings found in the mail with their titles and available links before the run. New selectable ones SHALL be preselected. Ones already stored SHALL be marked, linked to the stored posting and not selectable. Ones on a login-walled host SHALL be marked and not preselected, unless the app holds a login address for them. Ones whose link does not tell them apart SHALL be marked and not selectable, with the text option. The user SHALL be able to change the selection and add the selected entries with one action.

#### Scenario: Mail with a stored posting
- **WHEN** a mail lists five postings and one of them is already stored
- **THEN** the view lists five entries, four of them selected, and the stored one is marked with a link to its posting

#### Scenario: Login-walled host
- **WHEN** one of the found postings is on a login-walled host and the app holds no login address for it
- **THEN** it is marked as such and is not selected until the user selects it

#### Scenario: Login-walled host with a login address
- **WHEN** one of the found postings is on a login-walled host and the app holds a login address for it
- **THEN** it shows without the login-wall mark and is selected

### Requirement: Attempt reasons in German
Wherever the view lists attempts (a single link, several links, an alert run), each attempt's step and reason SHALL be German. An HTTP status SHALL show as „HTTP“ with its code. A reason the view does not know SHALL show as it came, never be left out.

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
