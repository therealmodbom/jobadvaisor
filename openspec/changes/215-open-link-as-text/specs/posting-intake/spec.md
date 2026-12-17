## ADDED Requirements

### Requirement: Text or PDF added for an open link
The app SHALL accept an open link of the list of unsettled links together with pasted text or a PDF. It SHALL store the posting with that link, cleaned like any link from a mail, and SHALL then remove the link's row from the list in the same request. The posting SHALL keep the source type text or PDF and SHALL be stored never checked. The app SHALL fetch nothing. A link that is no longer in the list SHALL still be stored with the posting.

#### Scenario: Text for an open link
- **WHEN** the user adds pasted text for a link that is in the list as not read
- **THEN** a posting with that text, the source type text and that link is stored, it is never checked, and the link is no longer in the list

#### Scenario: PDF for an open link
- **WHEN** the user adds a PDF for a link that is in the list as not judgeable
- **THEN** a posting with the PDF's text, the source type PDF and that link is stored, and the link is no longer in the list

#### Scenario: Next check
- **WHEN** a posting was added as text for a link on a public host that is not on the login-wall list, and the user starts an availability check
- **THEN** the check covers that posting

#### Scenario: Link removed on another device
- **WHEN** the user adds text for an open link that was removed from the list on another device
- **THEN** the posting is stored with that link

#### Scenario: Text without an open link
- **WHEN** the user adds pasted text without naming an entry, and its title equals the title of an open link
- **THEN** the posting is stored without a link, and the list stays as it is

### Requirement: Text or PDF for a stored posting adds the open link
When text or a PDF added for an open link duplicates a stored posting by the same or a similar text, the app SHALL add the link to that posting as an added link, store no new posting and remove the link's row from the list. It SHALL leave the posting's availability as it is, since it read no page. When a stored posting already holds the link, the app SHALL leave that posting as it is and remove the row.

#### Scenario: Similar text stored
- **WHEN** the user adds text for an open link, and a closed stored posting holds a similar text
- **THEN** no new posting is stored, the stored posting holds the link as added and stays closed, and the link is no longer in the list

#### Scenario: Link stored meanwhile
- **WHEN** the user adds text for an open link that a stored posting holds already
- **THEN** the answer names that posting as a duplicate by link, the posting stays as it is, and the link is no longer in the list

### Requirement: Text or PDF added for a locked entry
The app SHALL accept the title of a locked entry together with pasted text or a PDF. It SHALL store the posting without a link, or find the stored posting that the text duplicates, and SHALL then remove the locked entry in the same request. It SHALL compare the title as for a removal.

#### Scenario: Text for a locked entry
- **WHEN** the user adds pasted text for a locked entry
- **THEN** the posting is stored without a link, and the list no longer holds the locked entry

#### Scenario: Stored posting for a locked entry
- **WHEN** the user adds text for a locked entry, and a stored posting holds the same text
- **THEN** no new posting is stored, the stored posting stays as it is, and the list no longer holds the locked entry

### Requirement: Open link on a tracking host is not stored
The app SHALL NOT store an open link on a listed tracking host with a posting. It SHALL store the posting without that link and remove the link's row from the list.

#### Scenario: Host listed after the link entered the list
- **WHEN** the list holds an open link, the user lists its host as a tracking host and then adds text for that link
- **THEN** the posting is stored without a link, and the link is no longer in the list

### Requirement: Refused add for an entry of the list
The app SHALL refuse an add that names an entry, and store nothing, when the list of unsettled links cannot be read, when the computing run has not yet ended the named link, or when the add names an entry without text or PDF, or names an open link and a locked entry at once.

#### Scenario: Unreadable list
- **WHEN** the unsettled links file is invalid and the user adds text for an open link
- **THEN** nothing is stored, and the answer says that the list of unsettled links cannot be read

#### Scenario: Link still in the run
- **WHEN** the user adds text for a link that the computing run lists as waiting
- **THEN** nothing is stored, and the answer says that the link is still in the run

### Requirement: Entry kept when its add fails
An add that yields no posting text SHALL leave the entry in the list. When the posting is stored but the list cannot be written, the app SHALL answer the stored posting and say that the entry is still in the list.

#### Scenario: PDF without text
- **WHEN** the user adds a scanned PDF without text for an open link
- **THEN** nothing is stored, and the link is still in the list

#### Scenario: List not writable after the store
- **WHEN** the posting of an open link is stored and the write of the list then fails
- **THEN** the answer holds the stored posting and says that the entry is still in the list

#### Scenario: Added again after a failed write
- **WHEN** the user adds the same text for the same open link again after that failure
- **THEN** no second posting is stored, and the link is no longer in the list
