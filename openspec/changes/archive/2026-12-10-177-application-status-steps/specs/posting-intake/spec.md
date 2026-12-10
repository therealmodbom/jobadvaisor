## MODIFIED Requirements

### Requirement: Import from a job list
The system SHALL import postings, on request, from a job list the user keeps elsewhere. The user uploads the list, a Markdown file, in the web UI; no terminal command or script is needed, and the upload is not stored. The system SHALL know no particular list layout: every table in the file that has a column of http(s) links is an entry table, one entry per row, and all other text and tables are ignored. Before an import starts, the user confirms an import mapping: which column holds an entry's status, which application status (open, "in Arbeit", "wartet auf Antwort", "im Auswahlverfahren", "abgelehnt" or "erledigt") or "überspringen" each of that column's values means, and, optionally, which column holds the user's own assessment of the entry. The mapping SHALL be stored in the data repository and offered prefilled for the next import. Every entry's table (the heading above it), assessment and status SHALL be stored with the posting as an origin mark, and SHALL NOT count as a rating, as a label or as a training example. The application status SHALL be derived from the entry's status through the mapping, not from its table; a value the mapping does not name gives open. Each entry's URL SHALL go through the normal intake, so duplicates, field filling and the content guard apply. A link added to a posting for a duplicate by text SHALL NOT count as one of its links for the origin mark and the status discrepancy.

#### Scenario: Mapping proposed
- **WHEN** the user uploads a list
- **THEN** the system names the entry tables it found, their columns and the distinct values of the status column, with the stored mapping filled in where it applies

#### Scenario: Origin mark kept
- **WHEN** an entry under the heading "Abgeschlossen" with the status "Absage", which the mapping gives as "abgelehnt", is imported
- **THEN** the stored posting carries the table, the assessment and the status as its origin mark, has the application status "abgelehnt" and has no label

#### Scenario: Value mapped to a new status
- **WHEN** an entry with the status "Unterlagen in Vorbereitung", which the mapping gives as "in Arbeit", is imported
- **THEN** the stored posting has the application status "in Arbeit"

#### Scenario: Stored mapping without the new statuses
- **WHEN** the data repository holds a mapping stored before this change, with values mapped to "beworben" and "erledigt"
- **THEN** the mapping loads unchanged, and those values give "wartet auf Antwort" and "erledigt"

#### Scenario: Value without mapping
- **WHEN** an entry has a status the mapping does not name
- **THEN** its application status is open

#### Scenario: Duplicate
- **WHEN** an entry's URL matches a stored posting
- **THEN** the existing posting gains the origin mark, no second posting is stored, and its application status stays as it is

#### Scenario: Posting found through another link
- **WHEN** the intake leads an entry to a stored posting that already has an origin mark, not by the same posting text, and the entry's listed link is not one of the links that posting was stored with (for example the intake found another page for a link it could not read, or the listed link was added to it for a similar text)
- **THEN** the posting keeps its origin mark, and the import names no status discrepancy for it

#### Scenario: Added link imported again
- **WHEN** an entry's link was added to a stored posting with an origin mark for the same or a similar text, and the same list is imported again
- **THEN** the posting keeps its origin mark, and the import names no status discrepancy for it, since it now finds the entry by a link the posting was not stored with

#### Scenario: Status differs from the list
- **WHEN** an entry matches a stored posting by its listed link or by the same posting text (a merely similar text is no match here, since it may be another posting), the entry has a status, and that status gives an application status other than the posting's
- **THEN** the posting keeps its application status, and the import names it as a status discrepancy with both statuses, so the user decides which one applies

#### Scenario: Other content ignored
- **WHEN** the file holds text, or tables without a link column, such as notes or a log
- **THEN** the import reads no entries from them

### Requirement: Closed page text stored as closed
When the page of a submitted link holds the posting text and a closed rule's page text marker matches it, intake SHALL store the posting with the availability closed, set by a check at the time of intake.

#### Scenario: Posting already filled
- **WHEN** the user submits a link whose page holds the posting text and a phrase a closed rule's page text marker names for that host
- **THEN** the posting is stored, closed, and the pool lists it under „Stelle geschlossen“ and not under „Offen“
