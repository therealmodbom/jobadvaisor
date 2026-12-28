## ADDED Requirements

### Requirement: Late text in the read through the login address
The run SHALL wait for the posting text during a read through a login address when the page is at the entry's link and its network is idle. The run SHALL take the page once its posting text has not changed for 2 seconds. The run SHALL end the wait after 15 seconds, and at once when the page is no longer at the entry's link.

#### Scenario: Text after the network is idle
- **WHEN** the page read through a login address shows its posting text only after its network is idle
- **THEN** the run stores the posting with that text

#### Scenario: Text that comes in parts
- **WHEN** the page read through a login address shows a second part of its text about one second after the first
- **THEN** the stored text holds both parts

### Requirement: Second try of the read through the login address
The run SHALL try a read through a login address a second time, in a new browser, when the first try yields no posting text or the browser fails. The run SHALL make no second try after any other outcome. The run SHALL record both tries as one attempt with the outcome of the last try.

#### Scenario: Second try succeeds
- **WHEN** the first try of a read through a login address yields no posting text and the second one yields the posting
- **THEN** the run stores the posting, and the attempts list the read once as successful

#### Scenario: Page stays empty
- **WHEN** both tries of a read through a login address yield no posting text
- **THEN** the attempts list the read once with the reason that the page holds no posting text, and the ladder reads the entry's link

#### Scenario: No second try after a clear answer
- **WHEN** a read through a login address ends on another address, on a closed page, at a refused redirect or with an HTTP error status
- **THEN** the run does not request the login address again

