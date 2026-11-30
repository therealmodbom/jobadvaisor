# Spec Delta

## ADDED Requirements

### Requirement: Added links stored with the posting
A posting file MAY name which of its links were added for a duplicate by text after it was stored. Each of them SHALL also be one of the posting's links. The field SHALL be optional and SHALL NOT change the posting's schema version, so every posting file valid before this change stays valid and loads with no added links.

#### Scenario: Posting file without added links
- **WHEN** a posting file of schema version 1 or 2 names no added links
- **THEN** it loads, and every link it holds counts as one it was stored with

#### Scenario: Link added
- **WHEN** intake adds a link to a stored posting for a similar text
- **THEN** the posting file holds the link among its links and names it as added, and every other field except the availability is unchanged

#### Scenario: Added link not among the links
- **WHEN** a posting file names an added link that is not one of its links
- **THEN** loading reports the file as invalid
