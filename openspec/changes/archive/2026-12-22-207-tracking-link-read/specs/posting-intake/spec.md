## ADDED Requirements

### Requirement: Login address kept by the preview
An entry's login address is the first address in the chain of its tracking link on a host that is not a listed tracking host, with all its parameters. The preview SHALL keep it in server memory only, and the app SHALL hold none after a server restart. The app SHALL find it by the entry's cleaned link. The first tracking link in the mail's order SHALL give it when several tracking links of one mail lead to one cleaned link.

#### Scenario: Pasted mail with tracking links
- **WHEN** a pasted mail holds a picked tracking link whose chain leads to a posting address with a login token
- **THEN** the preview answer holds the cleaned link only, and the server holds the address with the token for that cleaned link

#### Scenario: Restart
- **WHEN** the server restarts between the preview and the run
- **THEN** the run holds no login address and reads the entry like an entry without one

### Requirement: Login address lifetime
A mailbox check SHALL hold the login addresses of its pick list until the pick list is finished or replaced. The check SHALL hold the address from the mail received last when several mails list one link. A failed check SHALL hold none. The app SHALL hold a pasted preview's login addresses until the next pasted preview starts, also when that next preview fails.

#### Scenario: Same posting in two mails
- **WHEN** a mailbox check reads two mails that list the same posting through different tracking links
- **THEN** the check holds the login address of the mail received later

#### Scenario: Failed pasted preview
- **WHEN** a pasted preview held a login address and the next pasted preview fails
- **THEN** the app holds no login address of the first preview any more

#### Scenario: Overlapping pasted previews
- **WHEN** a pasted preview starts, a second pasted preview starts and ends, and the first one ends after it
- **THEN** the app holds only the login addresses of the second preview

#### Scenario: Pick list finished with unpicked entries
- **WHEN** the user finishes a mailbox pick list and leaves an entry with a login address unpicked
- **THEN** the check drops that login address with the pick list

### Requirement: Login addresses taken by the run
An alert run SHALL take the login addresses of its entries from the preview's memory when it starts. The run SHALL drop each one when it reads its entry, and the rest when the run ends.

#### Scenario: Retry from „Offene Links“
- **WHEN** a run read an entry through its login address, the entry ended unread, and the user retries it from „Offene Links“
- **THEN** the app holds no login address for the link any more, and the retry reads the cleaned link

#### Scenario: Retry before the first run
- **WHEN** the user pastes a mail, starts no run from its preview, and retries the same link from „Offene Links“
- **THEN** the retry takes the held login address and reads through it

#### Scenario: Text duplicate stored anyway
- **WHEN** a run read an entry through its login address and ended it as a text duplicate, and the user stores it anyway
- **THEN** the second run holds no login address and reads the cleaned link

### Requirement: Read through the login address
An alert run SHALL read an entry through its login address when the run holds one for the entry. The run SHALL do this read after the duplicate and hand-settled checks and before the fetch ladder, also when the entry's host is on the login-wall list. The run SHALL start a browser of its own for each read. The browser SHALL keep no cookie or session past the read. The run SHALL send no request to a listed tracking host during the read, and SHALL send the login address in no plain HTTP request.

#### Scenario: Readable page
- **WHEN** a run reads an entry through a fresh login address that leads to the posting page
- **THEN** the run stores the posting with the page's text and the entry's cleaned link as its only link

#### Scenario: Two entries
- **WHEN** a run reads two entries through their login addresses
- **THEN** the run starts a browser of its own for each read, and the second browser carries no cookie of the first

#### Scenario: Host on the login-wall list
- **WHEN** the entry's host is on the login-wall list and the run holds a login address for the entry
- **THEN** the run reads the entry through the login address

#### Scenario: No request to the tracking host
- **WHEN** the posting page of a read through a login address requests a listed tracking host, directly or through a redirect
- **THEN** the browser sends no request to the tracking host

#### Scenario: Stored link already in the pool
- **WHEN** a stored posting already holds an entry's link, and the run holds a login address for that entry
- **THEN** the run answers the entry as a duplicate by link and does not request the login address

### Requirement: Outcome of the read through the login address
The run SHALL accept a read through a login address only when the read's final address equals the entry's link. The run SHALL clean the final address like a link from a mail before it compares the two. The run SHALL take no text from a read that fails or ends on another address, and SHALL then read the entry like an entry without a login address.

#### Scenario: Expired login address
- **WHEN** the read through a login address ends on the platform's sign-in page
- **THEN** the run stores no text of the sign-in page, the attempts list the read with the reason that it ended on another address, and the ladder reads the entry's link

### Requirement: Attempt of the read through the login address
The run SHALL record a read through a login address as an attempt with the entry's link and a fixed reason. The app SHALL ignore this attempt when it judges whether the link is gone, unless the attempt reports a closed page.

#### Scenario: Expired login address answers 404
- **WHEN** the read through a login address answers 404 and the entry's link answers 200 without posting text
- **THEN** the entry does not end as closed

### Requirement: Personal page parts cut by host rules
A cut rule names one part of a page's text: the text from the rule's start marker through its end marker, or to the end of the text when the rule has no end marker. The app SHALL remove each part that the cut rules of the page's host name. The app SHALL remove the parts before the content guard, the intake model or the data repository receives the text. A rule SHALL cut nothing when the text holds no start marker, or holds no end marker after the start marker.

#### Scenario: Both personal parts
- **WHEN** a read page of a host with two cut rules holds a fit section between two markers and a trailing block from a third marker on
- **THEN** the stored text, the content guard's input and the intake model's input hold neither part, and hold the text around them

#### Scenario: Start marker missing
- **WHEN** a read page of a host with a cut rule does not hold the rule's start marker
- **THEN** the app stores the page's text uncut

#### Scenario: End marker missing
- **WHEN** a read page holds a rule's start marker but not its end marker after it
- **THEN** that rule cuts nothing

#### Scenario: Too little text after the cut
- **WHEN** the text left after the cut is shorter than 600 characters
- **THEN** the read reports that the page holds no posting text

### Requirement: Cut rule matching
The app SHALL match a cut rule's markers regardless of case. Each rule SHALL cut the first part it names. The app SHALL apply the rules of a host in the policy pack's order. Each rule SHALL work on the text that remains after the earlier rules.

#### Scenario: Marker in other case
- **WHEN** a page holds a rule's start marker in upper case and the rule names it in lower case
- **THEN** the rule cuts its part

#### Scenario: Two rules in order
- **WHEN** the first rule of a host cuts a part that holds the second rule's start marker
- **THEN** the second rule cuts nothing from that part

### Requirement: Redirects of the read through the login address
The run SHALL follow a redirect to an address on the host of the entry's link during a read through a login address, also when the address carries personal parameters. The run SHALL follow a redirect to another host only when its address has no query parameter beyond those that identify a posting. The run SHALL refuse a listed tracking host, a closed rule's redirect marker and a non-public address before it applies this rule.

#### Scenario: Login read redirect on the entry's host
- **WHEN** the read through a login address redirects to an address with parameters on the host of the entry's link
- **THEN** the run follows the redirect

#### Scenario: Login read redirect to another host
- **WHEN** the read through a login address redirects to an address with a token on another host
- **THEN** the run never requests that address, and reads the entry like an entry without a login address

#### Scenario: Login read redirect to another host without personal parameters
- **WHEN** the read through a login address redirects to an address on another host, and the address's only query parameter identifies a posting
- **THEN** the run follows the redirect

#### Scenario: Login read redirect to a subdomain
- **WHEN** the read through a login address redirects to an address with a token on a subdomain of the entry's host
- **THEN** the run never requests that address

#### Scenario: Page resource redirected to another host with a token
- **WHEN** a resource of the page read through a login address redirects to an address with a token on another host
- **THEN** the run never requests that address, and the read continues

### Requirement: Documents of another host in a read through the login address
The run SHALL load no frame and no popup of another host during a read through a login address. The run SHALL open a navigation of the page itself to another host without a referrer.

#### Scenario: Frame or popup of another host
- **WHEN** the page read through a login address embeds a frame or opens a popup on another host, directly or through a redirect from its own host
- **THEN** the run never requests the document of that frame or popup on the other host

#### Scenario: Frame of the entry's host
- **WHEN** the page read through a login address embeds a frame on the host of the entry's link
- **THEN** the run loads the frame

#### Scenario: Page leaves for another host
- **WHEN** a script of the page read through a login address navigates the page to an address on another host that the redirect rule allows
- **THEN** the request to the other host carries no `Referer` header, and the document there reads no referrer

### Requirement: Links of a page on a host with a cut rule
The intake loop SHALL give the content guard and the intake model no link of a page on a host that a cut rule names.

#### Scenario: Link inside a personal part
- **WHEN** the intake loop reads a page of a host with a cut rule, and the part that the rule removes holds a link
- **THEN** the content guard's input and the intake model's input hold neither the link's text nor its address

#### Scenario: Page without the rule's markers
- **WHEN** the intake loop reads a page of a host with a cut rule, and the page holds no marker of the rule
- **THEN** the intake model's input lists no link of the page

#### Scenario: Page of a host without a cut rule
- **WHEN** the intake loop reads a page of a host that no cut rule names
- **THEN** the intake model's input lists the page's links

## MODIFIED Requirements

### Requirement: Retry, fallback and alternative source
When a fetch fails or yields no posting text, the system SHALL retry, then try fallback strategies, then look for an alternative source of the same posting, within a bounded number of attempts.

#### Scenario: Alternative source found
- **WHEN** the original URL is unreachable and the same posting is available at another URL
- **THEN** the stored posting uses the alternative URL's text and records both URLs

#### Scenario: Login-walled host
- **WHEN** the URL belongs to a host in the configured login-wall list and the run holds no login address for it
- **THEN** the system does not fetch that URL and looks for an alternative source directly

#### Scenario: Attempts exhausted
- **WHEN** all attempts fail
- **THEN** no posting is stored
- **AND** the user sees which attempts were made and is offered pasted text or PDF instead

### Requirement: Links from a mail carry no personal parameters
The system SHALL remove the personal parameters of a link from a mail before it shows, stores or logs the link. The system SHALL remove personal parameters before a fetch, except for a preview request to a listed tracking host and for the read through a held login address. The system SHALL rebuild a link that a fixed rule reads from the posting's ID, without a query. Any other link SHALL keep only the query parameters whose name identifies a posting, and a fragment only when it is a hash route holding no `=`. The system SHALL follow a redirect outside these two exceptions only to an address with no query parameter beyond those. The system SHALL check the address before it requests it, also when a fixed rule reads that address. The system SHALL end a redirect as a closed page before that check when a closed rule's redirect marker matches the redirect's address.

#### Scenario: Link with a login token
- **WHEN** a LinkedIn alert links a job through a tracking path with a one-time login token in its query
- **THEN** the entry's link is the plain address of that LinkedIn job page, without a query

#### Scenario: Other sender's link
- **WHEN** a link the model found carries a job ID parameter, a session token and a tracking parameter
- **THEN** the entry's link keeps the job ID parameter only

#### Scenario: Redirect target with a token
- **WHEN** an added entry's link redirects to an address that carries a token in its query, and the run reads the entry without a login address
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

### Requirement: Tracking link confidentiality
The backend SHALL confine raw tracking addresses and login addresses to transient memory and to requests to their own hosts. The backend SHALL exclude them and personal destination parameters from responses, check state, run state, attempts, persistence, logs, errors, model input and traces.

#### Scenario: Transport failure
- **WHEN** an HTTP error includes the requested address
- **THEN** diagnostics expose at most the error type and the row reports a fixed reason

#### Scenario: Browser failure in a read through a login address
- **WHEN** the browser fails during a read through a login address with a message that names the address
- **THEN** the run state, „Offene Links“ and the logs report a fixed reason without the message

#### Scenario: Page requests to another host
- **WHEN** the page read through a login address loads a resource from another host, directly or through a redirect from its own host
- **THEN** no request to the other host carries a `Referer` header

#### Scenario: Report or ping of the browser
- **WHEN** the page read through a login address makes the browser send a CSP violation report to a `report-uri` address or a hyperlink ping, which name the page's address
- **THEN** the run sends neither, to no host

#### Scenario: No trace of the chain
- **WHEN** a run reads a fictional posting through a login address whose chain carries marker parameters
- **THEN** no stored file, API answer, log record or model input holds the login address or any parameter of the chain

### Requirement: Destination identity
The app SHALL use the cleaned target for duplicate, settlement and login-wall checks, mailbox offers and finish validation, runs and „Offene Links“. The preview SHALL not mark an entry as login-walled while the app holds a login address for it.

#### Scenario: Login wall
- **WHEN** a new destination belongs to a login-walled host and the app holds no login address for it
- **THEN** the view leaves it unselected and intake uses the existing login-wall search path if selected

#### Scenario: Login wall with a login address
- **WHEN** a new destination belongs to a login-walled host and the app holds a login address for it
- **THEN** the preview does not mark it as login-walled, and the view preselects it
