## MODIFIED Requirements

### Requirement: Postings found in a job alert mail
The system SHALL return one entry per posting in mail order for pasted HTML or plain text with URLs, up to 100 entries with a truncation flag. The preview SHALL read no posting page. Each entry SHALL give a title that is never a URL and either a cleaned link with stored-posting and login-wall indicators or a resolution failure.

#### Scenario: Several links per posting
- **WHEN** a mail lists six postings, each linked from its image, its title and its company line
- **THEN** six entries are returned, each with the posting's title

#### Scenario: Numbered list with buttons
- **WHEN** a mail lists postings as "1. <title>" with a "view job" button beside each
- **THEN** each posting is returned once, with its title without the list number

#### Scenario: Plain text with URLs
- **WHEN** the pasted mail holds no HTML, and its text prints each posting's URL on the line after its title
- **THEN** each posting is returned with that title and URL

#### Scenario: Posting already stored
- **WHEN** one of the postings a mail lists is already stored under its link
- **THEN** its entry names the stored posting

### Requirement: Links from a mail carry no personal parameters
Before a link from a mail is shown, stored or logged, the system SHALL remove its personal parameters. The system SHALL remove personal parameters before a fetch except for a preview request to a listed tracking host. A link a fixed rule reads SHALL be rebuilt from the posting's ID, without a query. Any other link SHALL keep only the query parameters whose name identifies a posting, and a fragment only when it is a hash route holding no `=`. Outside a preview request to a listed tracking host, a redirect SHALL be followed only to an address with no query parameter beyond those, checked before it is requested, also when a fixed rule reads that address. A redirect to an address a closed rule's redirect marker matches SHALL end as a closed page before that check.

#### Scenario: Link with a login token
- **WHEN** a LinkedIn alert links a job through a tracking path with a one-time login token in its query
- **THEN** the entry's link is the plain address of that LinkedIn job page, without a query

#### Scenario: Other sender's link
- **WHEN** a link the model found carries a job ID parameter, a session token and a tracking parameter
- **THEN** the entry's link keeps the job ID parameter only

#### Scenario: Redirect target with a token
- **WHEN** an added entry's link redirects to an address that carries a token in its query
- **THEN** that address is never requested, and unless another source of the posting is found, the entry is reported as failed with the refused redirect among its attempts

#### Scenario: Redirect to a closed marker
- **WHEN** an added entry's link redirects to an address containing "trk=expired_jd_redirect"
- **THEN** that address is never requested, and unless another source of the posting is found, the entry is reported as closed

#### Scenario: Redirect to a known sender's link with a token
- **WHEN** an added entry's link redirects to a LinkedIn job page address that carries a login token in its query
- **THEN** that address is never requested

#### Scenario: Clean redirect
- **WHEN** an added entry's link redirects to the same path with a trailing slash
- **THEN** the redirect is followed and the posting is stored

### Requirement: Links that do not tell postings apart
The finder SHALL group model picks by cleaned destination after resolution. The finder SHALL collapse matching titles at one address and return different titles there as separate ambiguous entries that cannot be added by link or stored as duplicates of each other.

#### Scenario: Two postings behind one redirect address
- **WHEN** a mail links two different postings through one unlisted click-redirect address that differs only in its query
- **THEN** both are returned, marked as not addable by their link

#### Scenario: Two postings behind a listed host
- **WHEN** the same tracking path with different queries redirects to distinct posting paths
- **THEN** the preview returns both cleaned destinations without ambiguity

#### Scenario: Shared destination
- **WHEN** two different titles resolve to the same cleaned link
- **THEN** both entries remain ambiguous

### Requirement: Unsettled links kept in a list
Every alert run, from a mailbox check or a pasted mail, SHALL put each of its links not settled by hand, except newly refused tracking addresses, into the list of unsettled links as waiting when it starts, before any mail of its pick list counts as handled. A row settled by hand SHALL stay unchanged. When an entry ends, its link SHALL leave the list if it ended stored, as a duplicate or closed, and SHALL stay with its outcome otherwise: not read (with its attempts, or the reason when no attempt was made) or not judgeable.

#### Scenario: Failed link kept
- **WHEN** a run reports an entry as failed after rate-limited attempts
- **THEN** its link is in the list as not read, with its title and its attempts

#### Scenario: Stored link leaves the list
- **WHEN** a link that is in the list as not read is taken into a later run, which stores it
- **THEN** the link is no longer in the list

#### Scenario: Pasted mail
- **WHEN** a run of a pasted alert mail reports an entry as failed
- **THEN** its link is in the list with the source pasted mail

#### Scenario: Waiting during the run
- **WHEN** a run over 50 entries has ended 10
- **THEN** the list shows the 40 links not yet ended as waiting

#### Scenario: Hand-settled link in a run
- **WHEN** a run starts with a link the user set to „nicht erreichbar“ a day before
- **THEN** its row keeps its state, its tries, its title and the hand outcome with its date

### Requirement: Hand outcome undone
The user SHALL be able to undo the outcome set by hand. The link SHALL then be open again with the state it had before, and the next alert run that takes it SHALL fetch it unless its host is now listed for tracking. An undo SHALL change nothing for a link that is open already, and SHALL be refused as not found for a link that is not in the list.

#### Scenario: Undo
- **WHEN** the user undoes the outcome of a link that was not judgeable with two tries before it was set to „geschlossen“
- **THEN** the list reports the link as not judgeable with two tries, not settled by hand

#### Scenario: Fetched again after undo
- **WHEN** the user undoes a hand outcome and a later run takes the link on an unlisted host
- **THEN** that run fetches the link

#### Scenario: Undo on two devices
- **WHEN** the user undoes the same hand outcome on two devices, one after the other
- **THEN** both succeed, and the link is open once

### Requirement: Handled mails
A mail SHALL count as handled as soon as the finder has read it and returned no entry. A mail in a pick list SHALL count as handled once the pick list is finished; with a link in the alert run, once that run has started, whatever the outcomes of its links. A mail whose reading failed, or that no model could read because screening is off, SHALL NOT count as handled. The links of a run that end unsettled stay in the list of unsettled links („Unsettled links kept in a list“), not with their mail.

#### Scenario: Pick list not finished
- **WHEN** a check offers postings from three mails and the user leaves without finishing the pick list
- **THEN** none of the three counts as handled

#### Scenario: Mail without postings
- **WHEN** the finder reads a mail and returns no entry
- **THEN** that mail counts as handled at once

#### Scenario: Reading failed
- **WHEN** the model call fails while a check reads a mail
- **THEN** that mail does not count as handled

#### Scenario: Every entry stored
- **WHEN** the user adds both entries of a mail, and the run stores one and reports the other as closed
- **THEN** the mail counts as handled as soon as the run has started, before either entry has ended

#### Scenario: One entry failed
- **WHEN** the user adds both entries of a mail, and the run stores one and reports the other as failed
- **THEN** the mail counts as handled, the next check does not offer it again, and the failed link is in the list of unsettled links

#### Scenario: Failing entry left out
- **WHEN** the user finishes a pick list without selecting one entry of a mail and adds its other entry
- **THEN** the mail counts as handled, and the link of the entry left out is not in the list of unsettled links

#### Scenario: Restart during the run
- **WHEN** the application restarts while the run of a finished pick list computes
- **THEN** the mails of that pick list count as handled, and the links the run did not reach are in the list of unsettled links as not reached

#### Scenario: Locked entries
- **WHEN** a user finishes a mailbox pick list containing a locked entry for any resolution failure
- **THEN** the mail counts as handled, and the entry's title is in the list of unsettled links as a locked entry without a link

## ADDED Requirements

### Requirement: Tracking host configuration
The API SHALL read and replace the tracking list through GET and PUT on `/policy-pack/tracking-hosts` with `{hosts: string[]}`. The app SHALL preserve other fields and apply saves to the next preview without restart.

#### Scenario: Invalid host
- **WHEN** a replacement includes a URL instead of a bare host
- **THEN** the API returns 422 and preserves the previous list

### Requirement: Preview requests
Paste and mailbox previews SHALL resolve only links that the model picked on listed tracking hosts, sequentially outside the run’s three-second spacing. The preview SHALL request each public HTTP(S) tracking address with its own parameters, disable automatic redirects and read only headers. The preview SHALL repeat only for listed hosts up to ten requests per chain and SHALL never request the first unlisted destination.

#### Scenario: Tracking chain
- **WHEN** a selected link redirects through another listed host to an unlisted posting and the mail contains an unselected link
- **THEN** the preview requests only the two tracking addresses in order

### Requirement: Tracking link confidentiality
The backend SHALL confine raw tracking addresses to transient memory and requests to their respective hosts. The backend SHALL exclude them and personal destination parameters from responses, check state, persistence, logs, errors, model input and traces.

#### Scenario: Transport failure
- **WHEN** an HTTP error includes the requested address
- **THEN** diagnostics expose at most the error type and the row reports a fixed reason

### Requirement: Destination identity
The app SHALL use the cleaned target for duplicate, settlement and login-wall checks, mailbox offers and finish validation, runs and „Offene Links“.

#### Scenario: Login wall
- **WHEN** a new destination belongs to a login-walled host
- **THEN** the view leaves it unselected and intake uses the existing login-wall search path if selected

### Requirement: Unusable destination
The preview SHALL return a locked entry with a reason and no URL for transport errors, timeouts, missing redirects or locations, exhausted hops, invalid or non-public HTTP(S) addresses, home pages, navigation, account and sign-in paths. The mailbox SHALL exclude it from offers.

#### Scenario: Sign-in
- **WHEN** a redirect leads to a sign-in page
- **THEN** the preview retains the title and reports that the destination is not a posting

### Requirement: Locked entries kept without a link
The mailbox SHALL keep each locked entry of a handled mail in the list of unsettled links when its pick list is finished. A locked entry SHALL hold the title, the resolution failure and the time it was kept, and no part of the tracking link. The mailbox SHALL keep one locked entry per title, compared case-folded with collapsed whitespace, and SHALL skip a title that an entry with a link in the same pick list carries. The finish SHALL write the locked entries before the run starts and before any mail counts as handled.

#### Scenario: Locked entry offered elsewhere
- **WHEN** one mail of a pick list holds a posting as a locked entry and another mail offers the same title with a link
- **THEN** the finish keeps no locked entry for that title

#### Scenario: Locked entry list cannot be written
- **WHEN** a pick list with a locked entry is finished and the list of unsettled links cannot be written
- **THEN** the finish is refused, no run starts, and no mail counts as handled

### Requirement: Locked entries served and removed
The API SHALL serve the locked entries with the list of unsettled links and SHALL remove one by its title, compared as the mailbox compares titles. A removal SHALL change no posting and no mail mark.

#### Scenario: Locked entry listed
- **WHEN** the list holds two locked entries
- **THEN** the list serves both, newest first, each with its title, reason and time

#### Scenario: Remove a locked entry
- **WHEN** the user removes a locked entry
- **THEN** the list no longer holds it, and a second removal of the same title answers that it is not found

### Requirement: Tracking hosts excluded from alert runs
An alert run SHALL refuse requests to listed tracking hosts. An otherwise runnable entry on such a host SHALL end failed with a reason before any fetch, including a direct submission or retry.

#### Scenario: Direct tracking submission
- **WHEN** a client submits a new listed tracking address
- **THEN** the run reports failure without exposing the address or creating a waiting row

#### Scenario: Old open link
- **WHEN** the user retries an open tracking address after listing its host
- **THEN** the run reports failure without contacting the host

#### Scenario: Redirect from a rendered page
- **WHEN** a run renders a posting page, and a frame, a popup, a subresource, a script request, a WebSocket or a service worker of that page addresses a listed tracking host, directly or through redirects
- **THEN** the browser sends no request to the tracking host, and each redirect keeps the browser's rules for the method and the `Authorization` header
