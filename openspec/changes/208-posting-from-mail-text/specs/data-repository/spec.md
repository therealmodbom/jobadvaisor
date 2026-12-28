## ADDED Requirements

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
