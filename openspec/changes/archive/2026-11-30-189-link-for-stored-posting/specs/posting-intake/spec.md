# Spec Delta

## ADDED Requirements

### Requirement: A link for a stored posting is added to it
When intake of a link reads a page whose posting text duplicates a stored posting by the same or a similar text, it SHALL add the link, and any other address the text came from, to that posting's links instead of storing a new posting. This SHALL hold for a single link, several links, an alert mail entry and a list import. The posting SHALL record these links as added, apart from the links it was stored with. A link the posting already has SHALL change nothing.

#### Scenario: Second link for a stored posting
- **WHEN** a posting is stored from a job board link, and the user adds the employer's link, whose page holds a similar text
- **THEN** no new posting is stored, and the stored posting holds both links, the employer's as added

#### Scenario: Link already stored
- **WHEN** the user adds a link a stored posting already has
- **THEN** nothing is fetched and the posting stays as it is

#### Scenario: Text found through a stored address
- **WHEN** a submitted link cannot be read, and the intake finds its text at an address a stored posting already has
- **THEN** the posting stays as it is, and the outcome is a duplicate by link

#### Scenario: Posting deleted before the link is added
- **WHEN** the stored posting a submitted link duplicates by text is deleted before the link is added
- **THEN** the submitted link is stored as a new posting

### Requirement: A stored posting read live through an added link is available
When intake adds a link to a stored posting and its page shows no closed notice, the posting SHALL be stored as available, set by a check at the time of intake, replacing a closed or unknown state and a hand setting. A page that shows a closed notice beside its posting text SHALL add its link and leave the availability as it is.

#### Scenario: Closed posting still open elsewhere
- **WHEN** a check closed a posting because its only link redirects to an expired page, and the user adds the employer's link, whose page shows the posting
- **THEN** the posting is available, set by a check at the time of the add, and a later check finds it available while the employer's link shows the posting

#### Scenario: Hand setting replaced
- **WHEN** the user set a posting to closed by hand, and then adds a second link whose page shows the posting
- **THEN** the posting is available, set by a check

#### Scenario: Added page shows a closed notice
- **WHEN** the user adds a link for a stored, available posting, and its page shows the posting text beside a closed rule's page text marker
- **THEN** the link is added, and the posting stays available as it was

#### Scenario: Link added while a check runs
- **WHEN** a check runs, and before it stores its result for a posting, intake adds a link to that posting and stores it as available
- **THEN** the check does not replace that availability

### Requirement: Similarity of a text duplicate
The answer of a single add and the outcome of an alert run entry SHALL carry, for a duplicate by text, how alike the two posting texts are as a whole percentage: 100 for the same text, otherwise the share of the shorter text's word sequences found in the other, rounded down and at most 99. A duplicate by link SHALL carry none.

#### Scenario: Same text
- **WHEN** a submitted page holds the same text as a stored posting
- **THEN** the duplicate carries the similarity 100

#### Scenario: Similar text
- **WHEN** 87.6 % of the shorter text's word sequences are found in the other
- **THEN** the duplicate carries the similarity 87

#### Scenario: Shorter text held whole
- **WHEN** a submitted page's text is a stored posting's text framed by a job board's header and footer
- **THEN** the duplicate carries the similarity 99

## MODIFIED Requirements

### Requirement: Import from a job list
The system SHALL import postings, on request, from a job list the user keeps elsewhere. The user uploads the list, a Markdown file, in the web UI; no terminal command or script is needed, and the upload is not stored. The system SHALL know no particular list layout: every table in the file that has a column of http(s) links is an entry table, one entry per row, and all other text and tables are ignored. Before an import starts, the user confirms an import mapping: which column holds an entry's status, which of that column's values mean "beworben", "erledigt" or "überspringen", and, optionally, which column holds the user's own assessment of the entry. The mapping SHALL be stored in the data repository and offered prefilled for the next import. Every entry's table (the heading above it), assessment and status SHALL be stored with the posting as an origin mark, and SHALL NOT count as a rating, as a label or as a training example. The application status SHALL be derived from the entry's status through the mapping, not from its table; a value the mapping does not name gives open. Each entry's URL SHALL go through the normal intake, so duplicates, field filling and the content guard apply. A link added to a posting for a duplicate by text SHALL NOT count as one of its links for the origin mark and the status discrepancy.

#### Scenario: Mapping proposed
- **WHEN** the user uploads a list
- **THEN** the system names the entry tables it found, their columns and the distinct values of the status column, with the stored mapping filled in where it applies

#### Scenario: Origin mark kept
- **WHEN** an entry under the heading "Abgeschlossen" with the status "Absage", which the mapping gives as "erledigt", is imported
- **THEN** the stored posting carries the table, the assessment and the status as its origin mark, has the application status "erledigt" and has no label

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

### Requirement: A text duplicate stored anyway on request
The system SHALL, when the user explicitly asks for it for a link reported as a duplicate by text, from an alert run entry or a single add, fetch the link again and store it as a new posting despite the matching text. Each link of the new posting SHALL then leave every stored posting it was added to, whose availability stays as it is. The system SHALL NOT do so for a link a stored posting was stored with: such a link is never stored again.

#### Scenario: Stored anyway
- **WHEN** an entry was reported as a duplicate by text, its link was added to the stored posting, and the user asks to store it anyway
- **THEN** a new posting with that entry's link and text is stored, the stored posting no longer holds the link, and its availability, title, company, location and text stay as they are

#### Scenario: Stored anyway from a single add
- **WHEN** a single add of a link ended as a duplicate by text, and the user asks to store it anyway
- **THEN** a new posting with that link and its text is stored, and the stored posting no longer holds the link

#### Scenario: Link duplicate cannot be forced
- **WHEN** a request asks to store a link anyway that a stored posting was stored with
- **THEN** the existing posting is reported as a duplicate by link, and nothing new is stored
