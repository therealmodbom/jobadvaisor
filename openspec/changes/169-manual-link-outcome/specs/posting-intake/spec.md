## MODIFIED Requirements

### Requirement: Unsettled links kept in a list
Every alert run, from a mailbox check or a pasted mail, SHALL put each of its links into the list of unsettled links as waiting when it starts, before any mail of its pick list counts as handled. A link the user settled by hand SHALL keep its row unchanged. When an entry ends, its link SHALL leave the list if it ended stored, as a duplicate or closed, and SHALL stay with its outcome otherwise: not read (with its attempts, or the reason when no attempt was made) or not judgeable.

#### Scenario: Failed link kept
- **WHEN** a run reports an entry as failed after rate-limited attempts
- **THEN** its link is in the list as not read, with its title and its attempts

#### Scenario: Stored link leaves the list
- **WHEN** a link that is in the list as not read is taken into a later run, which stores it
- **THEN** the link is no longer in the list

#### Scenario: Pasted mail
- **WHEN** a run of a pasted alert mail reports an entry as failed
- **THEN** its link is in the list with the source pasted mail

#### Scenario: Waiting during the run
- **WHEN** a run over 50 entries has ended 10
- **THEN** the list shows the 40 links not yet ended as waiting

#### Scenario: Hand-settled link in a run
- **WHEN** a run starts with a link the user set to „nicht erreichbar“ a day before
- **THEN** its row keeps its state, its tries, its title and the hand outcome with its date

## ADDED Requirements

### Requirement: Outcome of an unsettled link set by hand
The user SHALL be able to set the outcome of a link in the list of unsettled links by hand, to „geschlossen“ or „nicht erreichbar“, whatever its state. Both outcomes SHALL have the same effect and SHALL differ only in their label. Setting it SHALL NOT change any posting or mail mark, and SHALL store nothing of a mail. A link the computing run has not yet ended SHALL NOT be settable. A link not in the list SHALL be refused as not found.

#### Scenario: Not read link set closed
- **WHEN** the user sets a link that is in the list as not read to „geschlossen“
- **THEN** the list reports the link as settled by hand, closed, with the time, also after a restart and on another device

#### Scenario: Link not reached set unreachable
- **WHEN** the user sets a link that is in the list as not reached to „nicht erreichbar“
- **THEN** the list reports the link as settled by hand, not reachable

#### Scenario: Link still in the run
- **WHEN** the user sets the outcome of a link that the computing run lists as waiting
- **THEN** it is refused, and the answer says the link is still in the run

#### Scenario: Unknown link
- **WHEN** a request sets the outcome of a link that is not in the list
- **THEN** it is refused as not found

### Requirement: Hand-settled link not fetched by an alert run
An alert run SHALL NOT fetch a link the user settled by hand, from a mailbox check, a pasted mail or a retry. It SHALL report the entry as settled by hand, with its outcome, and SHALL count it among the ended entries without a try. A link the user enters as one link, as several links or in a list import SHALL still be fetched, and its row SHALL stay settled.

#### Scenario: Settled link in a pasted mail's run
- **WHEN** a run of a pasted mail takes three links, one of them set to „geschlossen“ by hand
- **THEN** the run fetches the two others, and reports the third as settled by hand, closed

#### Scenario: Run of settled links only
- **WHEN** a run starts whose only link the user set to „nicht erreichbar“
- **THEN** the run ends at once with that entry reported as settled by hand, and nothing is fetched

#### Scenario: Link entered by hand
- **WHEN** the user adds a link as one link that is in the list as settled by hand
- **THEN** the link is fetched as any link, and its row in the list stays settled by hand

### Requirement: Hand-settled link marked in a pick list
The entries of a pasted mail and of a mailbox check SHALL say for each link whether the user settled it by hand, and with which outcome. An entry whose link is also stored as a posting SHALL be reported as stored. When the list of unsettled links cannot be read, the entries SHALL carry no such mark, and the run SHALL be refused as for any unreadable list.

#### Scenario: Pasted mail with a settled link
- **WHEN** the user pastes a mail that offers a link the user set to „geschlossen“
- **THEN** the entry of that link is reported as settled by hand, closed

#### Scenario: Mailbox check with a settled link
- **WHEN** a mailbox check reads a mail that offers a link the user set to „nicht erreichbar“
- **THEN** the entry of that link in the pick list is reported as settled by hand, not reachable

#### Scenario: Stored and settled
- **WHEN** a mail offers a link that is stored as a posting and also settled by hand
- **THEN** the entry is reported as already stored

### Requirement: Hand outcome undone
The user SHALL be able to undo the outcome set by hand. The link SHALL then be open again with the state it had before, and the next alert run that takes it SHALL fetch it. Undoing a link that is open already SHALL change nothing; a link not in the list SHALL be refused as not found.

#### Scenario: Undo
- **WHEN** the user undoes the outcome of a link that was not judgeable with two tries before it was set to „geschlossen“
- **THEN** the list reports the link as not judgeable with two tries, not settled by hand

#### Scenario: Fetched again after undo
- **WHEN** the user undoes a hand outcome and a later run takes the link
- **THEN** that run fetches the link

#### Scenario: Undo on two devices
- **WHEN** the user undoes the same hand outcome on two devices, one after the other
- **THEN** both succeed, and the link is open once
