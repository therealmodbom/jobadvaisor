## MODIFIED Requirements

### Requirement: Unsettled links kept in a list
Every alert run, from a mailbox check or a pasted mail, SHALL put each of its links not settled by hand into the list of unsettled links as waiting when it starts, before any mail of its pick list counts as handled. A row settled by hand SHALL stay unchanged. When an entry ends, its link SHALL leave the list if it ended stored, as a duplicate or closed, and SHALL stay with its outcome otherwise: not read (with its attempts, or the reason when no attempt was made) or not judgeable.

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

### Requirement: Tries of an unsettled link
A row SHALL count one try each time a run ends an entry with its link, and SHALL record when that was. Entries with the same link in one run SHALL count as one try, and a link that the run did not reach or skipped as settled by hand SHALL count none. A link already in the list that a run takes again SHALL keep its row and the date it first entered the list.

#### Scenario: First try
- **WHEN** a run reports a link as not read that was not in the list before
- **THEN** its row shows one try, the time of that try, and the date it entered the list

#### Scenario: Tried again
- **WHEN** a link in the list as not read with one try is taken into a later run, which reports it as not judgeable
- **THEN** its row shows not judgeable, two tries, the new time of the last try and the unchanged date it first entered the list

#### Scenario: Not reached again
- **WHEN** a link in the list with one try is taken into a run that is cancelled before it reaches the link
- **THEN** its row shows not reached and still one try

#### Scenario: Skipped as settled
- **WHEN** a link settled by hand with one try is taken into a run
- **THEN** its row still shows one try and the earlier time of its last try

## ADDED Requirements

### Requirement: Outcome of an unsettled link set by hand
The user SHALL be able to set the outcome of a link in the list of unsettled links by hand, to „geschlossen“ or „nicht erreichbar“, whatever its state. Both outcomes SHALL have the same effect and SHALL differ only in their label. Setting an outcome SHALL NOT change any posting or mail mark and SHALL store nothing of a mail. The app SHALL refuse an outcome for a link that is still waiting in the computing run, and SHALL refuse it as not found for a link that is not in the list.

#### Scenario: Not read link set closed
- **WHEN** the user sets a link that is in the list as not read to „geschlossen“
- **THEN** the list reports the link as settled by hand, closed, with the time, also after a restart and on another device

#### Scenario: Link not reached set unreachable
- **WHEN** the user sets a link that is in the list as not reached to „nicht erreichbar“
- **THEN** the list reports the link as settled by hand, not reachable

#### Scenario: Link still in the run
- **WHEN** the user sets the outcome of a link that is still waiting in the computing run
- **THEN** it is refused, and the answer says the link is still in the run

#### Scenario: Unknown link
- **WHEN** a request sets the outcome of a link that is not in the list
- **THEN** it is refused as not found

### Requirement: Hand-settled link not fetched by an alert run
An alert run SHALL NOT fetch a hand-settled link, whether the run comes from a mailbox check, a pasted mail or a retry. The run SHALL report the entry as settled by hand, with its outcome, and SHALL count it among the ended entries without a try. A later entry with the same link SHALL name the first entry, as for any repeated link.

#### Scenario: Settled link in a pasted mail's run
- **WHEN** a run of a pasted mail takes three links, one of them set to „geschlossen“ by hand
- **THEN** the run fetches the two others, and reports the third as settled by hand, closed

#### Scenario: Run of settled links only
- **WHEN** a run starts with one link only, and that link is set to „nicht erreichbar“ by hand
- **THEN** the run ends at once with that entry reported as settled by hand, and nothing is fetched

#### Scenario: Settled link twice in one run
- **WHEN** a run takes the same settled link from two mails
- **THEN** both entries are reported as settled by hand, and the second names the first

### Requirement: Hand-settled link entered by hand
The app SHALL NOT fetch a hand-settled link that the user enters as one link, as several links or in a list import, also not when the user asks to store it as a posting of its own. The app SHALL answer that the link is settled by hand, with its outcome. A link that is also stored as a posting SHALL be answered as stored. The check SHALL cover the entered link only, not a redirect target or another source that the intake reaches from it.

#### Scenario: One link
- **WHEN** the user adds a hand-settled link as one link
- **THEN** nothing is fetched or stored, and the answer says that the link is settled by hand, with its outcome

#### Scenario: Several links
- **WHEN** the user adds three links, one of them settled by hand
- **THEN** the app fetches the two others, and answers the third as settled by hand

#### Scenario: List import
- **WHEN** a list import holds a hand-settled link
- **THEN** the entry is not imported, nothing is fetched for it, and the import counts it as settled by hand

#### Scenario: Stored and settled link entered
- **WHEN** the user adds a link that is stored as a posting and also settled by hand
- **THEN** the answer names the stored posting

### Requirement: Link entered while the unsettled links list is unreadable
The app SHALL refuse a link that the user enters as one link, as several links or in a list import if the list of unsettled links cannot be read.

#### Scenario: Unreadable list
- **WHEN** the unsettled links file is invalid and the user adds a link as one link
- **THEN** nothing is fetched, and the answer says that the list of unsettled links cannot be read

### Requirement: Hand-settled link marked in a pick list
The entries of a pasted mail and of a mailbox check SHALL say for each link whether it is settled by hand, and with which outcome. An entry SHALL be reported as stored, not as settled, if its link is also stored as a posting. A mailbox check SHALL NOT count a settled entry as offered by its mail, so that a later mail with the same link shows its own mark.

#### Scenario: Pasted mail with a settled link
- **WHEN** the user pastes a mail that offers a link set to „geschlossen“ by hand
- **THEN** the entry of that link is reported as settled by hand, closed

#### Scenario: Mailbox check with a settled link
- **WHEN** a mailbox check reads a mail that offers a link set to „nicht erreichbar“ by hand
- **THEN** the entry of that link in the pick list is reported as settled by hand, not reachable

#### Scenario: Settled link in two mails
- **WHEN** a mailbox check reads two mails that both offer a link settled by hand
- **THEN** the entry of each mail is reported as settled by hand, and neither as offered in the other mail

#### Scenario: Stored and settled
- **WHEN** a mail offers a link that is stored as a posting and also settled by hand
- **THEN** the entry is reported as already stored

### Requirement: Pick list while the unsettled links list is unreadable
The entries of a pasted mail and of a mailbox check SHALL carry no settled mark if the list of unsettled links cannot be read. The app SHALL then refuse the run as for any unreadable list.

#### Scenario: Unreadable list at the preview
- **WHEN** the unsettled links file is invalid and the user pastes a mail that offers a hand-settled link
- **THEN** the pick list shows the entry without a settled mark, and starting the run is refused because the list cannot be read

### Requirement: Hand outcome undone
The user SHALL be able to undo the outcome set by hand. The link SHALL then be open again with the state it had before, and the next alert run that takes it SHALL fetch it. An undo SHALL change nothing for a link that is open already, and SHALL be refused as not found for a link that is not in the list.

#### Scenario: Undo
- **WHEN** the user undoes the outcome of a link that was not judgeable with two tries before it was set to „geschlossen“
- **THEN** the list reports the link as not judgeable with two tries, not settled by hand

#### Scenario: Fetched again after undo
- **WHEN** the user undoes a hand outcome and a later run takes the link
- **THEN** that run fetches the link

#### Scenario: Undo on two devices
- **WHEN** the user undoes the same hand outcome on two devices, one after the other
- **THEN** both succeed, and the link is open once
