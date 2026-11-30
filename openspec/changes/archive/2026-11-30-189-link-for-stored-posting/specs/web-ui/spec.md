# Spec Delta

## ADDED Requirements

### Requirement: Text similarity meter
Where a link was added to a stored posting for a duplicate by text, in an alert run row and in a single-add result, the UI SHALL show a meter labelled „Textähnlichkeit“ on a scale from 80 to 100 %, with both ends labelled, a bar running from orange at 80 to green at 100, a marker at the value, the value as a number beside it, and the hint „Ab 80 % gilt ein Text als ähnlich, 100 % ist derselbe Text.“ Screen readers SHALL hear the label and the value; colour SHALL never be the only cue.

#### Scenario: Similar text
- **WHEN** an alert run reports an entry as a duplicate by text with the similarity 87
- **THEN** its row shows the meter with the marker at 35 % of the bar's width and „87 %“ beside it

#### Scenario: Pasted text duplicate
- **WHEN** a single add of pasted text ends as a duplicate by text
- **THEN** the result shows no meter

#### Scenario: Same text
- **WHEN** a single add reports a duplicate by text with the similarity 100
- **THEN** the result shows the meter with the marker at the green end and „100 %“ beside it

### Requirement: Link added after a single add
When a single add of a link ends as a duplicate by text, the result SHALL say that the link is new, that the text equals or resembles the stored posting, and that the link was added to it, and, when the add turned that posting available, that it is marked available again. It SHALL show the similarity meter and offer „Als eigene Anzeige speichern“, which asks for confirmation before it stores anything, then shows the outcome of that add.

#### Scenario: Link added
- **WHEN** a single add of a link ends as a duplicate by similar text
- **THEN** the result says the link was added to the stored posting, shows the meter and offers „Als eigene Anzeige speichern“

#### Scenario: Confirmed
- **WHEN** the user chooses „Als eigene Anzeige speichern“ and confirms
- **THEN** the link is stored as a new posting, and the result shows that posting as added

#### Scenario: Not confirmed
- **WHEN** the user chooses „Als eigene Anzeige speichern“ and cancels the confirmation
- **THEN** nothing is stored, and the result still shows the duplicate

#### Scenario: Page not read again
- **WHEN** the user confirms „Als eigene Anzeige speichern“ and no attempt reads the page
- **THEN** the view lists the attempts, says that the link stays with the stored posting, and offers to try the link again but no text or PDF option

#### Scenario: Duplicate by link
- **WHEN** a single add ends as a duplicate by link
- **THEN** the result shows no meter and offers no way to store the link again

### Requirement: Confirmation before a link is stored as its own posting
„Als eigene Anzeige speichern“, in an alert run row and in a single-add result, SHALL ask before it stores anything, with the question „Als eigene Anzeige speichern?“, the explanation „Der Link wird von „<Titel>“ bei <Firma> gelöst und als eigene Anzeige gespeichert. Die Seite wird dafür noch einmal abgerufen.“ and the buttons „Ja, als eigene Anzeige speichern“ and „Abbrechen“.

#### Scenario: Question names the stored posting
- **WHEN** the user chooses „Als eigene Anzeige speichern“ for a link added to the stored posting „Data Engineer“ at „Beispiel GmbH“
- **THEN** the question explains that the link is detached from „Data Engineer“ at Beispiel GmbH, stored as its own posting, and that the page is fetched again

## MODIFIED Requirements

### Requirement: Alert mail duplicate by text
An entry the run reports as a duplicate by link SHALL show the stored posting with a link to it, and offer no way to store it again. An entry reported as a duplicate by text SHALL say that its link is new, that its text equals or resembles the stored posting, linked by its name, and that the link was added to that posting, SHALL show the similarity meter, and SHALL offer „Als eigene Anzeige speichern“, which asks for confirmation before it stores anything.

#### Scenario: Duplicate by text
- **WHEN** the run reports an entry as a duplicate by text
- **THEN** the row says that the link was added to the matching stored posting, links that posting, shows the meter and offers „Als eigene Anzeige speichern“

#### Scenario: Confirmed
- **WHEN** the user chooses „Als eigene Anzeige speichern“ and confirms
- **THEN** the entry is added as a new posting, the link leaves the posting it was added to, and its row shows it as stored

#### Scenario: Not confirmed
- **WHEN** the user chooses „Als eigene Anzeige speichern“ and cancels the confirmation
- **THEN** nothing is stored, and the row still shows the duplicate

#### Scenario: Page not read again
- **WHEN** the user confirms „Als eigene Anzeige speichern“ and no attempt reads the page
- **THEN** the row shows it as not read, says that the link stays with the stored posting, and offers no text or PDF option

#### Scenario: Duplicate by link
- **WHEN** the run reports an entry as a duplicate by link
- **THEN** the row shows the stored posting with a link and offers no way to store it again

### Requirement: Several links at once
The intake view SHALL accept several URLs at once, one per line, and SHALL show the outcome of each: stored, duplicate of a stored posting, closed with its attempts, or failed with its attempts. A duplicate by text SHALL read „Schon gespeichert, Link übernommen“, since its link was added to the stored posting. A failed or closed URL SHALL NOT stop the others.

#### Scenario: Three links
- **WHEN** the user submits three URLs and the second cannot be read
- **THEN** the first and third are stored, and the view lists the second with its attempts and the text and PDF options

#### Scenario: A closed link among several
- **WHEN** the user submits two URLs and the first ends closed
- **THEN** the view lists the first as „Stelle geschlossen“ with its attempts, and the second with its own outcome

#### Scenario: A link added among several
- **WHEN** the user submits two URLs and the page of the first holds a text similar to a stored posting
- **THEN** the view lists the first as „Schon gespeichert, Link übernommen“ with a link to that posting, and the second with its own outcome
