## ADDED Requirements

### Requirement: Text or PDF added for an open link
The app SHALL accept an open link together with pasted text or a PDF, also a link that has left the list of unsettled links. It SHALL store a new posting with that link, cleaned like any link from a mail, when no stored posting holds the link or the same or a similar text, and the link is not on a listed tracking host. The new posting SHALL keep the source type text or PDF and SHALL be stored never checked. The app SHALL fetch nothing.

#### Scenario: Text for an open link
- **WHEN** the user adds pasted text for a link that is in the list as not read and is not on a listed tracking host, and no stored posting holds the link or a similar text
- **THEN** a posting with that text, the source type text and that link is stored, it is never checked, and the link is no longer in the list

#### Scenario: PDF for an open link
- **WHEN** the user adds a PDF for a link that is in the list as not judgeable and is not on a listed tracking host, and no stored posting holds the link or a similar text
- **THEN** a posting with the PDF's text, the source type PDF and that link is stored, and the link is no longer in the list

#### Scenario: Next check
- **WHEN** a new posting was stored from text for a link on a public host that is neither on the login-wall list nor a listed tracking host, and the user starts an availability check
- **THEN** the check covers that posting

#### Scenario: Link removed on another device
- **WHEN** the user adds text for an open link that was removed from the list on another device and is not on a listed tracking host, and no stored posting holds the link or a similar text
- **THEN** the posting is stored with that link

#### Scenario: Text without an open link
- **WHEN** the user adds pasted text without naming an entry, its title equals the title of an open link, and no stored posting holds a similar text
- **THEN** a new posting is stored without a link, and the list stays as it is

### Requirement: Entry removed with the add
The app SHALL remove the named entry from the list in the request that stores the posting or finds the stored one. It SHALL keep the entry only in the cases of „Run that starts during an add“ and „Entry kept when its add fails“.

#### Scenario: Row removed
- **WHEN** the user adds pasted text for an open link, and no run computes
- **THEN** the answer says that the entry was removed, and the list no longer holds the link

### Requirement: Text or PDF for a stored posting adds the open link
The app SHALL add an open link that is not on a listed tracking host to a stored posting, as an added link, when that posting holds the same or a similar text as the added text or PDF. It SHALL store no new posting. It SHALL leave the stored posting's availability and source type as they are, since it read no page. The app SHALL change nothing on a stored posting that already holds the link.

#### Scenario: Similar text stored
- **WHEN** the user adds text for an open link that is not on a listed tracking host, and a closed stored posting without that link holds a similar text
- **THEN** no new posting is stored, the stored posting holds the link as added and stays closed, and the link is no longer in the list

#### Scenario: Link stored meanwhile
- **WHEN** the user adds text for an open link that a stored posting holds already
- **THEN** the answer names that posting as a duplicate by link, the posting stays as it is, and the link is no longer in the list

### Requirement: Text or PDF added for a locked entry
The app SHALL accept the title of a locked entry together with pasted text or a PDF. It SHALL store the posting without a link, or find the stored posting that the text duplicates. It SHALL compare the title as for a removal.

#### Scenario: Text for a locked entry
- **WHEN** the user adds pasted text for a locked entry, and no stored posting holds a similar text
- **THEN** a new posting is stored without a link, and the list no longer holds the locked entry

#### Scenario: Stored posting for a locked entry
- **WHEN** the user adds text for a locked entry, and a stored posting holds the same text
- **THEN** no new posting is stored, the stored posting stays as it is, and the list no longer holds the locked entry

### Requirement: Open link on a tracking host is not stored
The app SHALL NOT add an open link on a listed tracking host to a new or a stored posting. It SHALL handle the text or PDF as an add without a link, and its answer SHALL say that the posting does not hold the link. The app SHALL answer a stored posting that already holds the link as a duplicate by link instead, and SHALL leave that posting and its link as they are.

#### Scenario: Host listed after the link entered the list
- **WHEN** the list holds an open link, the user lists its host as a tracking host and then adds text for that link, and no stored posting holds the link or a similar text
- **THEN** a new posting is stored without a link, the answer says that the posting does not hold the link, and the link is no longer in the list

#### Scenario: Tracking link and a stored posting
- **WHEN** the user adds text for an open link on a listed tracking host, and a stored posting without that link holds a similar text
- **THEN** no new posting is stored, the stored posting does not get the link, the answer says that the posting does not hold the link, and the link is no longer in the list

#### Scenario: Tracking link that a posting already holds
- **WHEN** a stored posting got an open link before the user listed its host as a tracking host, and the user adds any text for that link
- **THEN** no new posting is stored, the answer names that posting as a duplicate by link and says that it holds the link, the posting stays as it is, and the link is no longer in the list

### Requirement: Refused add for an entry of the list
The app SHALL refuse an add that names an entry, and store nothing, in each of these cases: it cannot read the list of unsettled links, it cannot read the policy pack for an open link, the computing run has not yet ended the named link, the add holds no text or PDF, or the add names an open link and a locked entry at once.

#### Scenario: Unreadable list
- **WHEN** the unsettled links file is invalid and the user adds text for an open link
- **THEN** nothing is stored, and the answer says that the list of unsettled links cannot be read

#### Scenario: Unreadable policy pack
- **WHEN** the policy pack is invalid and the user adds text for an open link
- **THEN** nothing is stored, and the answer says that the policy pack cannot be read

#### Scenario: Link still in the run
- **WHEN** the user adds text for a link that the computing run lists as waiting
- **THEN** nothing is stored, and the answer says that the link is still in the run

### Requirement: Run that starts during an add
The app SHALL keep an open link's row when a run that started during the add has not yet ended that link. It SHALL answer the stored posting and say that the entry is still in the list. The run SHALL remove the row when it finds the link on the stored posting, and SHALL keep the row as a failed try when its own fetch fails. A later retry SHALL remove the row without a fetch when a stored posting holds the link and the link is not on a listed tracking host.

#### Scenario: Run reaches the link after the store
- **WHEN** a run with an open link that is not on a listed tracking host starts during the add, and reaches that link after the posting is stored with it
- **THEN** the run reports a duplicate by link without a fetch, and the link is no longer in the list

#### Scenario: Run's fetch fails after the store
- **WHEN** a run starts to fetch the open link before the posting is stored, and the fetch fails after the add has ended
- **THEN** the add's answer holds the stored posting and says that the entry is still in the list, and the row stays in the list as a failed try

#### Scenario: Retry after the failed fetch
- **WHEN** the user retries that row, and its link is not on a listed tracking host
- **THEN** the app fetches nothing, no second posting is stored, and the link is no longer in the list

#### Scenario: Run's fetch fails before the store
- **WHEN** a run that started during the add ends the open link as failed before the posting is stored
- **THEN** the add removes the row, and the answer says that the entry was removed

### Requirement: Entry kept when its add fails
The app SHALL leave the entry in the list when the add yields no posting text. It SHALL answer the stored posting and say that the entry is still in the list when it has stored the posting but cannot write the list.

#### Scenario: PDF without text
- **WHEN** the user adds a scanned PDF without text for an open link
- **THEN** nothing is stored, and the link is still in the list

#### Scenario: List not writable after the store
- **WHEN** the posting of an open link is stored and the write of the list then fails
- **THEN** the answer holds the stored posting and says that the entry is still in the list

#### Scenario: Added again after a failed write
- **WHEN** the user adds the same text for the same open link again after that failure
- **THEN** no second posting is stored, and the link is no longer in the list
