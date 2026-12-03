## ADDED Requirements

### Requirement: Link marked after failures on several days
„Offene Links“ SHALL mark an open link whose recorded failed tries fall on at least 3 different calendar days. Several failed tries on one calendar day SHALL count as one day.

#### Scenario: Three days
- **WHEN** an open link failed on 24, 27 and 30 November
- **THEN** its row carries the mark

#### Scenario: Several tries on two days
- **WHEN** an open link failed twice on 1 December and once on 2 December
- **THEN** its row carries no mark

#### Scenario: Marked link in a run
- **WHEN** a run takes a marked link and still has to fetch it
- **THEN** its row shows „Wartet“ and keeps the mark

### Requirement: Calendar day of a failed try
The app SHALL count a failed try on its calendar day in the browser's time zone, the zone of every date on the row.

#### Scenario: Days in the browser's time zone
- **WHEN** a browser in Berlin shows a link that failed at 23:30 UTC on 1 December and at 08:00 UTC on 2 and 3 December
- **THEN** the row counts 2 and 3 December once each and carries no mark

### Requirement: Mark only on an open link
A link settled by hand SHALL carry no mark. An undo of its hand outcome SHALL bring the mark back, since the link keeps its failed tries.

#### Scenario: Settled by hand
- **WHEN** the user settles a marked link by hand
- **THEN** its row in „Von dir erledigt“ carries no mark

#### Scenario: Hand outcome undone
- **WHEN** the user undoes the hand outcome of a link that failed on three days
- **THEN** the link is back in the open list with the mark

### Requirement: Mark as a hint only
The mark SHALL NOT change what happens to the link. The link SHALL stay open until a run settles it, the user settles it by hand or the user removes it, and „Alle erneut versuchen“ SHALL send it like every other open link.

#### Scenario: Retry with a marked link
- **WHEN** the open list holds a marked link and the user starts „Alle erneut versuchen“
- **THEN** the run takes the marked link with the other open links

### Requirement: Words of the mark
A marked row SHALL show „An n Tagen fehlgeschlagen“ with a calendar icon next to its outcome word, n the number of days. The mark SHALL be text in the row's neutral colour, not a colour alone.

#### Scenario: Four days
- **WHEN** an open link failed on four calendar days
- **THEN** its row shows „An 4 Tagen fehlgeschlagen“ next to its outcome word

### Requirement: Advice on a marked row
A marked row SHALL say „Ein weiterer Versuch hilft hier vermutlich nicht. Öffne den Link selbst und erledige ihn von Hand, oder entferne ihn.“ below its outcome texts.

#### Scenario: Advice shown
- **WHEN** an open link is marked
- **THEN** its row shows the sentence about settling it by hand, and an unmarked row does not

### Requirement: Marked links first
The open list SHALL show the marked links first and then the other open links, each group in the order the list serves its rows.

#### Scenario: Marked link with an older try
- **WHEN** an unmarked link was tried today and a marked link yesterday
- **THEN** the marked link is the first row of the open list

## MODIFIED Requirements

### Requirement: Head of the unsettled links tab
The head of „Offene Links“ SHALL name both counts, as in „3 offene Links · 2 von dir erledigt“, while links are settled by hand. Its second part SHALL be a control that opens the section „Von dir erledigt“ and scrolls to it. The head SHALL name the open links only when no link is settled by hand. The head SHALL add the number of marked links to the open count, as in „4 offene Links, 2 davon zum Entscheiden“, while at least one open link is marked.

#### Scenario: Jump to the section
- **WHEN** the head reads „3 offene Links · 2 von dir erledigt“ and the user follows its second part
- **THEN** the section „Von dir erledigt“ is open and in view

#### Scenario: Head without settled links
- **WHEN** the list holds three open links and none settled by hand
- **THEN** the head names the three open links and nothing settled

#### Scenario: All links settled
- **WHEN** every link of the list is settled by hand
- **THEN** the head says that no link is open and that two are settled by you, and the section lists them

#### Scenario: Marked links in the head
- **WHEN** the list holds four open links, two of them marked, and one link settled by hand
- **THEN** the head reads „4 offene Links, 2 davon zum Entscheiden · 1 von dir erledigt“

#### Scenario: One marked link
- **WHEN** the list holds one open link, and it is marked
- **THEN** the head reads „1 offener Link, 1 davon zum Entscheiden“
