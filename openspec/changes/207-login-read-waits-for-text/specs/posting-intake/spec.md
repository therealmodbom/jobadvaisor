## ADDED Requirements

### Requirement: Late text in the read through the login address
The run SHALL wait for the posting text during a read through a login address when the page is at the entry's link and its network is idle. The run SHALL take the page once its posting text has at least 600 characters and has not changed for 2 seconds. The run SHALL end the wait after 15 seconds, and at once when the page is no longer at the entry's link or is closed.

#### Scenario: Text after the network is idle
- **WHEN** the page read through a login address shows its posting text only after its network is idle
- **THEN** the run stores the posting with that text

#### Scenario: Text that comes in parts
- **WHEN** the page read through a login address shows a second part of its text about one second after the first
- **THEN** the stored text holds both parts

### Requirement: Navigation during the wait for late text
The run SHALL follow a navigation of the page during the wait for late text by the same rules as a redirect before it. The run SHALL keep the posting text that the page showed before a refused navigation, except when a closed rule's redirect marker matches.

#### Scenario: Page opens itself again
- **WHEN** the page read through a login address opens an address during the wait that leads back to the entry's link
- **THEN** the run stores the posting with the text of the page that opened last

#### Scenario: Closed page during the wait
- **WHEN** the page read through a login address navigates during the wait to an address that a closed rule's redirect marker matches
- **THEN** the run does not request that address, and the attempt reports a closed page

#### Scenario: Browser fails during the wait
- **WHEN** a navigation of the page read through a login address fails during the wait, after the page showed posting text
- **THEN** the run does not take that text and makes the second try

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

