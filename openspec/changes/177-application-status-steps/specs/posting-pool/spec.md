## MODIFIED Requirements

### Requirement: Ranking by fit
The pool SHALL rank postings by fit: postings the user rated positive first, then unrated postings by latest score, highest first; postings rated negative, excluded postings and postings held by the content guard last. Postings with an application status other than open, and closed postings, SHALL be left out by default.

#### Scenario: Rated positive on top
- **WHEN** a posting scored 4 is rated positive and another scored 9 is unrated
- **THEN** the rated posting is listed above the unrated one

#### Scenario: Applied postings leave the ranking
- **WHEN** the user sets a posting to "wartet auf Antwort"
- **THEN** the default view no longer lists it, and a filter still shows it

#### Scenario: Posting in progress leaves the ranking
- **WHEN** the user sets a posting to "in Arbeit"
- **THEN** the default view no longer lists it, and the filter "In Arbeit" shows it

#### Scenario: Closed postings leave the ranking
- **WHEN** a check finds an open posting closed
- **THEN** the default view no longer lists it, and the filter „geschlossen“ shows it in its rank order

### Requirement: Filters
The pool SHALL be filterable by text in title or company and by state: "noch nicht bewertet" (no rating from the user), "bewertet", one state per application status other than open ("in Arbeit", "wartet auf Antwort", "im Auswahlverfahren", "abgelehnt", "erledigt"), "geschlossen" (closed postings with application status open or "in Arbeit"), origin ("Herkunft": imported postings of every status and availability) and "Alle" (every posting). The states "noch nicht bewertet" and "bewertet" SHALL NOT list closed postings. The text filter, the state filter and the score range SHALL combine: a posting is listed only when it passes all three, except as "Changed postings keep their place" states. "Filter zurücksetzen" SHALL reset all three and SHALL leave the sort as it is.

#### Scenario: Text filter
- **WHEN** the user types a company name into the text filter
- **THEN** only postings whose title or company contains it are listed

#### Scenario: Filters combine
- **WHEN** the state filter is "noch nicht bewertet", the score range is 7 to 9 and the text filter holds a company name
- **THEN** only unrated postings of that company with a score from 7 to 9 are listed

#### Scenario: Reset keeps the sort
- **WHEN** the pool is sorted by score and the user presses "Filter zurücksetzen"
- **THEN** the state filter, the text filter and the score range return to their defaults, and the pool stays sorted by score

#### Scenario: Closed posting not unrated
- **WHEN** an unrated posting is closed and the user picks "noch nicht bewertet"
- **THEN** it is not listed, and "geschlossen" lists it

#### Scenario: One filter per status
- **WHEN** the pool holds one posting for each application status and the user picks "im Auswahlverfahren"
- **THEN** only the posting with the status "im Auswahlverfahren" is listed

### Requirement: Application status
Every posting SHALL carry an application status the user sets: open (the default), "in Arbeit" (the user prepares an application), "wartet auf Antwort" (the user applied, and the employer has not replied yet), "im Auswahlverfahren" (the employer invited the user, until an offer or a rejection), "abgelehnt" (the application ended with a no, from the employer or from the user) or "erledigt" (every other end). Only the user sets it, and it SHALL be stored in the data repository. A posting stored with the status "beworben" SHALL read as "wartet auf Antwort", and a posting stored as "erledigt" SHALL keep that status.

#### Scenario: Mark as applied
- **WHEN** the user marks a posting "wartet auf Antwort"
- **THEN** the status is stored and survives a restart

#### Scenario: New status stored
- **WHEN** the user sets a posting to "abgelehnt"
- **THEN** the status is stored and survives a restart

#### Scenario: Stored posting keeps its status
- **WHEN** the data repository holds a posting stored as "erledigt" before this change
- **THEN** the posting loads with the status "erledigt"

### Requirement: What a check covers
A check SHALL cover every posting whose application status is open or "in Arbeit" and that has at least one stored link on a public host that is not login-walled, whatever its availability and whoever set it. It SHALL leave every other posting as it is.

#### Scenario: Applied posting not checked
- **WHEN** a posting has the application status "wartet auf Antwort" and the user starts a check
- **THEN** the check does not fetch it and its availability stays as it was

#### Scenario: Posting in progress checked
- **WHEN** a posting has the application status "in Arbeit", its link now answers that the posting is gone, and the user starts a check
- **THEN** the check finds it closed, its status stays "in Arbeit", and "geschlossen" lists it

#### Scenario: Closed posting checked again
- **WHEN** a posting is closed, its link now shows the posting again, and the user starts a check
- **THEN** the check finds it available, and the pool lists it as open again

#### Scenario: Pasted posting not checked
- **WHEN** a posting was added as pasted text or a PDF and has no link
- **THEN** the check does not cover it, and it stays never checked

#### Scenario: Login-walled link
- **WHEN** a posting's only link is on a login-walled host
- **THEN** the check does not cover it, and its availability stays as it was

### Requirement: Availability of a posting
A posting SHALL have an availability apart from its application status: available (the employer still shows it), closed (it is no longer open for applications) or unknown (the last check could not tell). The availability SHALL record when it was set and whether a check or the user set it. A posting without one has never been checked and SHALL count as not closed.

#### Scenario: Never checked
- **WHEN** a posting was stored before any check ran
- **THEN** the pool lists it like an available posting, and its page says it was never checked

#### Scenario: Status and availability apart
- **WHEN** the user sets a posting with application status "wartet auf Antwort" to closed
- **THEN** its application status stays "wartet auf Antwort"

## ADDED Requirements

### Requirement: New statuses need the new app version
The posting format SHALL keep schema version 2 when it allows the new application statuses: every posting stored before this change loads unchanged, and a posting with a new status is written as version 2. An app version older than this change cannot load a data repository that holds a posting or an import mapping with a new status, so the README SHALL tell the user to update every app instance that reads the data repository before setting a new status.

#### Scenario: New status written as version 2
- **WHEN** the user sets a posting to "im Auswahlverfahren"
- **THEN** the stored posting file holds schema version 2 and the status "im Auswahlverfahren"

#### Scenario: Update note
- **WHEN** the user reads the README's section on updating the app
- **THEN** it says that an app version older than this change cannot load the data repository once a posting or the import mapping holds a new status, and that every instance is updated first
