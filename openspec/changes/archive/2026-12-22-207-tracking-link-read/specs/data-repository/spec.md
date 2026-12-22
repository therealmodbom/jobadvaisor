## ADDED Requirements

### Requirement: Cut rules in the policy pack
The policy pack MAY hold a list of cut rules. Each rule SHALL name a host in the same form as a login-walled host, a start marker as non-empty text, and optionally an end marker as non-empty text. A host MAY have several rules. The field SHALL be optional and SHALL NOT change the policy pack's schema version. The app SHALL cut nothing when the field is missing, null or an empty list. The app SHALL reject a rule on load when the rule has no start marker, an empty marker or a malformed host.

#### Scenario: Existing policy pack
- **WHEN** the app loads a pack without cut rules
- **THEN** the stored text of every read page equals the page's text without a cut

#### Scenario: Rule with an empty end marker
- **WHEN** the second cut rule of the policy pack names an empty end marker
- **THEN** loading fails with an error naming the policy pack file and the rule's position in the list
