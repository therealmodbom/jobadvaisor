## ADDED Requirements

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

## MODIFIED Requirements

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

### Requirement: Duplicate detection
The system SHALL detect a posting that is already stored, by URL or by near-identical text, and SHALL NOT store it twice. The app SHALL compare by URL only when it stores a mail text or replaces one by the full text. A LinkedIn job page SHALL count as the same URL by its job ID, in each of these forms: `/jobs/view/<id>`, `/comm/jobs/view/<id>`, `/jobs/view/<slug>-<id>` and a `currentJobId=<id>` parameter on a `/jobs/` path.

#### Scenario: Same URL again
- **WHEN** the user submits a URL that is already stored
- **THEN** the existing posting is returned and no new posting is created

#### Scenario: LinkedIn job by its ID
- **WHEN** a stored posting has the address `https://www.linkedin.com/jobs/view/<id>`, and a submitted link is `/comm/jobs/view/<id>/` with tracking parameters
- **THEN** the submitted link counts as that stored posting, before any page is fetched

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

### Requirement: The model sees no link targets
When the model reads a mail, it SHALL receive the mail's visible text in numbered lines with each link marked by a number, its text, and its host and path, and SHALL answer with link numbers, titles and line numbers. The model SHALL NOT receive any query, whether in a link, in a URL printed in the text, or in a link's text. A path segment that looks like a token SHALL be masked. A number the mail does not hold SHALL be dropped, and no URL the model writes SHALL be used.

#### Scenario: Invented link
- **WHEN** the model's answer names a link number the mail does not hold, or writes out a URL
- **THEN** no entry is returned for it

#### Scenario: Tokens kept from the model
- **WHEN** a link in the mail carries a login token in its query, and the mail prints the same URL in its text and in a link's text
- **THEN** the model's input does not contain the token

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
