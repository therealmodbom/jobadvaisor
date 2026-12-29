# posting-intake Specification

## Purpose
Turns a job posting supplied as a link, pasted text or a PDF, or listed in a job alert mail, into a stored, schema-valid posting that triage can score.

## Requirements

### Requirement: Input forms
The system SHALL accept a posting as a URL, as pasted text, or as an uploaded PDF, and SHALL store the result as a posting in the data repository. It SHALL accept several URLs in one submission and process each on its own. It SHALL also accept a job alert mail, find the postings it lists, and add the ones the user chooses.

#### Scenario: Pasted text
- **WHEN** the user submits pasted posting text
- **THEN** a posting with that text and source type "text" is stored

#### Scenario: PDF upload
- **WHEN** the user uploads a PDF of a posting
- **THEN** a posting with the extracted text and source type "pdf" is stored

#### Scenario: Link
- **WHEN** the user submits a URL to a posting page
- **THEN** a posting with the page's posting text, the URL and source type "url" is stored

#### Scenario: Several links
- **WHEN** the user submits three URLs in one submission and the second one fails
- **THEN** the first and third are stored, and the answer gives the outcome of each URL: stored, duplicate of a stored posting, closed with its attempts, or failed with its attempts

#### Scenario: Alert mail
- **WHEN** the user submits a job alert mail that lists three new postings, adds all three, and the app can read each posting's page
- **THEN** three postings with source type "url" are stored, each with its entry's cleaned link

### Requirement: Posting fields filled
Every stored posting SHALL carry a title, a company and a location, each either a value or an explicit "unknown". The user SHALL be able to correct them, and a correction SHALL be stored on the posting.

#### Scenario: Fields from pasted text
- **WHEN** the user submits pasted posting text that names the role, the employer and the place of work
- **THEN** the stored posting carries those three values

#### Scenario: Partial structured data
- **WHEN** a source supplies the title and location but no company
- **THEN** the stored posting keeps the supplied title and location and carries a company determined from the posting text, or "unknown"

#### Scenario: Correction
- **WHEN** the user corrects the company of a stored posting
- **THEN** the posting carries the corrected company, and later triage runs use it

### Requirement: Bundesagentur für Arbeit job postings
The system SHALL retrieve a posting linked from the Bundesagentur für Arbeit job board through the job board's job-detail interface, including title, company, locations and the full description. When that retrieval fails, it SHALL continue with the general fetch.

#### Scenario: Job board link
- **WHEN** the user submits a job detail URL from the Bundesagentur für Arbeit job board
- **THEN** the stored posting carries the description, title, company and locations from the job-detail interface

#### Scenario: Interface unavailable
- **WHEN** the job-detail interface does not return the posting
- **THEN** the system fetches the URL like any other link

### Requirement: Script-rendered pages captured
The system SHALL capture postings whose text appears only after client-side scripts run.

#### Scenario: Script-rendered posting
- **WHEN** a posting page renders its text only after scripts run
- **THEN** the stored posting contains that rendered text

### Requirement: Retry, fallback and alternative source
When a fetch fails or yields no posting text, the system SHALL retry, then try fallback strategies, then look for an alternative source of the same posting, within a bounded number of attempts. An alert run SHALL store the entry's mail text instead of looking for an alternative source, as „Posting stored from the mail text“ states.

#### Scenario: Alternative source found
- **WHEN** the original URL is unreachable and the same posting is available at another URL
- **THEN** the stored posting uses the alternative URL's text and records both URLs

#### Scenario: Login-walled host
- **WHEN** the URL belongs to a host in the configured login-wall list and the run holds no login address for it
- **THEN** the system does not fetch that URL and looks for an alternative source directly

#### Scenario: Attempts exhausted
- **WHEN** all attempts fail and the entry has no usable mail text
- **THEN** no posting is stored
- **AND** the user sees which attempts were made and is offered pasted text or PDF instead

### Requirement: Untrusted content screened
Posting text, the text of a job alert mail, and any other third-party text a tool returns, is untrusted content. The system SHALL treat it as data in every model call, SHALL NOT give any model-facing tool the ability to change user data beyond recording a screening result, and, when a screening classifier is configured, SHALL screen it for instructions addressed to an AI system and for dangerous content before it is stored or passed to any model, whichever role calls the tool. The user SHALL see whether screening is on.

#### Scenario: Injected instruction in a posting
- **WHEN** a submitted posting contains an instruction addressed to an AI system
- **THEN** the posting is stored flagged, with the categories that fired
- **AND** the user sees the flag and can release the posting

#### Scenario: Injected instruction in a fetched page during the intake loop
- **WHEN** a page the intake loop fetches contains an instruction addressed to an AI system
- **THEN** that page's text does not reach the loop's model
- **AND** the loop continues with its remaining options

#### Scenario: Injected instruction in text the conversational agent retrieves
- **WHEN** the conversational agent fetches a page or researches a company and the returned text contains an instruction addressed to an AI system
- **THEN** that text does not reach the agent's model

#### Scenario: Injected instruction in an alert mail
- **WHEN** a classifier is configured, and an alert mail that no fixed rule reads contains an instruction addressed to an AI system
- **THEN** the mail's text does not reach the model, no posting is found in it, and the user is told that the content guard held the mail

#### Scenario: Unscreened stored posting read through a tool
- **WHEN** a tool returns the text of a stored posting the content guard never checked
- **THEN** with a classifier configured, the text is screened first and the result is recorded in the posting
- **AND** with no classifier configured, the text does not reach the model

#### Scenario: Screening not configured
- **WHEN** no screening classifier is configured
- **THEN** postings are stored unscreened, the structural defenses still apply, and the user is told that screening is off

### Requirement: Duplicate detection
The system SHALL detect a posting that is already stored, by URL or by near-identical text, and SHALL NOT store it twice. The app SHALL compare by URL only when it stores a mail text or replaces one by the full text. A LinkedIn job page SHALL count as the same URL by its job ID, in each of these forms: `/jobs/view/<id>`, `/comm/jobs/view/<id>`, `/jobs/view/<slug>-<id>` and a `currentJobId=<id>` parameter on a `/jobs/` path.

#### Scenario: Same URL again
- **WHEN** the user submits a URL that is already stored
- **THEN** the existing posting is returned and no new posting is created

#### Scenario: LinkedIn job by its ID
- **WHEN** a stored posting has the address `https://www.linkedin.com/jobs/view/<id>`, and a submitted link is `/comm/jobs/view/<id>/` with tracking parameters
- **THEN** the submitted link counts as that stored posting, before any page is fetched

### Requirement: Import from a job list
The system SHALL import postings, on request, from a job list the user keeps elsewhere. The user uploads the list, a Markdown file, in the web UI; no terminal command or script is needed, and the upload is not stored. The system SHALL know no particular list layout: every table in the file that has a column of http(s) links is an entry table, one entry per row, and all other text and tables are ignored. Before an import starts, the user confirms an import mapping: which column holds an entry's status, which application status (open, "in Arbeit", "wartet auf Antwort", "im Auswahlverfahren", "abgelehnt" or "erledigt") or "überspringen" each of that column's values means, and, optionally, which column holds the user's own assessment of the entry. The mapping SHALL be stored in the data repository and offered prefilled for the next import. Every entry's table (the heading above it), assessment and status SHALL be stored with the posting as an origin mark, and SHALL NOT count as a rating, as a label or as a training example. The application status SHALL be derived from the entry's status through the mapping, not from its table; a value the mapping does not name gives open. Each entry's URL SHALL go through the normal intake, so duplicates, field filling and the content guard apply. A link added to a posting for a duplicate by text SHALL NOT count as one of its links for the origin mark and the status discrepancy.

#### Scenario: Mapping proposed
- **WHEN** the user uploads a list
- **THEN** the system names the entry tables it found, their columns and the distinct values of the status column, with the stored mapping filled in where it applies

#### Scenario: Origin mark kept
- **WHEN** an entry under the heading "Abgeschlossen" with the status "Absage", which the mapping gives as "abgelehnt", is imported
- **THEN** the stored posting carries the table, the assessment and the status as its origin mark, has the application status "abgelehnt" and has no label

#### Scenario: Value mapped to a new status
- **WHEN** an entry with the status "Unterlagen in Vorbereitung", which the mapping gives as "in Arbeit", is imported
- **THEN** the stored posting has the application status "in Arbeit"

#### Scenario: Stored mapping without the new statuses
- **WHEN** the data repository holds a mapping stored before this change, with values mapped to "beworben" and "erledigt"
- **THEN** the mapping loads unchanged, and those values give "wartet auf Antwort" and "erledigt"

#### Scenario: Value without mapping
- **WHEN** an entry has a status the mapping does not name
- **THEN** its application status is open

#### Scenario: Duplicate
- **WHEN** an entry's URL matches a stored posting
- **THEN** the existing posting gains the origin mark, no second posting is stored, and its application status stays as it is

#### Scenario: Posting found through another link
- **WHEN** the intake leads an entry to a stored posting that already has an origin mark, not by the same posting text, and the entry's listed link is not one of the links that posting was stored with (for example the intake found another page for a link it could not read, or the listed link was added to it for a similar text)
- **THEN** the posting keeps its origin mark, and the import names no status discrepancy for it

#### Scenario: Added link imported again
- **WHEN** an entry's link was added to a stored posting with an origin mark for the same or a similar text, and the same list is imported again
- **THEN** the posting keeps its origin mark, and the import names no status discrepancy for it, since it now finds the entry by a link the posting was not stored with

#### Scenario: Status differs from the list
- **WHEN** an entry matches a stored posting by its listed link or by the same posting text (a merely similar text is no match here, since it may be another posting), the entry has a status, and that status gives an application status other than the posting's
- **THEN** the posting keeps its application status, and the import names it as a status discrepancy with both statuses, so the user decides which one applies

#### Scenario: Other content ignored
- **WHEN** the file holds text, or tables without a link column, such as notes or a log
- **THEN** the import reads no entries from them

### Requirement: Closed postings are not imported
The import SHALL skip an entry that is no longer available: the mapping gives its status as "überspringen", or its listed link is a closed page („Closed page at intake“), in which case the intake SHALL NOT look for the posting elsewhere. It SHALL store no posting content for a skipped entry. The report SHALL count the entries per outcome and SHALL list every entry it did not import (skipped by status, link gone or failed) with the text of its row, its link and the reason, so the user can follow it up.

#### Scenario: Status says skip
- **WHEN** an entry's status is mapped to "überspringen"
- **THEN** no posting is stored, the report counts it as skipped by status and lists it

#### Scenario: Link answers gone
- **WHEN** an entry's listed link answers "gone" (HTTP 404 or 410) to every request
- **THEN** the intake does not look for the posting at another source, no posting is stored, the report counts it as skipped, link gone, and lists it

#### Scenario: Link redirects to a closed marker
- **WHEN** an entry's listed link redirects to an address containing "trk=expired_jd_redirect"
- **THEN** no posting is stored, the report counts it as skipped, link gone, and lists it

#### Scenario: Temporary failure
- **WHEN** an entry's URL fails for a reason other than gone (for example a timeout)
- **THEN** the report counts it as failed, not as skipped, and lists it with the reason, so the user can retry

#### Scenario: Gone answer disputed
- **WHEN** an entry's listed link answers HTTP 404 once and HTTP 429 to the other requests
- **THEN** the intake looks for the posting at another source as for any failed link, and unless one yields it, the report counts the entry as failed, not as skipped, and lists it

### Requirement: LinkedIn page cut to the posting body
For a posting fetched from a LinkedIn page, the system SHALL store as the posting text only the posting's description, its criteria block (such as seniority level and employment type) and, when the page shows one, the pay range the employer provides, and SHALL NOT store the sign-in and "join" prompts, the lists of similar jobs and job titles, or the page footer. The title, company and location shown in the page's header SHALL be supplied as the posting's fields, since they are no longer part of the stored text. A description found on the page SHALL be stored whatever its length. When the page has no recognisable description, the system SHALL treat it like any other page and store its visible text.

#### Scenario: LinkedIn guest page
- **WHEN** the user submits the URL of a LinkedIn job page whose guest view holds a header, a description, a criteria block, a "Similar jobs" list and a sign-in footer
- **THEN** the stored text contains the description and the criteria block
- **AND** it contains no sign-in prompt, no similar-job title and no footer text

#### Scenario: Pay range provided by the employer
- **WHEN** the page also shows a pay range box that names the employer as its source
- **THEN** the stored text contains that box's wording and figures
- **AND** a page without such a box stores no pay range

#### Scenario: Fields from the page header
- **WHEN** the same page is stored
- **THEN** the posting carries the header's title, company and location as its fields
- **AND** a correction by the user still replaces them

#### Scenario: Short description
- **WHEN** a LinkedIn page holds a description of only a few sentences
- **THEN** the stored text is that description and the criteria block, without similar-job or sign-in text

#### Scenario: LinkedIn page without a recognisable description
- **WHEN** a LinkedIn page yields no description
- **THEN** the stored text is the page's visible text, as for any other page

#### Scenario: Stored postings from before the cut
- **WHEN** the user runs the one-off repair on a data repository that holds LinkedIn postings stored whole
- **THEN** each text with the known whole-page layout is reduced to the description and the criteria block, without fetching the page again, and its title, company and location are unchanged
- **AND** each text that does not have that layout is left unchanged and listed in the repair's report
- **AND** scores and extracted features computed on the longer text are recomputed only on the user's request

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

### Requirement: Only posting links from a mail
The system SHALL offer only absolute http(s) links on public hosts from a mail: no other scheme, relative link, `localhost`, single-label host or private or reserved IP address. Before the model reads a mail, links whose text or address names unsubscribing, settings, a search, a profile, help, privacy, an imprint or a browser version of the mail SHALL be removed. When no link is left, nothing SHALL be found, and neither the content guard nor the model SHALL be called.

#### Scenario: Mail without postings
- **WHEN** a mail from an unknown sender links only to its settings, a search page, an unsubscribe page and a browser version of itself
- **THEN** no entry is returned, and no classifier or model is called

#### Scenario: Private address
- **WHEN** a mail links to `http://localhost:8000/job/1` and to `http://192.168.1.10/job/2`
- **THEN** neither link is offered

### Requirement: Known senders read without a model
The system SHALL read three kinds of alert mail by fixed rules on the shape of their links, without a model call: LinkedIn job links, Bundesagentur für Arbeit job-detail links, and career-site links with the path `/job/<title>/<number>` and a `refid` parameter on any host. A mail with no link a rule reads SHALL be read by the intake model, unless the content guard holds it or no screening classifier is configured.
#### Scenario: Known sender
- **WHEN** the user submits a LinkedIn job alert mail
- **THEN** its postings are returned and no model is called

#### Scenario: Other sender
- **WHEN** a classifier is configured, and the user submits an alert mail whose links no fixed rule reads
- **THEN** the intake model finds its postings

#### Scenario: Other sender with screening off
- **WHEN** no classifier is configured, and the user submits an alert mail whose links no fixed rule reads
- **THEN** no model is called, no posting is found, and the user is told that only known senders can be read while screening is off

#### Scenario: Classifier fails
- **WHEN** the classifier fails while screening a mail whose links no fixed rule reads
- **THEN** no model is called, and the user is told that the screening failed and can retry

### Requirement: Links a rule did not read are named
When a fixed rule reads a mail, the system SHALL name each host of the other links it kept and did not read, with the number of those links, so a paste of several senders' mails does not lose postings without notice.

#### Scenario: Two senders in one paste
- **WHEN** the user submits one paste holding a LinkedIn alert and the alert of a sender no rule reads
- **THEN** the LinkedIn postings are returned, no model is called, and the answer names the other sender's host as not read

#### Scenario: Unread link on a host a rule read
- **WHEN** a mail holds a career-site job link a rule reads and a link to a second posting on the same host under a path no rule reads
- **THEN** the first posting is returned, and the answer names that host with the number of links it did not read

### Requirement: Record of how each mail was read
Per mail, the system SHALL record which rule read it, or that the model did, or why no model read it, with the hosts of its links and the number of entries, outside the data repository. The record SHALL NOT hold a link's path or query, a title, or the mail's text.

#### Scenario: Record per mail
- **WHEN** a mail has been read
- **THEN** the record names the rule or the model and the hosts of the mail's links, and holds no path, query, title or mail text

### Requirement: The model sees no link targets
When the model reads a mail, it SHALL receive the mail's visible text in numbered lines with each link marked by a number, its text, and its host and path, and SHALL answer with link numbers, titles and line numbers. The model SHALL NOT receive any query, whether in a link, in a URL printed in the text, or in a link's text. A path segment that looks like a token SHALL be masked. A number the mail does not hold SHALL be dropped, and no URL the model writes SHALL be used.

#### Scenario: Invented link
- **WHEN** the model's answer names a link number the mail does not hold, or writes out a URL
- **THEN** no entry is returned for it

#### Scenario: Tokens kept from the model
- **WHEN** a link in the mail carries a login token in its query, and the mail prints the same URL in its text and in a link's text
- **THEN** the model's input does not contain the token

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

### Requirement: Chosen entries added in the background
The system SHALL add the entries the user chooses from a mail in a background run, one after the other, each through the normal intake of a link, so the fetch ladder, the intake loop, duplicate detection, the content guard and field filling apply. While the run goes on, the system SHALL report the state of each entry. When an entry ends, it SHALL report its outcome: stored, completed, duplicate of a stored posting, closed with its attempts, or failed with its attempts or its reason, and it SHALL count as done. A failed or closed entry SHALL NOT stop the others.

#### Scenario: One entry fails
- **WHEN** the user adds three entries and the second one cannot be read
- **THEN** the first and third are stored, and the second is reported as failed with its attempts

#### Scenario: Entry stored meanwhile
- **WHEN** a chosen entry was stored by another way after the mail was read
- **THEN** it is reported as a duplicate, and no second posting is stored

#### Scenario: Entry whose text is stored under another link
- **WHEN** a chosen entry's link is new, and the posting text its page yields matches a stored posting
- **THEN** it is reported as a duplicate by text, naming that posting, and nothing new is stored

#### Scenario: Closed entry counts as done
- **WHEN** the user adds two entries and the first is reported as closed
- **THEN** the run counts it as done, and the second is added

### Requirement: A text duplicate stored anyway on request
The system SHALL, when the user explicitly asks for it for a link reported as a duplicate by text, from an alert run entry or a single add, fetch the link again and store it as a new posting despite the matching text. Each link of the new posting SHALL then leave every stored posting it was added to, whose availability stays as it is. The system SHALL NOT do so for a link a stored posting was stored with: such a link is never stored again.

#### Scenario: Stored anyway
- **WHEN** an entry was reported as a duplicate by text, its link was added to the stored posting, and the user asks to store it anyway
- **THEN** a new posting with that entry's link and text is stored, the stored posting no longer holds the link, and its availability, title, company, location and text stay as they are

#### Scenario: Stored anyway from a single add
- **WHEN** a single add of a link ended as a duplicate by text, and the user asks to store it anyway
- **THEN** a new posting with that link and its text is stored, and the stored posting no longer holds the link

#### Scenario: Link duplicate cannot be forced
- **WHEN** a request asks to store a link anyway that a stored posting was stored with
- **THEN** the existing posting is reported as a duplicate by link, and nothing new is stored

### Requirement: One alert run at a time
The system SHALL compute one alert-mail run at a time, and SHALL refuse to start another while one computes, naming the run that computes so the client can follow it. A run's state SHALL live in memory only, so a restart forgets it.

#### Scenario: Second run
- **WHEN** the user starts a run while another alert-mail run computes
- **THEN** the second run is refused, and the answer names the run that computes

#### Scenario: Restart
- **WHEN** the application restarts during a run
- **THEN** the run's state is gone, and entries already stored count as duplicates when the mail is added again

### Requirement: Closed page at intake
Intake of a link SHALL treat its page as closed when the link redirects to an address a closed rule's redirect marker matches, shows a page that a closed rule's page text marker matches and that holds no posting text, or answers HTTP 404 or 410 and no other attempt on the link disputes that answer („Disputed gone answer“). It SHALL store nothing from a closed page and SHALL NOT request an address a redirect marker matches.

#### Scenario: Expired LinkedIn link
- **WHEN** the user submits a LinkedIn link that redirects to an address containing "trk=expired_jd_redirect"
- **THEN** the search page behind the redirect is never requested, and nothing from it is stored

#### Scenario: Short closed notice
- **WHEN** a submitted link shows only a short notice that a closed rule's page text marker matches, and no posting text
- **THEN** nothing from the page is stored

#### Scenario: Gone on every request
- **WHEN** a submitted link answers HTTP 404 to the plain and to the rendered fetch, no other source holds the posting, and the further pages the intake loop fetched hold no posting text
- **THEN** the outcome is closed

### Requirement: Closed when no other source holds the posting
After a closed page, intake of a single link, several links or an alert mail entry SHALL look for the posting at another source, as for any failed link. When no other source yields it, the outcome SHALL be closed, not failed, with its attempts.

#### Scenario: Gone link found elsewhere
- **WHEN** the user submits a link that answers HTTP 404, and the same posting is available at another URL
- **THEN** the stored posting uses the other URL's text and records both URLs

#### Scenario: Expired link, no other source
- **WHEN** the user submits a LinkedIn link that redirects to an address containing "trk=expired_jd_redirect", and no other source holds the posting
- **THEN** no posting is stored, and the outcome is closed with its attempts

#### Scenario: Expired link from an alert mail
- **WHEN** an alert mail entry the user adds redirects to an address containing "trk=expired_jd_redirect", and no other source holds the posting
- **THEN** the run reports the entry as closed, not as failed

### Requirement: Closed page text stored as closed
When the page of a submitted link holds the posting text and a closed rule's page text marker matches it, intake SHALL store the posting with the availability closed, set by a check at the time of intake.

#### Scenario: Posting already filled
- **WHEN** the user submits a link whose page holds the posting text and a phrase a closed rule's page text marker names for that host
- **THEN** the posting is stored, closed, and the pool lists it under „Stelle geschlossen“ and not under „Offen“

### Requirement: Posting read from a link stored as available
When intake of a link stores the posting text it read from a page, and no closed rule's page text marker matches it, intake SHALL store the posting with the availability available, set by a check at the time of intake. This SHALL hold for a single link, several links, an alert mail entry and a list import, also when the text came from another source than the submitted link. A posting added as pasted text or a PDF SHALL be stored never checked.

#### Scenario: Link stored as available
- **WHEN** the user adds a link from an alert mail and its page holds the posting
- **THEN** the posting is stored as available, set by a check at the time it was added

#### Scenario: Pasted text never checked
- **WHEN** the user adds a posting as pasted text
- **THEN** it is stored never checked

### Requirement: A deleted posting is no duplicate
After a posting is deleted, its links and its text SHALL no longer count as stored. Submitting the same link again SHALL store a fresh posting.

#### Scenario: Same link after a delete
- **WHEN** the user deletes a posting and then submits its link again
- **THEN** a new posting is stored, unrated and without a score, and no duplicate is reported

### Requirement: Mailbox over IMAP with TLS
The system SHALL read job alert mails from one IMAP mailbox given by host, port and user, with the stored password. Every connection SHALL use TLS with the server certificate verified, and the system SHALL never send the password over a connection without TLS. A connection attempt SHALL give up after 30 seconds.

#### Scenario: Certificate not trusted
- **WHEN** the configured server presents a certificate that does not verify for its host
- **THEN** no login is attempted, and the answer says that the server's certificate is not trusted

#### Scenario: Server does not answer
- **WHEN** the configured server does not answer within 30 seconds
- **THEN** the attempt ends, and the answer says that the server is not reachable

#### Scenario: Port without TLS
- **WHEN** the configured port answers without TLS
- **THEN** no login is attempted, and the answer names a connection problem without any text from the server

### Requirement: Mailbox folders listed
After a successful login, the system SHALL list the account's folders that can hold mails, by their readable names, and leave out folders the server marks as not selectable. It SHALL mark each folder the server flags as trash, junk, sent, drafts, all mails, flagged or important as a system folder.

#### Scenario: Folders of an account
- **WHEN** the user connects to an account with the folders „Posteingang“, „Jobs“ and a trash folder the server flags as trash
- **THEN** the answer lists all three, and only the trash folder is marked as a system folder

#### Scenario: Folder name outside ASCII
- **WHEN** an account holds a folder named „Entwürfe“
- **THEN** the list shows it as „Entwürfe“

#### Scenario: Parent folder that holds no mails
- **WHEN** the server lists a folder marked as not selectable
- **THEN** the list leaves it out, and no check tries to open it

### Requirement: Folders a check searches
A check SHALL search every listed folder that exists at the time of the check except system folders when the user chose all folders, or exactly the folders the user chose otherwise. A chosen folder that no longer exists SHALL be skipped and named in the check's result.

#### Scenario: Folder created later
- **WHEN** the user chose all folders and later creates the folder „Jobs 2027“
- **THEN** the next check searches „Jobs 2027“ too

#### Scenario: Server without folder flags
- **WHEN** the server flags no folder as a system folder and the user chose all folders
- **THEN** every listed folder is searched

#### Scenario: Chosen folder deleted
- **WHEN** a chosen folder was deleted on the server
- **THEN** the check searches the other chosen folders and names the missing one

### Requirement: One mail read once per check
A mail that appears in several searched folders SHALL be read once per check, recognised by its message ID.

#### Scenario: Mail in two folders
- **WHEN** the same mail is in „Posteingang“ and in a chosen folder „Alle Nachrichten“
- **THEN** the check reads it once, and its entries appear once

### Requirement: The mailbox is read only
A check SHALL open each folder read-only and SHALL fetch mails without setting any flag. It SHALL never move, copy, delete or flag a mail.

#### Scenario: Unread mail stays unread
- **WHEN** a check reads a mail that was unread on the server
- **THEN** the mail is still unread on the server after the check

### Requirement: Mails from the start date on
A check SHALL consider only mails received on or after the start date set before the first check. The start date SHALL be stored when a check first logs in successfully, and SHALL change only when the account changes.

#### Scenario: Older mail
- **WHEN** the start date is 24 October and a searched folder holds a mail received on 20 October
- **THEN** no check reads that mail

#### Scenario: Start date after several checks
- **WHEN** the user has run three checks on the same account
- **THEN** the start date is still the one set before the first check

#### Scenario: First check fails at login
- **WHEN** the first check fails because the server refuses the login
- **THEN** no start date is stored, and the next check asks for one again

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

### Requirement: Mails waiting for screening
A mail that no model read because screening is off SHALL be named in the check's result as not read. Later checks SHALL skip it while screening stays off, and the first check after screening is turned on SHALL read it.

#### Scenario: Screening off
- **WHEN** no classifier is configured and a check reads a mail from a sender without a fixed rule
- **THEN** the result names it as not read while screening is off, and the next check does not read it again

#### Scenario: Screening turned on
- **WHEN** a classifier is configured after such a check
- **THEN** the next check reads that mail

### Requirement: Handled mails are skipped
A check SHALL skip every handled mail. A handled mail that carries a message ID SHALL stay handled after the server renumbered its folder, and when it was moved to another searched folder.

#### Scenario: Next check
- **WHEN** the user finished the pick list of a check, the run stored every chosen entry, and the user runs another check
- **THEN** the mails of the first check are not read again

#### Scenario: Mail moved
- **WHEN** a handled mail with a message ID is moved from „Posteingang“ to „Jobs“ and both are searched
- **THEN** the next check does not read it

#### Scenario: Folder renumbered
- **WHEN** the server renumbers a searched folder
- **THEN** the handled mails in it that carry a message ID are not read again

### Requirement: Each mail through the finder
A check SHALL pass each unhandled mail to the same finder as a pasted mail, with the mail's HTML part, or its plain-text part when the HTML part is missing or blank. The fixed rules, the content guard, the model and the record of how each mail was read SHALL apply unchanged.

#### Scenario: Known sender
- **WHEN** a check reads a LinkedIn job alert mail
- **THEN** its postings are found and no model is called

#### Scenario: Mail held by the content guard
- **WHEN** the content guard flags a mail a check reads
- **THEN** no model reads it, and the check's result names it as held with no entry

#### Scenario: Blank HTML part
- **WHEN** a mail has an empty HTML part and a plain-text part with posting URLs
- **THEN** the finder reads the plain-text part

### Requirement: Oversized mails offered unread
A mail whose HTML and plain-text parts together hold more than 2,000,000 characters SHALL NOT be read by the check; attachments SHALL NOT count. The check SHALL offer it in the pick list unread and not selected.

#### Scenario: Oversized mail
- **WHEN** a mail's HTML part holds more than 2,000,000 characters
- **THEN** the check does not read it and offers it in the pick list as too large, not selected

#### Scenario: Large attachment
- **WHEN** a mail carries a 10 MB attachment and an HTML part of 80,000 characters
- **THEN** the check reads it like any other mail

### Requirement: Oversized mail read on request
When the user selects an oversized mail, the system SHALL read it like any other mail and offer its entries. Finishing the pick list SHALL count an oversized mail that was not read as handled whether or not the user selected it, unless reading it on request failed; one that was read SHALL count as handled like any other mail („Handled mails“). While it is being read, the pick list SHALL NOT be finished, and no new check SHALL replace it.

#### Scenario: Oversized mail read on request
- **WHEN** the user selects an oversized mail in the pick list
- **THEN** the system reads it, and its entries appear in the pick list like those of any other mail

#### Scenario: Oversized mail left out
- **WHEN** the user finishes the pick list without selecting an oversized mail
- **THEN** that mail counts as handled, and no later check offers it

#### Scenario: Reading on request failed
- **WHEN** reading an oversized mail on request fails
- **THEN** the pick list names the failure, and the mail does not count as handled when the pick list is finished

#### Scenario: Finish during a read
- **WHEN** an oversized mail is being read on request and the pick list is finished from another tab
- **THEN** the finish is refused, and no mail counts as handled until the read has ended

### Requirement: Mails per check limited
A check SHALL read at most the number of mails set for the mailbox, oldest first, and SHALL say how many unhandled mails remain for the next check. The number SHALL be a whole number from 1 to 1000, 200 when the user has not set one. The limit bounds the model cost and the duration of one check; it is no technical limit.

#### Scenario: Large first check
- **WHEN** the limit is 200 and the searched folders hold 260 unhandled mails since the start date
- **THEN** the check reads the 200 oldest and says that 60 remain

#### Scenario: Limit changed
- **WHEN** the user sets the limit to 50 and starts a check over 260 unhandled mails
- **THEN** the check reads the 50 oldest and says that 210 remain

### Requirement: One mailbox check at a time
The system SHALL run a check in the background and SHALL report how many mails it will read and how many it has read. It SHALL refuse to start a check while another one runs, naming the running check. A check's state SHALL live in memory only. The system SHALL name the running check, or the last check whose pick list is not finished, to every client.

#### Scenario: Second check
- **WHEN** the user starts a check while another check runs
- **THEN** the start is refused, and the answer names the running check

#### Scenario: Restart during a check
- **WHEN** the application restarts before the user finished the pick list of a check
- **THEN** the check's state is gone, and the mails of its pick list are offered again by the next check

#### Scenario: Another browser tab
- **WHEN** a check ended with a pick list and the user opens the mailbox source in a new tab
- **THEN** the new tab shows that pick list

### Requirement: A failed check names its reason
When the key is missing, the password is missing or unreadable, the server cannot be reached, its certificate is not trusted, it refuses the login, or the connection fails otherwise before any mail was read, the check SHALL end with that reason, and no mail SHALL count as handled. A reason SHALL never contain text from the server.

#### Scenario: Login refused
- **WHEN** the server refuses the user name or the password
- **THEN** the check ends with the reason that the login was refused, and no mail counts as handled

### Requirement: An interrupted check keeps what it read
When the connection fails after a check has read mails, the check SHALL end with the mails read so far and name the interruption, and the mails it did not read SHALL stay unhandled.

#### Scenario: Connection lost
- **WHEN** the connection drops after a check has read 5 of 12 mails
- **THEN** the pick list holds the entries of those 5 mails, the result names the interruption, and the next check reads the other 7

### Requirement: Cancel a mailbox check
The user SHALL be able to cancel a running check. The check SHALL stop after the mail it reads, end with the mails read so far and name the cancel, and the mails it did not read SHALL stay unhandled. A cancel SHALL be refused for a check that is not running.

#### Scenario: Cancelled after some mails
- **WHEN** a check covering 200 mails has read 37 and the user cancels it
- **THEN** it reads no further mail, the pick list holds the entries of those 37 mails, the result says it was cancelled after 37 of 200, and the next check reads the other 163

#### Scenario: Cancel a check that has ended
- **WHEN** the user cancels a check that is done or has failed
- **THEN** the cancel is refused, and the answer says the check is not running

### Requirement: Mailbox password stored encrypted
The system SHALL store the mailbox password only encrypted, in the state directory on the machine the backend runs on. The key SHALL come from the application's secret configuration, never from a file in the state directory or the data repository. Without a valid key, the system SHALL refuse to store a password.

#### Scenario: Copy of the state directory
- **WHEN** someone holds a copy of the state directory but not the key
- **THEN** the stored password cannot be read from it

#### Scenario: No key configured
- **WHEN** no key is configured, or the configured key is malformed, and the user saves a password
- **THEN** the password is not stored, and the answer says that no key is configured

### Requirement: The mailbox password is never revealed
The mailbox password SHALL NOT appear in an API answer, a log line, a trace, an error message or a file of the data repository. The API SHALL answer only whether a password is stored.

#### Scenario: Settings read back
- **WHEN** a client reads the mailbox settings after a password was stored
- **THEN** the answer says that a password is stored and does not contain it

#### Scenario: Login fails
- **WHEN** a login with the stored password fails
- **THEN** neither the answer nor the log contains the password

### Requirement: The password stays with its account
Changing the server, the port or the user name without entering a new password SHALL remove the stored password, so it is never sent to another server or account.

#### Scenario: Server changed
- **WHEN** a password is stored and the user changes the server without entering a password
- **THEN** the stored password is removed, and no login is attempted until a new one is entered

### Requirement: A new account starts fresh
Changing the server or the user name SHALL clear the start date, the time of the last check and the record of handled mails, and SHALL drop an unfinished pick list. While a check runs, the account SHALL NOT be changed.

#### Scenario: Other account
- **WHEN** the user changes the user name to another account
- **THEN** the next check asks for a start date and offers every mail since then

#### Scenario: Change during a check
- **WHEN** the user saves another server while a check runs
- **THEN** the change is refused, and the answer names the running check

### Requirement: Unreadable stored password
When the stored password cannot be decrypted with the configured key, the system SHALL NOT attempt a login, and SHALL say that the password must be entered again.

#### Scenario: Key changed
- **WHEN** the key was changed after a password was stored, and the user starts a check
- **THEN** no login is attempted, and the answer says that the password must be entered again

### Requirement: Mailbox entries added like alert entries
Finishing a check's pick list SHALL accept only links the check offered, compared as duplicate detection compares links, from none up to all of them. Chosen entries SHALL be added through the same background run as entries from a pasted mail. When the run cannot start, no mail SHALL count as handled. A finished pick list SHALL NOT be finished again.

#### Scenario: Entries added
- **WHEN** the user finishes a check's pick list with four chosen entries from two mails
- **THEN** an alert run adds the four entries, and both mails count as handled once it has started

#### Scenario: More than 100 entries
- **WHEN** a check's pick list holds 140 selected entries and the user adds them
- **THEN** one alert run adds all 140

#### Scenario: Another run computes
- **WHEN** the user finishes a check's pick list while another alert run computes
- **THEN** no run starts, the answer names the running run, and no mail of the check counts as handled

#### Scenario: Entry the check did not offer
- **WHEN** a request finishes a check with a link the check did not offer
- **THEN** it is refused, and nothing is added or marked

### Requirement: Disputed gone answer
An HTTP 404 or 410 answer SHALL NOT make a link closed when another attempt on the same link was disputed: answered by the server with an HTTP status other than 200, 404 or 410, or ended in a connection or browser failure. Intake SHALL then treat the link as failed, and look for the posting at another source as for any failed link. An alert run SHALL report such an entry as failed with its attempts, and say that the link could not be judged.

#### Scenario: One 404 among rate-limited answers
- **WHEN** an alert run adds an entry whose link answers HTTP 404 to the plain fetch and HTTP 429 to the rendered fetch and to the intake loop's fetches of it, and no other source holds the posting
- **THEN** the entry is reported as failed with its attempts, not as closed, and the report says that the link could not be judged

#### Scenario: A page without posting text does not dispute
- **WHEN** a link answers HTTP 404 to the plain fetch, and the rendered fetch shows a page without posting text
- **THEN** the gone answer stands, and unless another source holds the posting, the outcome is closed

#### Scenario: Another address does not dispute
- **WHEN** a link answers HTTP 404 to every request, and a page the intake loop fetches on another host answers HTTP 429
- **THEN** the gone answer stands

#### Scenario: A retried request disputes
- **WHEN** the plain fetch of a link is answered with HTTP 429, or fails to connect, and its retry is answered with HTTP 404
- **THEN** both answers are among the entry's attempts, and the 404 does not make the link closed

#### Scenario: A rate limit before a page without posting text
- **WHEN** the plain fetch of a link is answered with HTTP 429, its retry with a page without posting text, and the rendered fetch with HTTP 404
- **THEN** the 429 is among the entry's attempts, and the 404 does not make the link closed

### Requirement: Requests in an alert run spaced per host
During an alert run, the system SHALL send a request to a host only when its last request to that host lies at least 3 seconds back. This SHALL count every request of the run's intake: each fetch, its retry and each redirect it follows, the intake loop's fetches and the lookup of a company's facts. A page rendered in the browser SHALL count as one request.

#### Scenario: Two entries on one host
- **WHEN** an alert run adds two entries on the same host
- **THEN** no two of its requests to that host lie less than 3 seconds apart

#### Scenario: Retry after a rate limit
- **WHEN** a request in an alert run is answered with HTTP 429
- **THEN** its retry is sent no sooner than 3 seconds later

#### Scenario: Redirect on the same host
- **WHEN** a link in an alert run redirects to another address on its host
- **THEN** the redirect's request is sent no sooner than 3 seconds after the first one

### Requirement: One link offered once per check
When several mails of one check hold the same link, compared as duplicate detection compares links, the check SHALL offer it in the first mail of the pick list that holds it. Each later mail SHALL list it, marked with the mail that offers it, as not selectable. A mail read on request SHALL offer a link only when no other mail of the check offers it.

#### Scenario: Same posting in three mails
- **WHEN** a check reads three mails that each hold the same LinkedIn job, two of them under a tracking form of its address
- **THEN** the first mail offers the entry, and the other two list it as offered in the first mail, not selectable

### Requirement: One fetch per link in a run
An alert run SHALL put each link through intake at most once, compared as duplicate detection compares links. A later entry with the same link SHALL end with the outcome of the first entry, without a fetch of its own, and SHALL name that entry.

#### Scenario: Same link twice in a run
- **WHEN** a run is started with two entries whose links differ only in a tracking parameter
- **THEN** the link is fetched once, both entries end with the same outcome, and the second names the first

### Requirement: Cancel an alert run
The user SHALL be able to cancel a running alert run. The run SHALL stop after the entry it works on and end cancelled when an entry was left out. The entries stored before SHALL stay stored, and the entries it did not reach SHALL stay not started. A cancel SHALL be refused for a run that has ended.

#### Scenario: Cancelled after some entries
- **WHEN** a run over 120 entries has ended 50 and the user cancels it
- **THEN** it adds no further entry after the current one, ends cancelled, and its report says how many entries it ended

#### Scenario: Cancel during the last entry
- **WHEN** the user cancels a run while it works on its last entry
- **THEN** that entry ends, and the run ends done, not cancelled, since no entry was left out

#### Scenario: Mails of a cancelled mailbox run
- **WHEN** a mailbox run is cancelled before it reached the entries of some mails
- **THEN** all mails of its pick list count as handled, and the links it did not reach are in the list of unsettled links as not reached

#### Scenario: Cancel a run that has ended
- **WHEN** the user cancels a run that is done, cancelled or has failed
- **THEN** the cancel is refused, and the answer says the run is not running

### Requirement: No mailbox check while an alert run computes
The system SHALL refuse to start a mailbox check while an alert run computes, and SHALL name that run, so the client can follow it.

#### Scenario: Check during a run
- **WHEN** the user starts a mailbox check while the run of the last pick list still computes
- **THEN** the check does not start, and the answer names the run

### Requirement: Unsettled links kept in a list
Every alert run, from a mailbox check or a pasted mail, SHALL put each of its links not settled by hand, except newly refused tracking addresses, into the list of unsettled links as waiting when it starts, before any mail of its pick list counts as handled. A row settled by hand SHALL stay unchanged. When an entry ends, its link SHALL leave the list if it ended stored, completed, as a duplicate or closed, and SHALL stay with its outcome otherwise: not read (with its attempts, or the reason when no attempt was made) or not judgeable.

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

### Requirement: No run while the list is unreadable
When the list of unsettled links cannot be read or written, an alert run SHALL NOT start, no mail of its pick list SHALL count as handled, and the answer SHALL say that the list is unreadable.

#### Scenario: List cannot be written
- **WHEN** a pick list is finished and the list of unsettled links cannot be written
- **THEN** no run starts, and no mail of the pick list counts as handled

#### Scenario: Invalid list file
- **WHEN** the list file in the data repository is invalid and the user adds the entries of a pasted mail
- **THEN** no run starts, and the answer says that the list is unreadable

### Requirement: Links a run did not reach
A link the run did not reach SHALL be not reached once the run has ended, whether it was cancelled or crashed. A link that is waiting in the list while no run computes, or while the computing run is not the one that took it, SHALL be reported as not reached, so a restart leaves no link waiting.

#### Scenario: Cancelled run
- **WHEN** a run is cancelled before it reached 30 of its links
- **THEN** those 30 links are in the list as not reached

#### Scenario: Restart during a run
- **WHEN** the application restarts while a run computes, and the list is read afterwards
- **THEN** every link of that run that had not ended is reported as not reached

#### Scenario: Next run after a restart
- **WHEN** a link was left waiting by a run lost in a restart, and a new run starts with other links
- **THEN** the left link is reported as not reached, and only the new run's links as waiting

### Requirement: Tries of an unsettled link
A row SHALL count one try each time a run ends an entry with its link, and SHALL record when that was. Entries with the same link in one run SHALL count as one try, and a link that the run did not reach or skipped as settled by hand SHALL count none. A link already in the list that a run takes again SHALL keep its row and the date it first entered the list.

#### Scenario: First try
- **WHEN** a run reports a link as not read that was not in the list before
- **THEN** its row shows one try, the time of that try, and the date it entered the list

#### Scenario: Tried again
- **WHEN** a link in the list as not read with one try is taken into a later run, which reports it as not judgeable
- **THEN** its row shows not judgeable, two tries, the new time of the last try and the unchanged date it first entered the list

#### Scenario: Not reached again
- **WHEN** a link in the list with one try is taken into a run that is cancelled before it reaches the link
- **THEN** its row shows not reached and still one try

#### Scenario: Skipped as settled
- **WHEN** a link settled by hand with one try is taken into a run
- **THEN** its row still shows one try and the earlier time of its last try

### Requirement: Unsettled link removed
The user SHALL be able to remove a link from the list of unsettled links. A link that the computing run has not yet ended SHALL NOT be removable. Removing a link SHALL NOT change any posting or mail mark.

#### Scenario: Remove a link
- **WHEN** the user removes a link that is in the list as not read
- **THEN** the link is no longer in the list, also after a restart and on another device

#### Scenario: Remove during the run
- **WHEN** the user removes a link that the computing run lists as waiting
- **THEN** the removal is refused, and the answer says the link is still in the run

#### Scenario: Unknown link
- **WHEN** a request removes a link that is not in the list
- **THEN** it is refused as not found

### Requirement: Unsettled links tried again by hand
The user SHALL be able to try one or all unsettled links again. That SHALL start one alert run with those links, kept like any run's links („Unsettled links kept in a list“), so each keeps its row, its source and the date it entered the list. It SHALL be refused while another alert run computes, naming that run. The list SHALL name the computing run, if any, so the client knows when a retry is refused.

#### Scenario: Retry stores a link
- **WHEN** the user tries a link again that is in the list as not read, and the run stores it
- **THEN** the link leaves the list, and no mail is marked or offered again

#### Scenario: Retry fails again
- **WHEN** the user tries a link from a mailbox run again, and it fails again
- **THEN** its row keeps the source mailbox and its first date, and shows one more try with the new outcome

#### Scenario: Retry during a run
- **WHEN** the user tries links again while another alert run computes
- **THEN** no run starts, and the answer names the computing run

#### Scenario: List names the computing run
- **WHEN** the list is read while an alert run computes, and again after it has ended
- **THEN** the first answer names that run, and the second names none

#### Scenario: More than 100 links
- **WHEN** the list holds 140 links and the user tries all of them again
- **THEN** one run of the 140 links starts

### Requirement: Outcome of an unsettled link set by hand
The user SHALL be able to set the outcome of a link in the list of unsettled links by hand, to „geschlossen“ or „nicht erreichbar“, whatever its state. Both outcomes SHALL have the same effect and SHALL differ only in their label. Setting an outcome SHALL NOT change any posting or mail mark and SHALL store nothing of a mail. The app SHALL refuse an outcome for a link that is still waiting in the computing run, and SHALL refuse it as not found for a link that is not in the list.

#### Scenario: Not read link set closed
- **WHEN** the user sets a link that is in the list as not read to „geschlossen“
- **THEN** the list reports the link as settled by hand, closed, with the time, also after a restart and on another device

#### Scenario: Link not reached set unreachable
- **WHEN** the user sets a link that is in the list as not reached to „nicht erreichbar“
- **THEN** the list reports the link as settled by hand, not reachable

#### Scenario: Link still in the run
- **WHEN** the user sets the outcome of a link that is still waiting in the computing run
- **THEN** it is refused, and the answer says the link is still in the run

#### Scenario: Unknown link
- **WHEN** a request sets the outcome of a link that is not in the list
- **THEN** it is refused as not found

### Requirement: Hand-settled link not fetched
The app SHALL NOT fetch a hand-settled link, neither when an alert run takes it from a mailbox check, a pasted mail or a retry, nor when the user enters it as one link, as several links or in a list import, also as a posting of its own. The app SHALL report such a link as settled by hand, with its outcome. An alert run SHALL count it among the ended entries without a try. The check SHALL cover that link only, not a redirect target or another source found from it.

#### Scenario: Settled link in a pasted mail's run
- **WHEN** a run of a pasted mail takes three links, one of them set to „geschlossen“ by hand
- **THEN** the run fetches the two others, and reports the third as settled by hand, closed

#### Scenario: Run of settled links only
- **WHEN** a run starts with one link only, and that link is set to „nicht erreichbar“ by hand
- **THEN** the run ends at once with that entry reported as settled by hand, and nothing is fetched

#### Scenario: Settled link twice in one run
- **WHEN** a run takes the same settled link from two mails
- **THEN** both entries are reported as settled by hand, and the second names the first, as for any repeated link

#### Scenario: One link
- **WHEN** the user adds a hand-settled link as one link
- **THEN** nothing is fetched or stored, and the answer says that the link is settled by hand, with its outcome

#### Scenario: Several links
- **WHEN** the user adds three links, one of them settled by hand
- **THEN** the app fetches the two others, and answers the third as settled by hand

#### Scenario: List import
- **WHEN** a list import holds a hand-settled link
- **THEN** the entry is not imported, nothing is fetched for it, and the import counts it as settled by hand

### Requirement: Stored link not reported as settled
The app SHALL report a link as stored, not as settled by hand, if the link is also stored as a posting: in the entries of a pasted mail or a mailbox check, and in the answer to a link that the user enters.

#### Scenario: Stored and settled
- **WHEN** a mail offers a link that is stored as a posting and also settled by hand
- **THEN** the entry is reported as already stored

#### Scenario: Stored and settled link entered
- **WHEN** the user adds a link that is stored as a posting and also settled by hand
- **THEN** the answer names the stored posting

### Requirement: Unreadable list of unsettled links
The app SHALL show the entries of a pasted mail and of a mailbox check without a settled mark if the list of unsettled links cannot be read, and SHALL then refuse the run as for any unreadable list. The app SHALL also refuse a link that the user enters as one link, as several links or in a list import while the list cannot be read.

#### Scenario: Unreadable list at the preview
- **WHEN** the unsettled links file is invalid and the user pastes a mail that offers a hand-settled link
- **THEN** the pick list shows the entry without a settled mark, and starting the run is refused because the list cannot be read

#### Scenario: Unreadable list
- **WHEN** the unsettled links file is invalid and the user adds a link as one link
- **THEN** nothing is fetched, and the answer says that the list of unsettled links cannot be read

### Requirement: Hand-settled link marked in a pick list
The entries of a pasted mail and of a mailbox check SHALL say for each link whether it is settled by hand, and with which outcome. A mailbox check SHALL NOT count a settled entry as offered by its mail, so that a later mail with the same link shows its own mark.

#### Scenario: Pasted mail with a settled link
- **WHEN** the user pastes a mail that offers a link set to „geschlossen“ by hand
- **THEN** the entry of that link is reported as settled by hand, closed

#### Scenario: Mailbox check with a settled link
- **WHEN** a mailbox check reads a mail that offers a link set to „nicht erreichbar“ by hand
- **THEN** the entry of that link in the pick list is reported as settled by hand, not reachable

#### Scenario: Settled link in two mails
- **WHEN** a mailbox check reads two mails that both offer a link settled by hand
- **THEN** the entry of each mail is reported as settled by hand, and neither as offered in the other mail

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

### Requirement: A link for a stored posting is added to it
When intake of a link reads a page whose posting text duplicates a stored posting by the same or a similar text, it SHALL add the link, and any other address the text came from, to that posting's links instead of storing a new posting. This SHALL hold for a single link, several links, an alert mail entry and a list import. The posting SHALL record these links as added, apart from the links it was stored with. A link the posting already has SHALL change nothing, except as „Mail text replaced by the full text“ states.

#### Scenario: Second link for a stored posting
- **WHEN** a posting is stored from a job board link, and the user adds the employer's link, whose page holds a similar text
- **THEN** no new posting is stored, and the stored posting holds both links, the employer's as added

#### Scenario: Link already stored
- **WHEN** the user adds a link a stored posting already has
- **THEN** nothing is fetched and the posting stays as it is

#### Scenario: Text found through a stored address
- **WHEN** a submitted link cannot be read, and the intake finds its text at an address a stored posting already has
- **THEN** the posting stays as it is, and the outcome is a duplicate by link

#### Scenario: Posting deleted before the link is added
- **WHEN** the stored posting a submitted link duplicates by text is deleted before the link is added
- **THEN** the submitted link is stored as a new posting

### Requirement: A stored posting read live through an added link is available
When intake adds a link to a stored posting and its page shows no closed notice, the posting SHALL be stored as available, set by a check at the time of intake, replacing a closed or unknown state and a hand setting. A page that shows a closed notice beside its posting text SHALL add its link and leave the availability as it is.

#### Scenario: Closed posting still open elsewhere
- **WHEN** a check closed a posting because its only link redirects to an expired page, and the user adds the employer's link, whose page shows the posting
- **THEN** the posting is available, set by a check at the time of the add, and a later check finds it available while the employer's link shows the posting

#### Scenario: Hand setting replaced
- **WHEN** the user set a posting to closed by hand, and then adds a second link whose page shows the posting
- **THEN** the posting is available, set by a check

#### Scenario: Added page shows a closed notice
- **WHEN** the user adds a link for a stored, available posting, and its page shows the posting text beside a closed rule's page text marker
- **THEN** the link is added, and the posting stays available as it was

#### Scenario: Link added while a check runs
- **WHEN** a check runs, and before it stores its result for a posting, intake adds a link to that posting and stores it as available
- **THEN** the check does not replace that availability

### Requirement: Similarity of a text duplicate
The answer of a single add and the outcome of an alert run entry SHALL carry, for a duplicate by text, how alike the two posting texts are as a whole percentage: 100 for the same text, otherwise the share of the shorter text's word sequences found in the other, rounded down and at most 99. A duplicate by link SHALL carry none.

#### Scenario: Same text
- **WHEN** a submitted page holds the same text as a stored posting
- **THEN** the duplicate carries the similarity 100

#### Scenario: Similar text
- **WHEN** 87.6 % of the shorter text's word sequences are found in the other
- **THEN** the duplicate carries the similarity 87

#### Scenario: Shorter text held whole
- **WHEN** a submitted page's text is a stored posting's text framed by a job board's header and footer
- **THEN** the duplicate carries the similarity 99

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

### Requirement: Text or PDF added for an open link
The app SHALL accept an open link together with pasted text or a PDF, also a link that has left the list of unsettled links. It SHALL store a new posting with that link, cleaned like any link from a mail, when no stored posting holds the link or the same or a similar text, and the link is not on a listed tracking host. The new posting SHALL keep the source type text or PDF and SHALL be stored never checked. The app SHALL fetch nothing.

#### Scenario: Text for an open link
- **WHEN** the user adds pasted text for a link that is in the list as not read and is not on a listed tracking host, and no stored posting holds the link or a similar text
- **THEN** a posting with that text, the source type text and that link is stored, it is never checked, and the link is no longer in the list

#### Scenario: PDF for an open link
- **WHEN** the user adds a PDF for a link that is in the list as not judgeable and is not on a listed tracking host, and no stored posting holds the link or a similar text
- **THEN** a posting with the PDF's text, the source type PDF and that link is stored, and the link is no longer in the list

#### Scenario: Next check
- **WHEN** a new posting was stored from text for a link on a public host that is neither on the login-wall list nor a listed tracking host, and the user starts an availability check
- **THEN** the check covers that posting

#### Scenario: Link removed on another device
- **WHEN** the user adds text for an open link that was removed from the list on another device and is not on a listed tracking host, and no stored posting holds the link or a similar text
- **THEN** the posting is stored with that link

#### Scenario: Text without an open link
- **WHEN** the user adds pasted text without naming an entry, its title equals the title of an open link, and no stored posting holds a similar text
- **THEN** a new posting is stored without a link, and the list stays as it is

### Requirement: Text or PDF for a stored posting adds the open link
The app SHALL add an open link that is not on a listed tracking host to a stored posting, as an added link, when that posting holds the same or a similar text as the added text or PDF. It SHALL store no new posting. It SHALL leave the stored posting's availability and source type as they are, since it read no page. The app SHALL change nothing on a stored posting that already holds the link.

#### Scenario: Similar text stored
- **WHEN** the user adds text for an open link that is not on a listed tracking host, and a closed stored posting without that link holds a similar text
- **THEN** no new posting is stored, the stored posting holds the link as added and stays closed, and the link is no longer in the list

#### Scenario: Link stored meanwhile
- **WHEN** the user adds text for an open link that a stored posting holds already
- **THEN** the answer names that posting as a duplicate by link, the posting stays as it is, and the link is no longer in the list

### Requirement: Text or PDF added for a locked entry
The app SHALL accept the title of a locked entry together with pasted text or a PDF. It SHALL store the posting without a link, or find the stored posting that the text duplicates. It SHALL compare the title as for a removal.

#### Scenario: Text for a locked entry
- **WHEN** the user adds pasted text for a locked entry, and no stored posting holds a similar text
- **THEN** a new posting is stored without a link, and the list no longer holds the locked entry

#### Scenario: Stored posting for a locked entry
- **WHEN** the user adds text for a locked entry, and a stored posting holds the same text
- **THEN** no new posting is stored, the stored posting stays as it is, and the list no longer holds the locked entry

### Requirement: Open link on a tracking host is not stored
The app SHALL NOT add an open link on a listed tracking host to a new or a stored posting. It SHALL handle the text or PDF as an add without a link, and its answer SHALL say that the posting does not hold the link. The app SHALL answer a stored posting that already holds the link as a duplicate by link instead, and SHALL leave that posting and its link as they are.

#### Scenario: Host listed after the link entered the list
- **WHEN** the list holds an open link, the user lists its host as a tracking host and then adds text for that link, and no stored posting holds the link or a similar text
- **THEN** a new posting is stored without a link, the answer says that the posting does not hold the link, and the link is no longer in the list

#### Scenario: Tracking link and a stored posting
- **WHEN** the user adds text for an open link on a listed tracking host, and a stored posting without that link holds a similar text
- **THEN** no new posting is stored, the stored posting does not get the link, the answer says that the posting does not hold the link, and the link is no longer in the list

#### Scenario: Tracking link that a posting already holds
- **WHEN** a stored posting got an open link before the user listed its host as a tracking host, and the user adds any text for that link
- **THEN** no new posting is stored, the answer names that posting as a duplicate by link and says that it holds the link, the posting stays as it is, and the link is no longer in the list

### Requirement: Refused add for an entry of the list
The app SHALL refuse an add that names an entry, and store nothing, in each of these cases: it cannot read the list of unsettled links, it cannot read the policy pack for an open link, the computing run has not yet ended the named link, the add holds no text or PDF, or the add names an open link and a locked entry at once.

#### Scenario: Unreadable list
- **WHEN** the unsettled links file is invalid and the user adds text for an open link
- **THEN** nothing is stored, and the answer says that the list of unsettled links cannot be read

#### Scenario: Unreadable policy pack
- **WHEN** the policy pack is invalid and the user adds text for an open link
- **THEN** nothing is stored, and the answer says that the policy pack cannot be read

#### Scenario: Link still in the run
- **WHEN** the user adds text for a link that the computing run lists as waiting
- **THEN** nothing is stored, and the answer says that the link is still in the run

### Requirement: Entry kept when its add fails
The app SHALL leave the entry in the list when the add yields no posting text. It SHALL answer the stored posting and say that the entry is still in the list when it has stored the posting but cannot write the list.

#### Scenario: PDF without text
- **WHEN** the user adds a scanned PDF without text for an open link
- **THEN** nothing is stored, and the link is still in the list

#### Scenario: List not writable after the store
- **WHEN** the posting of an open link is stored and the write of the list then fails
- **THEN** the answer holds the stored posting and says that the entry is still in the list

#### Scenario: Added again after a failed write
- **WHEN** the user adds the same text for the same open link again after that failure
- **THEN** no second posting is stored, and the link is no longer in the list

### Requirement: Entry removed with the add
The app SHALL remove the named entry from the list in the request that stores the posting or finds the stored one. It SHALL keep the entry only in the cases of „Run that starts during an add“ and „Entry kept when its add fails“.

#### Scenario: Row removed
- **WHEN** the user adds pasted text for an open link, and no run computes
- **THEN** the answer says that the entry was removed, and the list no longer holds the link

### Requirement: Run that starts during an add
The app SHALL keep an open link's row when a run that started during the add has not yet ended that link. It SHALL answer the stored posting and say that the entry is still in the list. The run SHALL remove the row when it finds the link on the stored posting, and SHALL keep the row as a failed try when its own fetch fails. A later retry SHALL remove the row without a fetch when a stored posting holds the link and the link is not on a listed tracking host.

#### Scenario: Run reaches the link after the store
- **WHEN** a run with an open link that is not on a listed tracking host starts during the add, and reaches that link after the posting is stored with it
- **THEN** the run reports a duplicate by link without a fetch, and the link is no longer in the list

#### Scenario: Run's fetch fails after the store
- **WHEN** a run starts to fetch the open link before the posting is stored, and the fetch fails after the add has ended
- **THEN** the add's answer holds the stored posting and says that the entry is still in the list, and the row stays in the list as a failed try

#### Scenario: Retry after the failed fetch
- **WHEN** the user retries that row, and its link is not on a listed tracking host
- **THEN** the app fetches nothing, no second posting is stored, and the link is no longer in the list

#### Scenario: Run's fetch fails before the store
- **WHEN** a run that started during the add ends the open link as failed before the posting is stored
- **THEN** the add removes the row, and the answer says that the entry was removed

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
- **WHEN** a stored posting whose source type is not "mail" already holds an entry's link, and the run holds a login address for that entry
- **THEN** the run answers the entry as a duplicate by link and does not request the login address

### Requirement: Outcome of the read through the login address
The run SHALL accept a read through a login address only when the read's final address equals the entry's link. The run SHALL clean the final address like a link from a mail before it compares the two. The run SHALL take no text from a read that fails or ends on another address, and SHALL then read the entry's link through the fetch ladder.

#### Scenario: Expired login address
- **WHEN** the read through a login address ends on the platform's sign-in page
- **THEN** the run stores no text of the sign-in page, the attempts list the read with the reason that it ended on another address, and the ladder reads the entry's link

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

### Requirement: Mail text of an entry
The mail text of an entry consists of the lines of the mail that describe its posting. The intake model SHALL name the numbers of these lines for each posting it picks. The app SHALL copy the named lines unchanged and in mail order from the masked copy of the mail that the model reads. The app SHALL NOT put text that the model writes into the mail text. The model SHALL leave out lines that only address the user, only claim a fit with the user's profile, or belong to the sender's navigation or footer.

#### Scenario: Two cards in one mail
- **WHEN** a mail lists two postings, each with a company, a place and a salary line below its title, and the model names the lines of each card
- **THEN** the mail text of each entry holds its own card's lines and none of the other card's

#### Scenario: Sentence about the user
- **WHEN** a mail holds the sentence „Du passt gut zu dieser Stelle.“ and the sentence „Das Team arbeitet in Musterstadt.“ in one paragraph, and the model names only the second one
- **THEN** the mail text holds the second sentence and not the first

#### Scenario: Several links to one posting
- **WHEN** the model picks two links that lead to the same cleaned link and names different lines for them
- **THEN** the entry's mail text holds the lines of both, each once and in mail order

### Requirement: Usable mail text
The app SHALL drop a line number that the mail does not hold, and a line that the model names for postings with different links. The app SHALL treat an entry's mail text as missing when it holds nothing but the title, or when it is longer than 3,000 characters. The app SHALL set no minimum length for a mail text that holds more than the title.

#### Scenario: Line named for two postings
- **WHEN** the model names the line „Beispiel GmbH, Musterstadt“ for two postings with different links
- **THEN** neither mail text holds that line

#### Scenario: Title only
- **WHEN** the model names only the line that holds the posting's title
- **THEN** the entry has no mail text

#### Scenario: Whole mail named
- **WHEN** the model names every line of a long mail for one posting, and these lines hold more than 3,000 characters
- **THEN** the entry has no mail text

### Requirement: Mail text held beside the login address
The preview SHALL hand over an entry's mail text together with its login address. The preview SHALL hand over no mail text for an entry without a login address. The app SHALL hold the mail text as long as the login address and drop both together. A mailbox check SHALL hold the longest mail text when several of its mails list one link with a login address.

#### Scenario: Short digest after a longer mail
- **WHEN** a check reads a mail with a long mail text for a link and then a later mail with a shorter one for the same link
- **THEN** the check holds the later mail's login address and the longer mail text

#### Scenario: Retry from „Offene Links“ without a mail text
- **WHEN** the user retries a link from „Offene Links“ after its first run has ended
- **THEN** the app holds no mail text for the link, and the retry reads the link as before

### Requirement: Mail text kept from other outputs
The app SHALL store an entry's mail text only as the text of a posting. The app SHALL pass the text to the content guard and the intake model like any posting text. The app SHALL pass it to the trace store only when tracing is configured. The app SHALL NOT put it into a preview answer, a check's state, a run's state, an attempt, a log record, an error, the record of how each mail was read or the list of unsettled links.

#### Scenario: Preview and run
- **WHEN** a mail with a marker sentence in an entry's mail text is previewed, and the run cannot store the entry
- **THEN** no API answer, log record, preview record or row of „Offene Links“ holds the marker sentence

### Requirement: Posting stored from the mail text
An alert run SHALL store an entry from its mail text when the read through the login address and the fetch ladder both yield no posting text. The run SHALL NOT start the intake loop for such an entry. The run SHALL give the posting the source type "mail", the entry's cleaned link as its only link and the entry's title. The run SHALL screen the text and fill the missing fields as for any posting. The run SHALL report the entry as stored from the mail text, with its attempts.

#### Scenario: Page behind a login
- **WHEN** the read through the login address ends on a sign-in page, the entry's host is login-walled, and the entry has a mail text
- **THEN** the run stores a posting with the mail text, the source type "mail" and the cleaned link, reports the entry as stored from the mail text with its attempts, and starts no intake loop

#### Scenario: No usable mail text
- **WHEN** both reads yield no posting text and the entry has a login address but no mail text
- **THEN** the run starts the intake loop, as for an entry without a login address

#### Scenario: Link leaves the list
- **WHEN** a new mail lists a link that is in „Offene Links“, and the run stores the entry from the mail text
- **THEN** the app removes the link from „Offene Links“

### Requirement: Failures that do not lead to the mail text
An alert run SHALL NOT use the mail text for an entry whose link is gone or whose gone answer is disputed. The run SHALL start the intake loop for such an entry and report the same outcome as for an entry without a mail text. The run SHALL report an entry as failed when the content guard, the intake model or the write fails while the run stores the mail text.

#### Scenario: Closed link with a mail text
- **WHEN** the entry's link answers HTTP 404, no attempt disputes it, and no other source holds the posting
- **THEN** the run reports the entry as closed and stores nothing

#### Scenario: Model failure while storing
- **WHEN** the intake model fails while it fills the fields of a mail text
- **THEN** the run reports the entry as failed with only the error's type as its reason, and stores nothing

#### Scenario: Error that quotes the text
- **WHEN** the intake model's answer cannot be parsed, and the error's message quotes a line of the mail text
- **THEN** no run state, log record or row of „Offene Links“ holds that line

### Requirement: Mail text not compared with other postings
The app SHALL look for a stored duplicate of a mail text by the entry's link only. The app SHALL NOT compare the mail text with the texts of stored postings.

#### Scenario: Two postings with equal mail texts
- **WHEN** a run stores two entries with different links whose mail texts are equal
- **THEN** the run stores both as separate postings

### Requirement: Posting with a mail text read again
An alert run SHALL read an entry again when its link belongs to a stored posting with the source type "mail" and the run holds a login address for the entry. The run SHALL use the read through the login address and the fetch ladder, and SHALL NOT start the intake loop. The run SHALL fetch nothing and report a duplicate by link when it holds no login address for the entry. The run SHALL NOT fetch a hand-settled link. The app SHALL NOT read such a posting again when the user adds its link in any other way.

#### Scenario: Read fails again
- **WHEN** a run reads such an entry again and gets no posting text
- **THEN** the app keeps the stored posting unchanged and adds no row to „Offene Links“, and the run reports a duplicate by link that still holds the mail text, with its attempts

#### Scenario: Link gone
- **WHEN** a run reads such an entry again and the link answers HTTP 404
- **THEN** the app keeps the stored posting unchanged, and the run reports the same outcome as in „Read fails again“

#### Scenario: Full text not stored
- **WHEN** a run reads the page, and the content guard, the intake model or the write then fails
- **THEN** the app keeps the stored posting and its score unchanged and adds no row to „Offene Links“, and the run reports the same outcome as in „Read fails again“ with one more attempt that names only the error's type

#### Scenario: Link pasted by hand
- **WHEN** the user adds the link of such a posting as one link
- **THEN** the app fetches nothing, and its answer names the stored posting

### Requirement: Mail text replaced by the full text
The app SHALL replace the mail text of a stored posting with the page's text when a run reads the posting's page. The app SHALL then set the source type "url" and delete the posting's score. The run SHALL report the entry as completed and count it as done.

#### Scenario: Full text in a later mail
- **WHEN** a posting stored from a mail text is rated and scored, and a later mail's login address leads to its page
- **THEN** the posting holds the page's text and the source type "url", keeps its rating, has no score, and the run reports the entry as completed

#### Scenario: Deleted during the read
- **WHEN** the user deletes the posting while the run reads its page
- **THEN** the run stores the page as a new posting

#### Scenario: Deleted and added again during the read
- **WHEN** the user deletes the posting and adds its link again while the run reads its page
- **THEN** the run stores no second posting and reports a duplicate by link

### Requirement: Fields of a posting with a replaced text
The app SHALL screen the full text that replaces a mail text. The app SHALL replace the earlier screening result with the new one and drop an earlier release by the user. The app SHALL fill the title, company and place only where the stored value is "unknown". The app SHALL set the availability as for a posting read from a link. The app SHALL keep the posting's rating, application status, date and ID.

#### Scenario: Corrected company
- **WHEN** the user corrected the company of such a posting and its place is "unknown", and a run replaces its text
- **THEN** the app keeps the corrected company and fills the place from the page

#### Scenario: Flagged full text
- **WHEN** the content guard flags the new text
- **THEN** the app stores the new text and flags the posting, also when the user had released the mail text

### Requirement: Eval of the mail lines
The alert mail eval SHALL measure, for each model, the share of the expected lines that the model names and the share of the named lines that are expected. The eval SHALL compare the lines per posting. The eval SHALL count every line that the model names, also one that the app drops.

#### Scenario: Footer line named
- **WHEN** a model names the four expected lines of a posting and one footer line
- **THEN** the case scores 1.0 for lines found and 0.8 for lines correct

#### Scenario: Line of another card
- **WHEN** a model names a line of the first card for the second card too
- **THEN** the eval counts the line as a wrong line of the second card

#### Scenario: No line named
- **WHEN** a model names no line for a posting that has expected lines
- **THEN** the posting scores 0.0 for lines found and for lines correct

### Requirement: Mails of the line eval
The alert mail eval SHALL measure the named lines on anonymized real mails. These mails SHALL cover digests of cards, single cards, a card with a text about the user, and notifications in sentences. The eval SHALL report both shares per kind of mail and their mean over the kinds. The eval SHALL send no request for a link of these mails.

#### Scenario: Frequent kind
- **WHEN** the two mails of one kind score 1.0 for lines found and the only mail of another kind scores 0.5
- **THEN** the eval reports 1.0 and 0.5 for the two kinds and a mean of 0.75

#### Scenario: Tracking link in an eval mail
- **WHEN** a model picks a tracking link of an eval mail
- **THEN** the eval takes the redirect target from the mail's expectation file and sends no request
