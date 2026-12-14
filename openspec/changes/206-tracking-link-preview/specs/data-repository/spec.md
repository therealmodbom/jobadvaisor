## ADDED Requirements

### Requirement: Tracking hosts in the policy pack
The policy pack SHALL keep schema version 1 and accept an optional `tracking_hosts` list of bare host names under the same validation rules as `login_wall_hosts`. The app SHALL use only the listed hosts and their subdomains. A missing field, null or an empty list SHALL authorize no host.

#### Scenario: Existing policy pack
- **WHEN** the app loads a pack with only login-wall hosts configured
- **THEN** the app makes no tracking requests

#### Scenario: Host boundary
- **WHEN** the list contains only `trk.example.com`
- **THEN** the app matches that host and `a.trk.example.com` and excludes `othertrk.example.com`
