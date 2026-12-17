## ADDED Requirements

### Requirement: Entry named in the text and PDF form
„Text einfügen“ of an entry in „Offene Links“ SHALL open the text form with an empty text field, no chosen file and the focus in the text field. A grey note above the field SHALL name the entry's title, show an open link as a link that opens in a new tab, and say that the entry leaves „Offene Links“ when the posting is stored. The note of an open link SHALL also say that the posting gets the link unless the link is on a tracking host.

#### Scenario: Open link named
- **WHEN** the user chooses „Text einfügen“ on an open link
- **THEN** the text form names that link's title, shows the link and says that the posting gets it unless it is on a tracking host, and its field is empty and has the focus

#### Scenario: Locked entry named
- **WHEN** the user chooses „Text einfügen“ on an entry under „Ohne Link“
- **THEN** the text form names that entry's title, shows no link and does not promise one for the posting

#### Scenario: Second link after the first
- **WHEN** the user added the text of one open link and then chooses „Text einfügen“ on the next one
- **THEN** the text field is empty, so the first text cannot be added for the second link

### Requirement: How long the form names the entry
The entry SHALL stay named when the user switches between „Text einfügen“ and „PDF“. „Zuordnung lösen“ in the note, another source or a successful add SHALL end the naming.

#### Scenario: PDF instead of text
- **WHEN** the user chooses „Text einfügen“ on an open link, switches to „PDF“ and adds a file
- **THEN** the PDF is added for that open link

#### Scenario: Detached
- **WHEN** the user presses „Zuordnung lösen“ and then adds the text
- **THEN** the note is gone, the pasted text stays in the field until it is added, and „Offene Links“ stays as it is

#### Scenario: Text form opened directly
- **WHEN** the user leaves the named form for „Link(s)“ and then chooses „Text einfügen“ among the sources
- **THEN** the form names no entry

### Requirement: Result of an add for an entry of „Offene Links“
The result of an add for an entry SHALL say whether the entry left „Offene Links“, with a link there. It SHALL ask the user to remove an entry that is still in the list. The result for an open link SHALL also say that the posting got the link, that it already had the link, or that it did not get the link. It SHALL give the reason and show the open link when the posting did not get it.

#### Scenario: New posting
- **WHEN** an add of text for an open link that is not on a listed tracking host stores a new posting
- **THEN** the result says that the posting got the link and that the entry left „Offene Links“, both badges count one less, and „Anzeige öffnen“ leads to the link

#### Scenario: Entry without a link
- **WHEN** an add of text for an entry under „Ohne Link“ stores a new posting
- **THEN** the result says that the entry left „Offene Links“ and mentions no link of the posting

#### Scenario: Link on a tracking host
- **WHEN** an add of text for an open link on a listed tracking host stores a new posting
- **THEN** the result says that the entry left „Offene Links“ and that the posting did not get the link because it is on a tracking host, and shows the link

#### Scenario: Posting already had the link
- **WHEN** an add of text for an open link ends as a duplicate by link, also for a link on a listed tracking host
- **THEN** the result shows the stored posting, says that it already had the link and that the entry left „Offene Links“, and shows no similarity meter

#### Scenario: Entry still listed
- **WHEN** the posting is stored and the answer says that the entry is still in the list
- **THEN** the result shows the posting as added, says what happened to the link, and asks the user to remove the entry under „Offene Links“

### Requirement: Duplicate by text for an open link
The result SHALL say that the text equals or resembles the shown stored posting, and that the link was added to it, when an add for an open link ends as a duplicate by text and the stored posting got the link. It SHALL offer no „Als eigene Anzeige speichern“.

#### Scenario: Stored posting
- **WHEN** an add of text for an open link that is not on a listed tracking host ends as a duplicate by similar text
- **THEN** the result shows the stored posting's title and company, says that the link was added to it, shows the similarity meter and offers no „Als eigene Anzeige speichern“

#### Scenario: Stored posting without the tracking link
- **WHEN** an add of text for an open link on a listed tracking host ends as a duplicate by text
- **THEN** the result shows the stored posting's title and company, says that the posting did not get the link because it is on a tracking host, and shows no similarity meter

### Requirement: Refused add for an entry in the form
A refused or failed add for an entry SHALL keep the text, the file and the named entry in the form, and the view SHALL say why the add did not work.

#### Scenario: Refused add
- **WHEN** the add is refused because a run still has to fetch the link
- **THEN** the view says so, and the form still holds the text and names the entry

#### Scenario: Unreadable policy pack
- **WHEN** the add is refused because the policy pack cannot be read
- **THEN** the view says that the rules file cannot be read and that nothing was added, and the form still holds the text and names the entry

### Requirement: Failed run entry hands over its link
„Text einfügen“ and „PDF hochladen“ of a failed entry in a run view SHALL open the text or PDF form with that entry named, as „Text einfügen“ in „Offene Links“ does. This SHALL hold for the run of a pasted mail, of a mailbox check and of a retry. An entry shown without a link SHALL open the form without a named entry.

#### Scenario: Failed retry
- **WHEN** a retry from „Offene Links“ ends with an entry failed whose link is not on a listed tracking host, and the user chooses „Text einfügen“ on it and adds a text that resembles no stored posting
- **THEN** a new posting is stored with that entry's link, and „Offene Links“ no longer lists the link

#### Scenario: PDF of a failed mailbox entry
- **WHEN** a mailbox run ends with an entry failed, and the user chooses „PDF hochladen“ on it
- **THEN** the PDF form names that entry

#### Scenario: Refused tracking entry
- **WHEN** a run shows a refused tracking submission without a link, and the user chooses „Text einfügen“ on it
- **THEN** the text form names no entry

## MODIFIED Requirements

### Requirement: Posting no check can read, on its page
A posting no check can read is never checked: one that holds no link, such as a posting added as pasted text or a PDF without an open link, and one whose links are all login-walled or not on a public host. The note below its availability on the posting page SHALL say so and SHALL NOT promise a next check, also after a hand setting. A check covers only postings with application status open or „in Arbeit“, so for a posting with any other application status the note of a hand setting SHALL NOT promise a next check either.

#### Scenario: Posting without a link
- **WHEN** the user opens a posting added as pasted text and sets it to closed
- **THEN** the note says it was set by hand and promises no check

#### Scenario: Only a login-walled link
- **WHEN** the user opens a posting whose only link is on a login-walled host
- **THEN** the note says no link can be checked

#### Scenario: Applied posting set by hand
- **WHEN** the user sets a posting with application status „wartet auf Antwort“ to closed
- **THEN** the note says it was set by hand and promises no check

#### Scenario: Posting in progress set by hand
- **WHEN** the user sets a posting with application status „in Arbeit“ and a checkable link to closed
- **THEN** the note says it was set by hand and that the next check replaces it

#### Scenario: Text added for an open link
- **WHEN** the user opens a posting that was stored from text for an open link, the link is on a public host that is neither login-walled nor a listed tracking host, and the user sets the posting to closed
- **THEN** the note says it was set by hand and that the next check replaces it

### Requirement: Count of unsettled links
The source tab „Offene Links“ and the navigation item „Anzeige hinzufügen“ SHALL each show, as a badge, the number of unsettled links that need attention: every link of the list except those a computing run still has to fetch and the hand-settled ones, and every locked entry. At 0 there SHALL be no badge. The number SHALL be part of the accessible name of both. It SHALL be read when the app loads and when the tab is opened, and again when a run starts, each time it ends an entry, when it ends, after a link was removed, settled by hand or undone, after a posting was added for an entry of the list, and every few seconds while an alert run computes.

#### Scenario: Open links after a run
- **WHEN** a run has ended with 12 links unsettled and the list was empty before
- **THEN** the navigation item „Anzeige hinzufügen“ and the tab „Offene Links“ show a badge with 12, and a screen reader announces the number with each name

#### Scenario: Waiting links not counted
- **WHEN** a mailbox run over 100 links starts and the list was empty before
- **THEN** no badge shows, and each link that ends not read or not judgeable raises both badges by one

#### Scenario: No open link
- **WHEN** the list of unsettled links is empty
- **THEN** neither the navigation item nor the tab shows a badge

#### Scenario: Reload
- **WHEN** the user reloads the app with five links open
- **THEN** both badges show 5

#### Scenario: Run of another device ends
- **WHEN** the user opens „Offene Links“ while a run started on another device computes, and that run ends
- **THEN** within a few seconds the retry buttons and „Entfernen“ are enabled again and both badges count the links that need attention, without a reload

#### Scenario: Settled links not counted
- **WHEN** the list holds five links and the user settles two of them by hand
- **THEN** both badges show 3

#### Scenario: Locked entries counted
- **WHEN** the list holds one open link and two locked entries
- **THEN** both badges show 3

#### Scenario: Text added for an entry
- **WHEN** the list holds two open links and one locked entry, and the user adds the text of one open link
- **THEN** both badges show 2, without a reload

### Requirement: Buttons of an open unsettled link's row
An open row of „Offene Links“ SHALL stack „Erneut versuchen“, „Text einfügen“, „Entfernen“ and „Von Hand erledigen“ on its right, in this order, each label on one line, with their icons and texts left-aligned. „Text einfügen“ SHALL look like the button of the same name under „Ohne Link“. The buttons SHALL stack below the row's text at full width on a phone. „Text einfügen“ and „Von Hand erledigen“ SHALL be disabled, with the info icon of „Entfernen“, while the row's link is still waiting in the computing run.

#### Scenario: Buttons line up
- **WHEN** the user opens „Offene Links“ on a desktop
- **THEN** the icons of „Erneut versuchen“, „Text einfügen“, „Entfernen“ and „Von Hand erledigen“ of a row start at the same left edge, and each label fits on one line

#### Scenario: Four buttons on a phone
- **WHEN** the user opens „Offene Links“ at a phone's width
- **THEN** each open row's four buttons stack below its text at full width

#### Scenario: Link still in the run
- **WHEN** a run computes and the user opens „Offene Links“
- **THEN** the rows of the links still waiting in that run show „Text einfügen“ and „Von Hand erledigen“ disabled, and their info icon says that the run still has to fetch the link

#### Scenario: Link not in the computing run
- **WHEN** a run computes that does not hold an open link
- **THEN** that link's „Text einfügen“ is enabled

### Requirement: Text similarity meter
Where a link was added to a stored posting for a duplicate by text, in an alert run row and in a single-add result, the UI SHALL show a meter labelled „Textähnlichkeit“ on a scale from 80 to 100 %, with both ends labelled, a bar running from orange at 80 to green at 100, a marker at the value, the value as a number beside it, and the hint „Ab 80 % gilt ein Text als ähnlich, 100 % ist derselbe Text.“ Screen readers SHALL hear the label and the value; colour SHALL never be the only cue.

#### Scenario: Similar text
- **WHEN** an alert run reports an entry as a duplicate by text with the similarity 87
- **THEN** its row shows the meter with the marker at 35 % of the bar's width and „87 %“ beside it

#### Scenario: Pasted text duplicate
- **WHEN** a single add of pasted text without an open link ends as a duplicate by text
- **THEN** the result shows no meter

#### Scenario: Pasted text for an open link
- **WHEN** an add of pasted text for an open link ends as a duplicate by text with the similarity 87, and the link was added to the stored posting
- **THEN** the result shows the meter with „87 %“ beside it

#### Scenario: Same text
- **WHEN** a single add reports a duplicate by text with the similarity 100
- **THEN** the result shows the meter with the marker at the green end and „100 %“ beside it

### Requirement: Actions on a locked entry
„Text einfügen“ of a locked entry SHALL open the text form with that entry named. „Entfernen“ SHALL remove the entry at once, announce it and move the focus to the next locked entry's „Entfernen“, else to the heading.

#### Scenario: Paste the text of a locked entry
- **WHEN** the user chooses „Text einfügen“ on a locked entry and adds a text that resembles no stored posting
- **THEN** a new posting is stored, and the section „Ohne Link“ no longer lists the entry

#### Scenario: Remove a locked entry
- **WHEN** the user removes the first of two locked entries
- **THEN** the section counts one, the view announces the removal, and the focus is on the remaining entry's „Entfernen“
