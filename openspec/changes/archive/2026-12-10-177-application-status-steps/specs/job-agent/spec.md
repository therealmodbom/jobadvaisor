## MODIFIED Requirements

### Requirement: No silent data changes
The agent SHALL NOT create, change or delete labels, policy rules, profile data, application statuses or availabilities on its own, and SHALL NOT start a check of availability. Changes to user data happen only through the rating flow, the pool and the posting page.

#### Scenario: Request to relabel
- **WHEN** the user asks the agent to mark a posting as positive
- **THEN** the agent points to the rating flow and stores no label itself

#### Scenario: Request to mark as applied
- **WHEN** the user asks the agent to set a posting to "wartet auf Antwort"
- **THEN** the agent points to the pool and stores no status itself

#### Scenario: No tool writes an availability
- **WHEN** the agent's tools are listed
- **THEN** none of them writes an availability or starts a check

### Requirement: Best-fitting open postings over the pool
The agent SHALL list the best-fitting open postings across the whole pool without a run, in the order of the pool's ranking, each with score, the user's rating, application status and a link to its page. It SHALL leave out postings with any other application status ("in Arbeit", "wartet auf Antwort", "im Auswahlverfahren", "abgelehnt", "erledigt") unless asked. For a status the user names, it SHALL list the best-fitting postings of that status and SHALL leave out the same postings as for open ones: closed postings, postings rated negative, excluded postings and postings held by the content guard. It SHALL answer questions about stored ratings (chips and notes), for example which postings the user marked "too junior".

#### Scenario: Which to apply to
- **WHEN** the user asks which posting they should apply to and no run exists
- **THEN** the answer lists the top open postings of the pool with score, rating and a link each

#### Scenario: Applications in progress
- **WHEN** the user asks which applications they are preparing
- **THEN** the answer lists the postings with the status "in Arbeit" that are not closed, with score, rating and a link each, and no open posting and no sent application („wartet auf Antwort“, „im Auswahlverfahren“)

#### Scenario: Ratings by chip
- **WHEN** the user asks which postings they marked with a chip
- **THEN** the answer lists the postings whose stored label carries that chip
