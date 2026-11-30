# Spec Delta

## MODIFIED Requirements

### Requirement: A hand setting lasts until the next check
A hand setting SHALL NOT take a posting out of later checks. The next check that reaches the posting SHALL replace the hand setting with its own result, as for any other posting, except that an unknown result keeps a closed posting closed. An intake that adds a live link to the posting SHALL replace it too. A check SHALL NOT replace an availability the user or an intake set after that check started.

#### Scenario: Wrongly closed posting reopened
- **WHEN** a check closed a posting the employer still lists, the user sets it to available, and the user starts another check whose fetch of the link answers HTTP 404 again
- **THEN** the check fetches the posting and stores it as closed again

#### Scenario: Hand-closed posting still online
- **WHEN** the user closes a posting by hand whose page still shows it, and later starts a check
- **THEN** the check finds it available, stores it as set by the check, and the pool lists it as open again

#### Scenario: Set by hand during a check
- **WHEN** a check runs, the user sets a posting it covers to available before the check reaches it, and the posting's link answers HTTP 404
- **THEN** the posting stays available, set by the user, and the next check covers it again

#### Scenario: Hand-closed posting gets a live link
- **WHEN** the user closes a posting by hand, and then adds a second link for it whose page shows the posting
- **THEN** the posting is available, set by a check, and the next check covers both links
