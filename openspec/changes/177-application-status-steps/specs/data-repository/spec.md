## ADDED Requirements

### Requirement: New statuses need the new app version
The posting format SHALL keep schema version 2 when it allows the new application statuses: every posting stored before this change loads unchanged, and a posting with a new status is written as version 2. An app version older than this change cannot load a data repository that holds a posting or an import mapping with a new status, so the README SHALL tell the user to update every app instance that reads the data repository before setting a new status or confirming an import mapping with one.

#### Scenario: New status written as version 2
- **WHEN** the user sets a posting to "im Auswahlverfahren"
- **THEN** the stored posting file holds schema version 2 and the status "im Auswahlverfahren"

#### Scenario: Update note
- **WHEN** the user reads the README's section on updating the app
- **THEN** it says that an app version older than this change cannot load the data repository once a posting or the import mapping holds a new status, and that every instance is updated first
