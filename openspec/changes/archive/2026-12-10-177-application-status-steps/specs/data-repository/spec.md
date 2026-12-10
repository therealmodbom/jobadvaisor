## ADDED Requirements

### Requirement: New statuses need the new app version
The posting format SHALL keep schema version 2 when it allows the new application statuses: every posting stored before this change loads unchanged, and a posting with a new status is written as version 2. An app version older than this change cannot load a data repository that holds a posting with a new status or a recorded status change, or an import mapping with a new status, so the README SHALL tell the user to update every app instance that reads the data repository before changing any application status or confirming an import mapping with a new status.

#### Scenario: New status written as version 2
- **WHEN** the user sets a posting to "im Auswahlverfahren"
- **THEN** the stored posting file holds schema version 2 and the status "im Auswahlverfahren"

#### Scenario: Update note
- **WHEN** the user reads the README's section on updating the app
- **THEN** it says that an app version older than this change cannot load the data repository once a posting holds a new status or a recorded status change, or the import mapping holds a new status, and that every instance is updated first

### Requirement: Status changes stored with the posting
A posting file SHALL record each change of its application status as an entry with the new status and the time of the change, oldest first. Every path that changes the status SHALL add the entry: the status menu, the list import and „Status der Liste übernehmen“ in the import report. A write that leaves the status as it was SHALL add no entry. The field SHALL be optional and SHALL NOT change the posting's schema version, so every posting file valid before this change stays valid and loads with no recorded change. No view shows the entries yet.

#### Scenario: Status change recorded
- **WHEN** the user sets an open posting to "in Arbeit" and later to "wartet auf Antwort"
- **THEN** the posting file holds two entries, "in Arbeit" and then "wartet auf Antwort", each with the time it was set

#### Scenario: Same status again
- **WHEN** the user picks "in Arbeit" for a posting whose status is already "in Arbeit"
- **THEN** the posting file holds no new entry

#### Scenario: Status from an import
- **WHEN** a list import stores an entry whose mapped status is "abgelehnt"
- **THEN** the posting file holds one entry "abgelehnt" with the time of the import

#### Scenario: Posting file without recorded changes
- **WHEN** a posting file of schema version 1 or 2 holds no recorded change
- **THEN** it loads, and its status stays as stored
