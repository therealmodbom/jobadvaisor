## MODIFIED Requirements

### Requirement: Row of an unsettled link
An open row SHALL show its outcome („Wartet“, „Nicht gelesen“, „Nicht beurteilbar“ or „Nicht gestartet“, the run view's word for a link a run did not reach), its title, its link (opening in a new tab), its source („Postfach“ or „Alert-Mail“), in how many runs it was fetched („in 2 Läufen abgerufen“), the date it entered the list and when it was last tried. The attempts of its last try SHALL sit behind „Details: n Versuche“, like those of a run row.

#### Scenario: Link not reached
- **WHEN** a run was cancelled before it reached a link that was not in the list before
- **THEN** its row shows „Nicht gestartet“, „noch in keinem Lauf abgerufen“ and that the run ended before it reached the link

### Requirement: Remove an unsettled link
Each open row of „Offene Links“ SHALL offer „Entfernen“, which removes the link at once and without a confirm step, since no posting or mail changes. The view SHALL announce the removal, update the count and move the focus to the next row, or to the list's heading after the last one. While the computing run has not yet ended a link, its „Entfernen“ SHALL be disabled, with an info icon beside it that says why.

#### Scenario: Remove a link
- **WHEN** the user presses „Entfernen“ on one of three rows
- **THEN** that row disappears, the view announces the removal, both badges show 2, and the focus is on the next row

#### Scenario: Link still in the run
- **WHEN** a run computes and the user opens „Offene Links“
- **THEN** the rows of the links still waiting in that run show „Entfernen“ disabled, and their info icon says that the run still has to fetch the link

#### Scenario: No removal of a settled link
- **WHEN** the user opens the section „Von dir erledigt“
- **THEN** its rows offer „Rückgängig“ and no „Entfernen“

### Requirement: Count of unsettled links
The source tab „Offene Links“ and the navigation item „Anzeige hinzufügen“ SHALL each show, as a badge, the number of unsettled links that need attention: every link of the list except those a computing run still has to fetch and the hand-settled ones. At 0 there SHALL be no badge. The number SHALL be part of the accessible name of both. It SHALL be read when the app loads and when the tab is opened, and again when a run starts, each time it ends an entry, when it ends, after a link was removed, settled by hand or undone, and every few seconds while an alert run computes.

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

### Requirement: Try unsettled links again
„Offene Links“ SHALL offer „Alle erneut versuchen (n)“ in its head, the only filled button of the view, and „Erneut versuchen“ in each open row. Either SHALL start one alert run with those links at once, without a confirm step, and the tab SHALL then show that run in the run view, with „Zurück zu den offenen Links“ once it has ended. „Alle erneut versuchen“ SHALL leave out the links settled by hand. While an alert run computes, both SHALL be disabled, each with an info icon that says why.

#### Scenario: Try all again
- **WHEN** the list holds five links and the user presses „Alle erneut versuchen (5)“
- **THEN** a run of the five links starts, and the tab shows its progress with „Lauf abbrechen“

#### Scenario: Back to the list
- **WHEN** that run has stored one link and the user presses „Zurück zu den offenen Links“
- **THEN** the tab lists the four others, each with one more run in „in n Läufen abgerufen“

#### Scenario: Retry refused
- **WHEN** another run started on another device after the list was read, and the user presses „Erneut versuchen“
- **THEN** no run starts, and the tab shows the computing run's progress

#### Scenario: Retry while a run computes
- **WHEN** a mailbox run computes and the user opens „Offene Links“
- **THEN** „Alle erneut versuchen“ and every „Erneut versuchen“ are disabled, and their info icon says that a run is computing

#### Scenario: Phone
- **WHEN** the user opens „Offene Links“ at a phone's width
- **THEN** „Alle erneut versuchen“ spans the width below the head text, and each row's „Erneut versuchen“ and „Entfernen“ stack below its text at full width

#### Scenario: Settled links left out
- **WHEN** the list holds five open links and two settled by hand
- **THEN** the head offers „Alle erneut versuchen (5)“, and pressing it starts a run of the five open links

### Requirement: Filter an alert run by outcome
A run SHALL offer the filter „Alle (n)“, n being the number of rows, and one filter for each outcome that at least one entry has, named with its count: „hinzugefügt“, „schon gespeichert“, „geschlossen“, „nicht gelesen“, „nicht beurteilbar“, „von dir erledigt“. The counts SHALL count a link once and SHALL stay those of the whole run while a filter is active. Exactly one filter SHALL be active, „Alle“ at first; choosing the active filter again SHALL return to „Alle“.

#### Scenario: Filters of a finished run
- **WHEN** a run of 120 entries ended with 3 added, 40 already stored, 30 closed, 37 not read and 10 not assessable
- **THEN** the view offers „Alle (120)“, „3 hinzugefügt“, „40 schon gespeichert“, „30 geschlossen“, „37 nicht gelesen“ and „10 nicht beurteilbar“, with „Alle“ active

#### Scenario: Back to all
- **WHEN** the user chooses the active filter again, or „Alle“
- **THEN** „Alle“ is active and the list shows every row again

#### Scenario: Entries settled by hand
- **WHEN** a run of ten entries skipped two links settled by hand
- **THEN** the view offers „2 von dir erledigt“ among its filters

## ADDED Requirements

### Requirement: Buttons of an open unsettled link's row
An open row of „Offene Links“ SHALL stack „Erneut versuchen“, „Entfernen“ and „Von Hand erledigen“ on its right, each label on one line, with their icons and texts left-aligned. The buttons SHALL stack below the row's text at full width on a phone. „Von Hand erledigen“ SHALL be disabled, with the info icon of „Entfernen“, while the row's link is still waiting in the computing run.

#### Scenario: Buttons line up
- **WHEN** the user opens „Offene Links“ on a desktop
- **THEN** the icons of „Erneut versuchen“, „Entfernen“ and „Von Hand erledigen“ of a row start at the same left edge, and each label fits on one line

#### Scenario: Three buttons on a phone
- **WHEN** the user opens „Offene Links“ at a phone's width
- **THEN** each open row's three buttons stack below its text at full width

#### Scenario: Link still in the run
- **WHEN** a run computes and the user opens „Offene Links“
- **THEN** the rows of the links still waiting in that run show „Von Hand erledigen“ disabled, and their info icon says that the run still has to fetch the link

### Requirement: Set an unsettled link's outcome by hand
„Von Hand erledigen“ SHALL be a button with a flag icon that opens a menu. The menu SHALL ask what the user saw on opening the link, SHALL say that the app does not fetch the link again afterwards, and SHALL offer „Stelle geschlossen“ and „Seite nicht erreichbar“. Choosing one SHALL set the outcome at once, without a confirm step, move the row into „Von dir erledigt“ and announce it. The menu SHALL work by keyboard.

#### Scenario: Set closed by keyboard
- **WHEN** the user tabs to „Von Hand erledigen“ of a row, opens the menu with Enter and chooses „Stelle geschlossen“ with the arrow keys and Enter
- **THEN** the row leaves the open links, „Von dir erledigt“ counts one more, the view announces the change, and both badges count one less

#### Scenario: Side effect named
- **WHEN** the user opens the menu of „Von Hand erledigen“
- **THEN** the menu says that the app does not fetch the link again afterwards

### Requirement: Links settled by hand
„Offene Links“ SHALL list the hand-settled links below the open links, newest first, in a section „Von dir erledigt (n)“. The section SHALL be collapsed at first. A row SHALL show the outcome („Geschlossen“ or „Nicht erreichbar“), the title, the link, the source and „von dir erledigt <date>“. The view SHALL show no section when no link is settled by hand.

#### Scenario: Section after settling
- **WHEN** the user has settled two links by hand and opens the section
- **THEN** it lists both with their outcome and the date each was settled, the newest first

#### Scenario: No settled link
- **WHEN** no link of the list is settled by hand
- **THEN** „Offene Links“ shows no section „Von dir erledigt“

### Requirement: Text of the section of settled links
The section „Von dir erledigt“ SHALL say that the app does not fetch these links again until the user undoes the outcome, neither when a mail offers one nor when the user enters one.

#### Scenario: Section text
- **WHEN** the user opens the section „Von dir erledigt“
- **THEN** its text says that the app does not fetch these links again from a mail or an entry until the user undoes the outcome

### Requirement: Undo a hand outcome in the list
Each row of „Von dir erledigt“ SHALL offer „Rückgängig“, which SHALL move the link back to the open links with its previous state, at once, without a confirm step, and announce it. The button SHALL span the width below the row's text on a phone.

#### Scenario: Undo
- **WHEN** the user presses „Rückgängig“ on a link that was not read before it was settled
- **THEN** the link is back among the open links as „Nicht gelesen“, the section counts one less, and both badges count one more

#### Scenario: Phone
- **WHEN** the user opens the section at a phone's width
- **THEN** each row's „Rückgängig“ spans the width below its text

### Requirement: Head of the unsettled links tab
The head of „Offene Links“ SHALL name both counts, as in „3 offene Links · 2 von dir erledigt“, while links are settled by hand. Its second part SHALL be a control that opens the section „Von dir erledigt“ and scrolls to it. The head SHALL name the open links only when no link is settled by hand.

#### Scenario: Jump to the section
- **WHEN** the head reads „3 offene Links · 2 von dir erledigt“ and the user follows its second part
- **THEN** the section „Von dir erledigt“ is open and in view

#### Scenario: Head without settled links
- **WHEN** the list holds three open links and none settled by hand
- **THEN** the head names the three open links and nothing settled

#### Scenario: All links settled
- **WHEN** every link of the list is settled by hand
- **THEN** the head says that no link is open and that two are settled by you, and the section lists them

### Requirement: Hand-settled entry in the pick list
The pick list of a pasted mail and of a mailbox check SHALL mark the entry of a hand-settled link „Von dir als geschlossen markiert“ or „Von dir als nicht erreichbar markiert“, SHALL link it to „Offene Links“ with „In „Offene Links“ ansehen“, and SHALL neither select it nor let the user select it. An entry whose link is also stored SHALL show „Schon gespeichert“ only.

#### Scenario: Mail with a settled link
- **WHEN** a mail lists five postings and the user set one of their links to „geschlossen“ by hand
- **THEN** the pick list shows that entry marked „Von dir als geschlossen markiert“, not selected and not selectable, with a link to „Offene Links“

### Requirement: Hand-settled entry in a run
The run view SHALL show the row of a skipped hand-settled link with „Von dir als geschlossen markiert, nicht abgerufen“ or „Von dir als nicht erreichbar markiert, nicht abgerufen“ and a link to „Offene Links“.

#### Scenario: Run that skipped a link
- **WHEN** a run skipped a link that was set to „nicht erreichbar“ by hand
- **THEN** its row says „Von dir als nicht erreichbar markiert, nicht abgerufen“ with a link to „Offene Links“

### Requirement: Hand-settled link entered in „Anzeige hinzufügen“
„Anzeige hinzufügen“ SHALL answer a hand-settled link with „Von dir als geschlossen markiert“ or „Von dir als nicht erreichbar markiert“ and the link „In „Offene Links“ ansehen“: for one link, and in the row of that link among several links. The list import SHALL count such entries as „Übersprungen (von dir erledigt)“.

#### Scenario: One settled link added
- **WHEN** the user adds a link as one link that is set to „geschlossen“ by hand
- **THEN** the view shows „Von dir als geschlossen markiert“ with a link to „Offene Links“, and no posting

#### Scenario: Settled link among several links
- **WHEN** the user adds three links, one of them set to „nicht erreichbar“ by hand
- **THEN** that link's row says „Von dir als nicht erreichbar markiert“ with a link to „Offene Links“

#### Scenario: Settled link in a list import
- **WHEN** a list import ends with two hand-settled entries
- **THEN** the import's counts show „Übersprungen (von dir erledigt)“ with 2
