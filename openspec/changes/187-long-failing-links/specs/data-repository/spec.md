## ADDED Requirements

### Requirement: Times of failed tries stored on an unsettled link's row
A row of the unsettled links list MAY hold the times of its failed tries. The field SHALL be optional and SHALL NOT change the list's schema version, so every list file valid before stays valid. The field SHALL hold times only, no mail text and no address.

#### Scenario: Row after failed tries
- **WHEN** a link fails in a run on 24 November and again on 27 November
- **THEN** its row holds both times beside its tries and the time of its last try

#### Scenario: File without times of failed tries
- **WHEN** an unsettled links file written before this change is loaded
- **THEN** it loads, and its rows hold no times of failed tries
