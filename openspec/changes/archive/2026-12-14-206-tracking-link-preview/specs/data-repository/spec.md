## ADDED Requirements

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
