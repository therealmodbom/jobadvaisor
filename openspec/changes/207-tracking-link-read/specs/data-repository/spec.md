## ADDED Requirements

### Requirement: Cut rules in the policy pack
The policy pack MAY hold a list of cut rules. Each rule SHALL name a host in the same form as a login-walled host, a start marker as non-empty text, and optionally an end marker as non-empty text. A host MAY have several rules. The field SHALL be optional and SHALL NOT change the policy pack's schema version. A missing field, null or an empty list SHALL cut nothing. A rule without a start marker, with an empty marker or with a malformed host SHALL be rejected on load.

#### Scenario: Existing policy pack
- **WHEN** the app loads a pack without cut rules
- **THEN** the app stores every page text as it reads it today

#### Scenario: Rule with an empty end marker
- **WHEN** the second cut rule of the policy pack names an empty end marker
- **THEN** loading fails with an error naming the policy pack file and the rule's position in the list
