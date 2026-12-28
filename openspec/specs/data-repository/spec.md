# data-repository Specification

## Purpose
Defines the user data repository: a separate git repository in a documented, versioned format that holds every piece of user data and is the source of truth for all local stores.

## Requirements

### Requirement: Documented schema per entity
The system SHALL define one versioned JSON Schema per entity — profile, policy pack, posting, label, score, pool (settings and pass history), mailbox (account without password, folder choice, mails per check, start date and handled mails), unsettled links (the links alert runs could not settle) — and publish the schemas in this repository as the public contract for external writers such as a legacy exporter. A posting MAY carry an application status and an origin mark; a score belongs to a posting by its ID. The policy pack MAY hold the user's import mapping for job lists (status column, status values per application status and skip, assessment column), so the layout of the user's own list lives in the data repository and not in this repository.

#### Scenario: Schema carries a version
- **WHEN** a schema file is read
- **THEN** it declares a schema version that data files reference

#### Scenario: External writer targets the schema
- **WHEN** a file written by an external tool conforms to the published schema
- **THEN** the system loads it without any tool-specific import step

#### Scenario: Earlier version loads
- **WHEN** a posting file references the schema version before this change
- **THEN** it loads, with the status open and no origin mark

#### Scenario: No mailbox file
- **WHEN** the data repository holds no mailbox file
- **THEN** it loads, and no mailbox is configured

#### Scenario: No unsettled links file
- **WHEN** the data repository holds no unsettled links file
- **THEN** it loads, and the list of unsettled links is empty

### Requirement: Location from configuration
The system SHALL read the data repository location from configuration and SHALL NOT assume a fixed path.

#### Scenario: Configured location
- **WHEN** the configured location points to a valid data repository
- **THEN** the system loads profile, policy pack, postings and labels from it

#### Scenario: Missing location
- **WHEN** no location is configured or the path does not exist
- **THEN** the system refuses to start a triage run and reports which setting is missing

### Requirement: Validation on load
The system SHALL validate every data file against its schema on load and SHALL reject invalid files with an error naming the file and the violated constraint.

#### Scenario: Invalid file
- **WHEN** a posting file lacks a required field
- **THEN** loading fails with an error naming that file and field
- **AND** no partial data from that file is used

#### Scenario: Unsupported schema version
- **WHEN** a file references a schema version the system does not support
- **THEN** loading fails with an error naming the file, its version and the supported versions

### Requirement: Labels written back
The system SHALL write each new label to the data repository in the label schema, so labels survive a rebuild of every local store.

#### Scenario: Label persisted
- **WHEN** the user rates a posting
- **THEN** a schema-valid label file for that posting exists in the data repository

#### Scenario: Local stores rebuilt
- **WHEN** the local checkpoint and vector stores are deleted and the system starts again
- **THEN** retrieval and scoring use the same labels as before the deletion

### Requirement: Demo persona fixture
This repository SHALL contain a fictional demo persona data repository in the same schema, and tests, CI and demos SHALL use only that fixture.

#### Scenario: Fixture validates
- **WHEN** the demo persona fixture is loaded
- **THEN** every file passes schema validation

#### Scenario: Demo run
- **WHEN** the data repository location points to the demo persona fixture
- **THEN** a complete triage and rating cycle runs without any other user data

### Requirement: Scores and pool settings written back
The system SHALL write each posting's latest score, reasoning and scoring time, each pass's quality measure and the pool settings (hint threshold and rate) to the data repository in their schemas, so they survive a rebuild of every local store.

#### Scenario: Score persisted
- **WHEN** a pass scores a posting
- **THEN** a schema-valid score file for that posting exists in the data repository

#### Scenario: Local stores rebuilt
- **WHEN** the local checkpoint and vector stores are deleted and the system starts again
- **THEN** the pool shows the same scores, statuses and settings as before the deletion

### Requirement: Extraction labels
The data repository MAY hold an extraction-labels file with hand-settled feature values per posting ID and feature ID, and an optional minimum accuracy between 0 and 1 for the extractor. The file SHALL have a published schema and a schema version, SHALL be validated on load, and SHALL be absent without error. A label SHALL name a posting that exists and a feature of the feature set.

#### Scenario: File absent
- **WHEN** the file does not exist
- **THEN** the repository loads as before and the benchmark reports no accuracy

#### Scenario: Valid file
- **WHEN** the file conforms to its schema
- **THEN** the repository loads and the benchmark reads the labels and the minimum accuracy from it

#### Scenario: Label for a missing posting
- **WHEN** a label names a posting ID without a posting file
- **THEN** loading fails with an error naming the file and the posting ID

#### Scenario: Label for an unknown feature
- **WHEN** a label names a feature that is not in the feature set
- **THEN** loading fails with an error naming the file, the posting ID and the feature

#### Scenario: Minimum accuracy out of range
- **WHEN** the minimum accuracy lies outside 0 to 1
- **THEN** loading fails with an error naming the file and the value

### Requirement: Company records
The data repository MAY hold one company record per company, with a published schema and a schema version, validated on load. A record SHALL hold the company's name as the postings carry it, the source of its facts (LinkedIn, the employer's website or an entry by hand) and the fetch or entry date, and MAY hold a size class and a founding year. A repository without company records SHALL load as before.

#### Scenario: Records absent
- **WHEN** the repository has no company records
- **THEN** it loads, and extraction runs without company facts

#### Scenario: Valid record
- **WHEN** a record conforms to its schema
- **THEN** the repository loads and extraction for a posting of that company receives its facts

#### Scenario: Invalid record
- **WHEN** a record holds a founding year that is not a four-digit year, or a size class that is not a number range
- **THEN** loading fails with an error naming the file and the violated constraint

### Requirement: Backup on request
On request, the system SHALL commit every pending change in the data repository, also changes made outside the app, as one commit on `main`, and then push `main` to its upstream. With nothing pending it SHALL make no commit and still push commits the upstream lacks.

#### Scenario: Pending changes
- **WHEN** the user has rated a posting and a file was edited by hand, and a backup runs
- **THEN** one new commit on `main` holds both changes, and the upstream has it afterwards

#### Scenario: Nothing pending
- **WHEN** the working tree is clean, the upstream lacks one earlier commit, and a backup runs
- **THEN** no commit is made and the upstream has the earlier commit afterwards

### Requirement: A backup never rewrites history
A backup SHALL NOT force-push and SHALL NOT rewrite or drop an existing commit, locally or on the remote.

#### Scenario: Upstream ahead
- **WHEN** the upstream has a commit the data repository lacks and a backup pushes
- **THEN** the push is rejected, and the local commits and the remote's commits are all unchanged

### Requirement: The commit message says what changed
A backup commit's message SHALL count the changed files by kind (ratings, scores, postings, company records, other files), and SHALL name only the kinds that changed.

#### Scenario: Ratings and a posting
- **WHEN** a backup commits three changed rating files and one new posting file
- **THEN** the message names 3 ratings and 1 posting, and no other kind

### Requirement: Backup without an upstream
When `main` has no upstream, a backup SHALL commit only, and its result SHALL say that nothing was pushed because no remote is set. The system SHALL NOT add or change a remote.

#### Scenario: Repository without a remote
- **WHEN** the data repository has no remote and a backup runs with pending changes
- **THEN** the changes are committed, the result says no remote is set, and the repository still has no remote

### Requirement: Backup only in the data repository's own git repository
A backup SHALL run only when the data repository's directory is the top level of its own git repository. Otherwise backup and status SHALL report the backup as unavailable and SHALL change nothing, also in an enclosing repository.

#### Scenario: Plain directory
- **WHEN** the data repository is a copied directory without git and the status is requested
- **THEN** the backup is reported unavailable, with the reason

#### Scenario: Directory inside another repository
- **WHEN** the data repository is a subdirectory of another git repository and a backup is requested
- **THEN** nothing is committed in that other repository, and the backup is reported unavailable

### Requirement: Backup only on main
When the data repository is not on branch `main`, or a merge, rebase or other git operation is in progress in it, a backup SHALL change nothing and SHALL report why.

#### Scenario: Another branch checked out
- **WHEN** the data repository is on another branch and a backup runs
- **THEN** no commit is made, nothing is pushed, and the result names the branch

#### Scenario: Operation in progress
- **WHEN** a merge stopped on a conflict in the data repository and a backup runs
- **THEN** no commit is made, nothing is pushed, and the result names the operation

### Requirement: One backup at a time
A backup requested while another runs SHALL be refused and SHALL NOT be queued.

#### Scenario: Second request
- **WHEN** a backup is pushing and a second backup is requested
- **THEN** the second is refused as already running, and the first finishes unaffected

### Requirement: Backup progress reported
A backup SHALL run in the background, and the status SHALL report while it runs which step it is in (staging, committing or pushing), how many files the commit holds, and the share of the push that git reports as done.

#### Scenario: Slow push
- **WHEN** a backup committing 40 files is pushing and git reports 60 percent written
- **THEN** the status reports the step pushing, 40 files and 60 percent

### Requirement: A failed backup keeps every change
A failed commit or push SHALL leave every change on disk and every commit made in the repository, SHALL be reported with its reason, and SHALL NOT stop the app. A later backup SHALL retry what is still missing. A push that does not finish within a time limit SHALL count as failed.

#### Scenario: Remote unreachable
- **WHEN** a backup commits and the push cannot reach the remote
- **THEN** the commit stays, the result reports the push failure with git's reason, the app keeps serving, and the next backup with the remote reachable pushes that commit

#### Scenario: Commit fails
- **WHEN** git refuses the commit
- **THEN** every change stays on disk and pending, the result reports the commit failure with git's reason, and the app keeps serving

### Requirement: Backup status reports what is pending
The system SHALL report whether anything is not backed up yet: uncommitted changes, or commits the upstream lacks as git last saw the upstream. Temporary files the app writes while storing a file SHALL NOT count.

#### Scenario: Change outside the app
- **WHEN** a file in the data repository is changed by hand after a successful backup
- **THEN** the status reports that something is not backed up

#### Scenario: Leftover temporary file
- **WHEN** a crashed write left a temporary file behind and a backup succeeded since
- **THEN** the status reports nothing pending, and the temporary file is in no commit

### Requirement: Backup status reports the last result
The system SHALL report the time of the last successful backup of this data repository and the last failure since then, with the step that failed and its reason. A backup succeeds when everything is committed and, with an upstream, pushed.

#### Scenario: After a successful backup
- **WHEN** a backup has committed and pushed everything
- **THEN** the status reports nothing pending, the time of that backup and no failure

#### Scenario: After a failed push
- **WHEN** the last backup's push failed
- **THEN** the status reports the earlier successful backup's time and the push failure with its reason

### Requirement: Writes and backups never interleave
No write of the app to the data repository SHALL run while a backup stages and commits. A write that arrives during that time SHALL wait and then run, so every write is either wholly in the commit or wholly outside it, and none is lost. The push SHALL NOT hold back writes.

#### Scenario: Rating during a backup
- **WHEN** a scoring pass writes scores, the user rates a posting, and a backup commits at the same time
- **THEN** every file in the commit is a complete, schema-valid file, and the rating is in the commit or still pending afterwards, never lost

#### Scenario: Rating while a push is slow
- **WHEN** a backup's push is still waiting for the remote and the user rates a posting
- **THEN** the rating is stored at once and shows as pending

### Requirement: Availability stored with the posting
A posting file MAY carry an availability: its state (available, closed or unknown), the time it was set, and who set it (a check or the user). The field SHALL be optional and SHALL NOT change the posting's schema version, so every posting file valid before this change stays valid and loads as never checked.

#### Scenario: Posting file without availability
- **WHEN** a posting file of schema version 1 or 2 holds no availability
- **THEN** it loads, and the posting counts as never checked

#### Scenario: Availability written
- **WHEN** a check finds a posting closed
- **THEN** the posting file holds the state closed, the time of the check and the check as its setter, and every other field is unchanged

### Requirement: Closed rules in the policy pack
The policy pack MAY hold a list of closed rules, each naming a host in the same form as a login-walled host and exactly one marker, a redirect marker or a page text marker, as non-empty text. The field SHALL be optional; a policy pack without it uses the default rules only. A rule naming no marker or both, or a malformed host, SHALL be rejected on load.

#### Scenario: Rule with both markers
- **WHEN** the second closed rule of the policy pack names a redirect marker and a page text marker
- **THEN** loading fails with an error naming the policy pack file and the rule's position in the list

### Requirement: Deletion leaves the repository valid
Deleting a posting SHALL remove every file and entry keyed by its ID: `postings/<id>.json`, `labels/<id>.json`, `scores/<id>.json` and its key in `extraction-labels.json`. The data repository SHALL load without a problem afterwards. Neither a backup nor a read of the repository SHALL see half a deletion. The next backup SHALL commit the removed files, counted by kind like any other change.

#### Scenario: Hand-settled values removed
- **WHEN** a posting with an entry in `extraction-labels.json` is deleted
- **THEN** the entry is gone, every other entry stays, and the data repository loads

#### Scenario: Pool read during a delete
- **WHEN** the pool is read while a posting is being deleted
- **THEN** the read succeeds and lists the posting either with all its records or not at all

#### Scenario: Backup after a delete
- **WHEN** a posting with a rating and a score is deleted and a backup runs
- **THEN** the commit removes the three files, and its message names 1 rating, 1 score and 1 posting

### Requirement: Mailbox settings stored without the password
The mailbox's server, port, user name, folder choice, mails per check, start date, handled mails and mails waiting for screening SHALL be stored in the data repository; the password SHALL never be. Such a mail SHALL be recorded by its folder's validity value and number and by a hash of its message ID, never by its sender, subject or text.

#### Scenario: File after a check
- **WHEN** the user finished the pick list of a check
- **THEN** the mailbox file in the data repository holds the handled mails as numbers and hashes, and no password, sender, subject or mail text

### Requirement: Unsettled links stored in the data repository
The list of unsettled links SHALL be stored in the data repository, one row per link, compared as duplicate detection compares links. A row SHALL hold the link, the posting title its entry carried, its source (a mailbox check or a pasted mail), its state, the number of tries, when it first entered the list, when it was last tried, and the outcome of its last try (the attempts, or the reason when no attempt was made).

#### Scenario: File after a run
- **WHEN** a mailbox run ends with one link „Nicht gelesen“
- **THEN** the unsettled links file holds that link with its title, the source mailbox, one try and its attempts

#### Scenario: Same link from two mails
- **WHEN** two runs take the same link, and both report it as not read
- **THEN** the file holds one row for it, with two tries

### Requirement: Unsettled links stored without mail text
A row of the unsettled links SHALL NOT hold the sender, subject or text of any mail, nor any address but the link itself, such as a redirect hop or an address inside an error message.

#### Scenario: No mail text
- **WHEN** a mailbox run ends with one link „Nicht gelesen“
- **THEN** the unsettled links file holds no sender, subject or mail text

#### Scenario: Browser failure on a redirect
- **WHEN** a link fails in the browser after a redirect, and the browser's message names the redirect's address
- **THEN** the row's attempt says that the browser fetch failed, without that address or the message

### Requirement: Hand outcome stored on an unsettled link's row
A row of the unsettled links list MAY hold a hand outcome („geschlossen“ or „nicht erreichbar“) and the time the user set it, beside its state, tries and attempts. The field SHALL be optional and SHALL NOT change the list's schema version, so every list file valid before stays valid.

#### Scenario: Outcome set by hand
- **WHEN** the user sets a link that is in the list as not read to „geschlossen“
- **THEN** its row still says not read, with its tries and attempts, and also holds the outcome „geschlossen“ and the time it was set

#### Scenario: File without hand outcomes
- **WHEN** an unsettled links file written before this change is loaded
- **THEN** it loads, and no row holds an outcome set by hand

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

### Requirement: New statuses need the new app version
The posting format SHALL keep schema version 2 when it allows the new application statuses: every posting stored before this change loads unchanged, and a posting with a new status is written as version 2. An app version older than this change cannot load a data repository that holds a posting with a new status or a recorded status change, or an import mapping with a new status, so the README SHALL tell the user to update every app instance that reads the data repository before changing any application status or confirming an import mapping with a new status.

#### Scenario: New status written as version 2
- **WHEN** the user sets a posting to "im Auswahlverfahren"
- **THEN** the stored posting file holds schema version 2 and the status "im Auswahlverfahren"

#### Scenario: Update note
- **WHEN** the user reads the README's section on updating the app
- **THEN** it says that an app version older than this change cannot load the data repository once a posting holds a new status or a recorded status change, or the import mapping holds a new status, and that every instance is updated first

### Requirement: Status changes stored with the posting
A posting file SHALL record each change of its application status as an entry with the new status and the time of the change, oldest first. Every path that changes the status SHALL add the entry: the status menu, the list import and „Status der Liste übernehmen“ in the import report. A write that leaves the status as it was SHALL add no entry. The field SHALL be optional and SHALL NOT change the posting's schema version, so every posting file valid before this change stays valid and loads with no recorded change. No view shows the entries yet.

#### Scenario: Status change recorded
- **WHEN** the user sets an open posting to "in Arbeit" and later to "wartet auf Antwort"
- **THEN** the posting file holds two entries, "in Arbeit" and then "wartet auf Antwort", each with the time it was set

#### Scenario: Same status again
- **WHEN** the user picks "in Arbeit" for a posting whose status is already "in Arbeit"
- **THEN** the posting file holds no new entry

#### Scenario: Status from an import
- **WHEN** a list import stores an entry whose mapped status is "abgelehnt"
- **THEN** the posting file holds one entry "abgelehnt" with the time of the import

#### Scenario: Posting file without recorded changes
- **WHEN** a posting file of schema version 1 or 2 holds no recorded change
- **THEN** it loads, and its status stays as stored

### Requirement: Tracking hosts in the policy pack
The policy pack SHALL keep schema version 1 and accept an optional `tracking_hosts` list of bare host names under the same validation rules as `login_wall_hosts`. The app SHALL use only the listed hosts and their subdomains. A missing field, null or an empty list SHALL authorize no host.

#### Scenario: Existing policy pack
- **WHEN** the app loads a pack with only login-wall hosts configured
- **THEN** the app makes no tracking requests

#### Scenario: Host boundary
- **WHEN** the list contains only `trk.example.com`
- **THEN** the app matches that host and `a.trk.example.com` and excludes `othertrk.example.com`

### Requirement: Locked entries in the unsettled links file
The unsettled links file MAY hold locked entries, each with a posting title, a resolution failure code and the time it was kept, and SHALL NOT hold an address for them. The field SHALL be optional and SHALL NOT change the list's schema version. The app SHALL leave the field out while the list holds no locked entry, so an app version that predates the field still loads such a file.

#### Scenario: Last locked entry removed
- **WHEN** the user removes the only locked entry
- **THEN** the unsettled links file holds no locked entries field

### Requirement: Cut rules in the policy pack
The policy pack MAY hold a list of cut rules. Each rule SHALL name a host in the same form as a login-walled host, a start marker as non-empty text, and optionally an end marker as non-empty text. A host MAY have several rules. The field SHALL be optional and SHALL NOT change the policy pack's schema version. The app SHALL cut nothing when the field is missing, null or an empty list. The app SHALL reject a rule on load when the rule has no start marker, an empty marker or a malformed host.

#### Scenario: Existing policy pack
- **WHEN** the app loads a pack without cut rules
- **THEN** the stored text of every read page equals the page's text without a cut

#### Scenario: Rule with an empty end marker
- **WHEN** the second cut rule of the policy pack names an empty end marker
- **THEN** loading fails with an error naming the policy pack file and the rule's position in the list

### Requirement: Source type of a mail text
The posting format SHALL accept the source type "mail" for a posting whose text comes from an alert mail. The format SHALL require at least one link for such a posting. The format SHALL keep its schema version. The README SHALL tell the user to update every app instance that reads the data repository before the first alert run of the new version, because an older app version cannot load a data repository that holds such a posting.

#### Scenario: Posting without a link
- **WHEN** a posting file has the source type "mail" and no link
- **THEN** loading reports the file as invalid

#### Scenario: Update note
- **WHEN** the user reads the README's section on updating the app
- **THEN** the section says that an older app version cannot load the data repository once a posting holds the source type "mail", and tells the user to update every instance first

### Requirement: Results of an earlier text not written
The app SHALL store a score or a screening result only when the posting's stored text is still the text that was scored or screened. The app SHALL NOT treat a correction of the title, company or place as a changed text.

#### Scenario: Text replaced during a pass
- **WHEN** a pass scores a posting, and a run replaces the posting's mail text before the pass stores its scores
- **THEN** the pass stores no score for that posting and reports it as failed, and the next pass over unscored postings scores it

#### Scenario: No score of a pass stored
- **WHEN** a run replaces the text of the only posting that a pass scores
- **THEN** the app records no pass and keeps the count of corrections

#### Scenario: Text replaced during a single score
- **WHEN** a run replaces a posting's text while the user scores that posting
- **THEN** the app stores no score, and its answer says that the scoring failed and that the user can repeat it

#### Scenario: Text replaced during a screening
- **WHEN** a run replaces a posting's text while a pass screens the earlier text
- **THEN** the app keeps the screening result of the new text

#### Scenario: Company corrected during a screening
- **WHEN** the user corrects a posting's company while a pass screens the posting
- **THEN** the app stores the screening result and keeps the corrected company

### Requirement: Score of a replaced text
The app SHALL delete a posting's score in the same guarded step that replaces its text. The app SHALL NOT store the new text together with the old score at any moment. The app SHALL keep the old text and its score when it cannot write the new text.

#### Scenario: Text replaced
- **WHEN** the app replaces the text of a scored posting
- **THEN** the posting holds the new text and has no score

#### Scenario: New text not written
- **WHEN** the app replaces the text of a scored posting, and writing the posting fails
- **THEN** the posting holds the old text and its score
