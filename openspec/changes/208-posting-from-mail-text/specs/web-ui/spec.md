## ADDED Requirements

### Requirement: Mark „Nur Mailtext“
The UI SHALL mark a posting whose text comes from an alert mail with „Nur Mailtext“ on its page, in its pool row and in the rows of a pick list and a run that concern its mail text.

#### Scenario: Pool row
- **WHEN** the pool lists a posting that was stored from a mail text
- **THEN** its row shows „Nur Mailtext“

### Requirement: Mail text on the posting page
The page of a posting with a mail text SHALL head the text with „Text aus der Mail“ instead of „Anzeigentext“. The page SHALL show a note that the app could not read the posting's page. The note SHALL say that the app tries again and replaces the text when a later mail lists the posting. The page SHALL keep the link to the original ad. The page SHALL say below a score that the score is based only on the short text from the mail.

#### Scenario: Scored posting with a mail text
- **WHEN** the user opens the page of a scored posting with a mail text
- **THEN** the page shows „Nur Mailtext“, the heading „Text aus der Mail“ with the note, the original link, and the sentence „Der Score beruht nur auf dem kurzen Text aus der Mail.“

#### Scenario: Unscored posting with a mail text
- **WHEN** the posting has no score
- **THEN** the page does not show the sentence about the score

### Requirement: Stored mail text in the pick list
The view SHALL preselect an entry whose posting is stored with a mail text, and SHALL let the user change the selection. The view SHALL do so only when the app holds a login address for the entry and its link is neither ambiguous nor settled by hand. The entry's row SHALL show „Nur Mailtext“, link the stored posting and say that the app tries once more to read the full text. The head of a pasted mail's pick list SHALL then say that postings without a full text are selected too. The view SHALL show such an entry as already stored and not selectable when the app holds no login address for it.

#### Scenario: Posting comes back
- **WHEN** a mail lists a posting that is stored with a mail text, and the preview holds a login address for it
- **THEN** its row is selected and says „Schon gespeichert, aber ohne vollen Text. Die App versucht noch einmal, ihn abzurufen.“

#### Scenario: No login address
- **WHEN** a mail lists such a posting through a direct link
- **THEN** its row shows „Schon gespeichert“ and has no checkbox to tick

#### Scenario: Posting in two mails of a check
- **WHEN** two mails of a mailbox check list such a posting with a login address
- **THEN** the first mail's row is selectable, and the second mail's row is locked and names the first mail

### Requirement: Run row of a mail text
A run row SHALL say what happened to an entry with a mail text. The row of an entry stored from the mail text SHALL show „Hinzugefügt“ and „Nur Mailtext“, and SHALL say that the app could not read the page. The row of an entry with a replaced text SHALL show „Voller Text ergänzt“, and SHALL say that the app deleted the old score and kept the rating. The row of an entry that the run read again without success SHALL show „Schon gespeichert“ and „Nur Mailtext“, and SHALL say that the app keeps the text from the mail. Each row SHALL link the posting's page.

#### Scenario: Stored from the mail text
- **WHEN** a run stores an entry from its mail text
- **THEN** the row says „Die Seite ließ sich nicht lesen, gespeichert ist der Text aus der Mail.“ and offers its attempts behind „Details“

#### Scenario: Full text added
- **WHEN** a run replaces the mail text of a stored posting
- **THEN** the row says „Der volle Text ersetzt den Text aus der Mail. Der alte Score ist gelöscht, deine Bewertung bleibt.“

#### Scenario: Read again without success
- **WHEN** a run reads a posting with a mail text again and gets no posting text
- **THEN** the row says „Die Seite ließ sich wieder nicht lesen, es bleibt beim Text aus der Mail.“ and offers its attempts behind „Details“

## MODIFIED Requirements

### Requirement: Alert mail pick list
The view SHALL list the postings found in the mail with their titles and available links before the run. The view SHALL preselect new selectable ones. The view SHALL mark ones already stored, link them to the stored posting and make them not selectable, except as „Stored mail text in the pick list“ states. The view SHALL mark ones on a login-walled host and SHALL not preselect them, unless the app holds a login address for them. The view SHALL mark ones whose link does not tell them apart, make them not selectable and offer the text option. The user SHALL be able to change the selection and add the selected entries with one action.

#### Scenario: Mail with a stored posting
- **WHEN** a mail lists five postings and one of them is already stored
- **THEN** the view lists five entries, four of them selected, and the stored one is marked with a link to its posting

#### Scenario: Login-walled host
- **WHEN** one of the found postings is on a login-walled host and the app holds no login address for it
- **THEN** it is marked as such and is not selected until the user selects it

#### Scenario: Login-walled host with a login address
- **WHEN** one of the found postings is on a login-walled host and the app holds a login address for it
- **THEN** the view shows it without the login-wall mark and selects it

### Requirement: Alert mail run progress and outcome
While the chosen entries are added, the view SHALL show for each entry whether it waits, is being added, was stored, was completed, is a duplicate, is closed or failed, and how many entries are done. A failed entry SHALL offer its attempts, or say that it could not be read when it has none, and SHALL offer the text and PDF options. A closed entry SHALL show „Stelle geschlossen“ and offer its attempts. Switching to another source or view and back, and reloading the page, SHALL keep the run and its report while the server still knows the run.

#### Scenario: Second of three fails
- **WHEN** the user adds three entries and the second cannot be read
- **THEN** the view shows the first and third as stored with a link to each posting, and the second with the text and PDF options and its attempts behind „Details“

#### Scenario: Switching away and reloading
- **WHEN** the user switches to the link source during a run, comes back, and then reloads the page
- **THEN** the view still shows the run's progress, or its report once the run ended

#### Scenario: Closed entry
- **WHEN** an added entry ends closed
- **THEN** the view shows it as „Stelle geschlossen“ with its attempts behind „Details“, and counts it as done

### Requirement: Posting no check can read, on its page
A posting no check can read is never checked: one that holds no link, such as a posting added as pasted text or a PDF without an open link, one whose text comes from an alert mail, and one whose links are all login-walled or not on a public host. The note below its availability on the posting page SHALL say so and SHALL NOT promise a next check, also after a hand setting. A check covers only postings with application status open or „in Arbeit“, so for a posting with any other application status the note of a hand setting SHALL NOT promise a next check either.

#### Scenario: Posting without a link
- **WHEN** the user opens a posting added as pasted text and sets it to closed
- **THEN** the note says it was set by hand and promises no check

#### Scenario: Only a login-walled link
- **WHEN** the user opens a posting whose only link is on a login-walled host
- **THEN** the note says no link can be checked

#### Scenario: Text from an alert mail
- **WHEN** the user opens a posting that was stored from an alert mail's text
- **THEN** the availability reads „nicht geprüft“, and the note says that it has no checkable link and is not checked

#### Scenario: Applied posting set by hand
- **WHEN** the user sets a posting with application status „wartet auf Antwort“ to closed
- **THEN** the note says it was set by hand and promises no check

#### Scenario: Posting in progress set by hand
- **WHEN** the user sets a posting with application status „in Arbeit“ and a checkable link to closed
- **THEN** the note says it was set by hand and that the next check replaces it

#### Scenario: Text added for an open link
- **WHEN** the user opens a posting that was stored from text for an open link, the link is on a public host that is neither login-walled nor a listed tracking host, and the user sets the posting to closed
- **THEN** the note says it was set by hand and that the next check replaces it

### Requirement: Run row attempts collapsed
The attempts of a run row that is closed, failed, stored from the mail text or read again without success SHALL sit behind a collapsed control „Details: n Versuche“ („Details: 1 Versuch“ for one), collapsed by default for every row, keyboard-operable and announcing whether it is expanded. The outcome, title, link, the explanation of the outcome and the row's buttons SHALL stay visible outside it.

#### Scenario: Collapsed by default
- **WHEN** a run ends with 40 closed entries
- **THEN** each closed row shows „Stelle geschlossen“, its title, link and „Nichts gespeichert.“, and no attempt line until its „Details“ is opened

#### Scenario: Details opened
- **WHEN** the user opens „Details: 2 Versuche“ of a closed row with the keyboard
- **THEN** the two attempts show below it, and the control is announced as expanded

#### Scenario: Entry that could not be judged
- **WHEN** a row shows „Nicht beurteilbar“
- **THEN** its explanation and its text and PDF options stay visible, and its attempts are behind „Details“

#### Scenario: Failed row without attempts
- **WHEN** a run reports a failed entry without attempts
- **THEN** the row says that the posting could not be read, offers the text and PDF options, and shows no „Details“

### Requirement: Filter an alert run by outcome
A run SHALL offer the filter „Alle (n)“, n being the number of rows, and one filter for each outcome that at least one entry has, named with its count: „hinzugefügt“, „ergänzt“, „schon gespeichert“, „geschlossen“, „nicht gelesen“, „nicht beurteilbar“, „von dir erledigt“. The counts SHALL count a link once and SHALL stay those of the whole run while a filter is active. Exactly one filter SHALL be active, „Alle“ at first; choosing the active filter again SHALL return to „Alle“.

#### Scenario: Filters of a finished run
- **WHEN** a run of 120 entries ended with 3 added, 40 already stored, 30 closed, 37 not read and 10 not assessable
- **THEN** the view offers „Alle (120)“, „3 hinzugefügt“, „40 schon gespeichert“, „30 geschlossen“, „37 nicht gelesen“ and „10 nicht beurteilbar“, with „Alle“ active

#### Scenario: Back to all
- **WHEN** the user chooses the active filter again, or „Alle“
- **THEN** „Alle“ is active and the list shows every row again

#### Scenario: Completed entries
- **WHEN** a run stored three entries, two of them from the mail text, and replaced the mail text of one stored posting
- **THEN** the view offers „3 hinzugefügt“ and „1 ergänzt“

#### Scenario: Entries settled by hand
- **WHEN** a run of ten entries skipped two links settled by hand
- **THEN** the view offers „2 von dir erledigt“ among its filters

### Requirement: Filter select
The pool view SHALL offer its state filters as one select labelled „Filter“, first in the filter row. The select SHALL list „Alle“ first, then three groups: „Zum Entscheiden“ („Offen“, „Noch nicht bewertet“, „Bewertet“), „Bewerbung“ („In Arbeit“, „Wartet auf Antwort“, „Im Auswahlverfahren“, „Abgelehnt“, „Erledigt“) and „Weitere“ („Stelle geschlossen“, „Herkunft“, „Nur Mailtext“). Exactly one filter SHALL be active, „Offen“ when the view opens and after „Filter zurücksetzen“.

#### Scenario: Pick a filter by keyboard
- **WHEN** the user tabs to „Filter“ and chooses „Abgelehnt“ with the arrow keys
- **THEN** the list shows only postings with the status „abgelehnt“, and focus stays on the select

#### Scenario: All postings
- **WHEN** the user chooses „Alle“ and types a company name into the text filter
- **THEN** the list shows every posting of that company, whatever its status, availability or origin

#### Scenario: Postings with a mail text
- **WHEN** the user chooses „Nur Mailtext“
- **THEN** the list shows every posting whose text comes from an alert mail, and no other

#### Scenario: Default filter
- **WHEN** the user opens the pool view
- **THEN** „Filter“ reads „Offen“

#### Scenario: Shortcuts stay off in the select
- **WHEN** „Filter“ has focus and the user presses a rating key, j, k or Enter
- **THEN** no rating is stored and the selected posting stays as it was
