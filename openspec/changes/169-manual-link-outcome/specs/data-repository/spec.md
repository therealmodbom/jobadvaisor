## ADDED Requirements

### Requirement: Hand outcome stored on an unsettled link's row
A row of the unsettled links list MAY hold an outcome the user set by hand („geschlossen“ or „nicht erreichbar“) and when it was set, beside its state, tries and attempts. The field SHALL be optional and SHALL NOT change the list's schema version, so every list file valid before stays valid.

#### Scenario: Outcome set by hand
- **WHEN** the user sets a link that is in the list as not read to „geschlossen“
- **THEN** its row still says not read, with its tries and attempts, and also holds the outcome „geschlossen“ and the time it was set

#### Scenario: File without hand outcomes
- **WHEN** an unsettled links file written before this change is loaded
- **THEN** it loads, and no row holds an outcome set by hand
