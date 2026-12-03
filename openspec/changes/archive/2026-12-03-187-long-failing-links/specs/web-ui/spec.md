## ADDED Requirements

### Requirement: Long-failing link
„Offene Links“ SHALL show an open link as long-failing when it failed in at least 2 tries and its last try lies at least 3 days (72 hours) after the time the link entered the list. The time until now SHALL NOT count, so only a new failed try can make a link long-failing.

#### Scenario: Two tries far apart
- **WHEN** a link entered the list two years ago with a failed try and fails again today
- **THEN** its row shows it as long-failing

#### Scenario: Daily tries
- **WHEN** a link entered the list on 1 December at 10:00 with a failed try and failed again on 2, 3 and 4 December, each at 10:00
- **THEN** its row is not long-failing after the try of 3 December and is long-failing after the try of 4 December

#### Scenario: One old failure
- **WHEN** a link failed in one try four weeks ago and was not tried since
- **THEN** its row is not long-failing

#### Scenario: Two tries on one day
- **WHEN** a link entered the list today and failed in two tries today
- **THEN** its row is not long-failing

### Requirement: Long-failing only while open
A link settled by hand SHALL NOT show as long-failing. An undo of its hand outcome SHALL show it as long-failing again, since the link keeps its tries and dates.

#### Scenario: Settled by hand
- **WHEN** the user settles a long-failing link by hand
- **THEN** its row in „Von dir erledigt“ shows no long-failing pill

#### Scenario: Hand outcome undone
- **WHEN** the user undoes the hand outcome of a link that failed in two tries five days apart
- **THEN** the link is back in the open list as long-failing

### Requirement: Long-failing as a hint only
Showing a link as long-failing SHALL NOT change what happens to the link. The link SHALL stay open until a run settles it, the user settles it by hand or the user removes it, and „Alle erneut versuchen“ SHALL treat it like every other open link: the run takes the open links in the order the list serves them, up to its cap of 1000 links.

#### Scenario: Retry with a long-failing link
- **WHEN** the open list holds 3 links, one of them long-failing, and the user starts „Alle erneut versuchen“
- **THEN** the run takes the long-failing link with the other open links

#### Scenario: Long-failing link in a run
- **WHEN** a run takes a long-failing link and still has to fetch it
- **THEN** its row shows „Wartet“ and stays long-failing

### Requirement: Pill of a long-failing link
A long-failing row SHALL show „Über n Tage erfolglos“ with a calendar icon next to its outcome word, n the whole days between the time the link entered the list and its last try. The pill SHALL be text in the row's neutral colour, not a colour alone.

#### Scenario: Nine days
- **WHEN** a long-failing link entered the list on 24 November at 09:00 and was last tried on 3 December at 14:00
- **THEN** its row shows „Über 9 Tage erfolglos“ next to its outcome word

### Requirement: Advice on a long-failing row
A long-failing row SHALL say „Ein weiterer Versuch hilft hier vermutlich nicht. Öffne den Link selbst und erledige ihn von Hand, oder entferne ihn.“ below its outcome texts, also while a run still has to fetch the link.

#### Scenario: Advice shown
- **WHEN** an open link is long-failing
- **THEN** its row shows the sentence about settling it by hand, and a row that is not long-failing does not

### Requirement: Long-failing links first
The open list SHALL show the long-failing links first and then the other open links, each group in the order the list serves its rows.

#### Scenario: Long-failing link with an older try
- **WHEN** a link that is not long-failing was tried today and a long-failing link yesterday
- **THEN** the long-failing link is the first row of the open list

### Requirement: Long-failing links in the head
The head of „Offene Links“ SHALL add the number of long-failing links to the open count, as in „4 offene Links, 2 davon zum Entscheiden“, while at least one open link is long-failing. The head SHALL read „1 offener Link, zum Entscheiden“ for a single open link that is long-failing.

#### Scenario: Long-failing links in the head
- **WHEN** the list holds four open links, two of them long-failing, and one link settled by hand
- **THEN** the head reads „4 offene Links, 2 davon zum Entscheiden · 1 von dir erledigt“

#### Scenario: One long-failing link
- **WHEN** the list holds one open link, and it is long-failing
- **THEN** the head reads „1 offener Link, zum Entscheiden“

#### Scenario: No long-failing link
- **WHEN** the list holds three open links and none is long-failing
- **THEN** the head names the three open links without „zum Entscheiden“
