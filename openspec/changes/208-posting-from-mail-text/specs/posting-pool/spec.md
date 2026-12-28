## ADDED Requirements

### Requirement: Posting with a mail text named in the pool
Each pool row SHALL say whether the posting's text comes from an alert mail. The state filter "nur Mailtext" SHALL list every such posting with any application status and any availability.

#### Scenario: Closed and rejected postings
- **WHEN** the pool holds three postings with a mail text, one of them set to closed by hand and one with the application status "abgelehnt", and the user picks "nur Mailtext"
- **THEN** the pool lists these three postings and no other

#### Scenario: Text replaced
- **WHEN** a run replaces the mail text of a posting with the full text
- **THEN** "nur Mailtext" no longer lists the posting, and the posting has no score until the next scoring

## MODIFIED Requirements

### Requirement: Filters
The pool SHALL be filterable by text in title or company and by state: "offen" (open postings that are not closed), "noch nicht bewertet" (no rating from the user), "bewertet", one state per application status other than open ("in Arbeit", "wartet auf Antwort", "im Auswahlverfahren", "abgelehnt", "erledigt"), "geschlossen" (closed postings with application status open or "in Arbeit"), origin ("Herkunft": imported postings of every status and availability), "nur Mailtext" (postings whose text comes from an alert mail, of every status and availability) and "Alle" (every posting). The states "noch nicht bewertet" and "bewertet" SHALL NOT list closed postings. The text filter, the state filter and the score range SHALL combine: a posting is listed only when it passes all three, except as "Changed postings keep their place" states. "Filter zurücksetzen" SHALL reset all three and SHALL leave the sort as it is.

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

### Requirement: What a check covers
A check SHALL cover every posting whose application status is open or "in Arbeit" and that has at least one stored link on a public host that is not login-walled, whatever its availability and whoever set it. It SHALL leave every other posting as it is. It SHALL NOT cover a posting with the source type "mail", because the posting's page requires the user's login.

#### Scenario: Applied posting not checked
- **WHEN** a posting has the application status "wartet auf Antwort" and the user starts a check
- **THEN** the check does not fetch it and its availability stays as it was

#### Scenario: Posting in progress checked
- **WHEN** a posting has the application status "in Arbeit", its link now answers that the posting is gone, and the user starts a check
- **THEN** the check finds it closed, its status stays "in Arbeit", and "geschlossen" lists it

#### Scenario: Closed posting checked again
- **WHEN** a posting with application status open is closed, its link now shows the posting again, and the user starts a check
- **THEN** the check finds it available, and the pool lists it under „Offen“ again

#### Scenario: Closed posting in progress checked again
- **WHEN** a posting with application status „in Arbeit“ is closed, its link now shows the posting again, and the user starts a check
- **THEN** the check finds it available, the pool lists it under „In Arbeit“ and no longer under „Stelle geschlossen“, and the default view still leaves it out

#### Scenario: Pasted posting not checked
- **WHEN** a posting was added as pasted text or a PDF and has no link
- **THEN** the check does not cover it, and it stays never checked

#### Scenario: Posting with a mail text not checked
- **WHEN** a posting was stored from an alert mail's text, its link is on a public host that is not login-walled, and the user starts a check
- **THEN** the check does not cover the posting, and the pool still shows it as never checked

#### Scenario: Login-walled link
- **WHEN** a posting's only link is on a login-walled host
- **THEN** the check does not cover it, and its availability stays as it was
