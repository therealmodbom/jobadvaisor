## ADDED Requirements

### Requirement: Failed tries of an unsettled link recorded
A row SHALL record the time of each try that ends „Nicht gelesen“ or „Nicht beurteilbar“. A link that a run did not reach or skipped as settled by hand SHALL record no time. The list of unsettled links SHALL serve the recorded times with each row.

#### Scenario: Failed try
- **WHEN** a run reports a link as not judgeable
- **THEN** its row records the time of that try

#### Scenario: Not reached
- **WHEN** a link in the list is taken into a run that is cancelled before it reaches the link
- **THEN** its row records no further time

#### Scenario: Skipped as settled
- **WHEN** a link settled by hand is taken into a run
- **THEN** its row records no further time

### Requirement: Rows without recorded failed tries
A row that holds no recorded times SHALL count the time of its last try as its one recorded time. The list SHALL serve that time for such a row, and the next failed try SHALL store it in the row together with the new time.

#### Scenario: Row from before this change
- **WHEN** a row with the last try on 20 November and no recorded times fails again on 24 November
- **THEN** its row holds the times of 20 and 24 November

#### Scenario: Row never tried
- **WHEN** a row has no last try and no recorded times
- **THEN** the list serves no recorded time for it

### Requirement: Recorded failed tries bounded
A row SHALL keep at most two recorded times per UTC date, the first and the last of that date, and at most the 10 newest UTC dates.

#### Scenario: Several tries on one day
- **WHEN** a link fails four times between 09:00 and 17:00 UTC on one date
- **THEN** its row keeps the first and the last of these times

#### Scenario: Many days
- **WHEN** a link has failed on 12 different UTC dates
- **THEN** its row keeps the times of the 10 newest dates
