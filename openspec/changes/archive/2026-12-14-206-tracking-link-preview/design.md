# Design

## Context

[ADR 0024](../../../../docs/decisions/0024-tracking-requests-in-mail-previews.md) documents the exception to mail link cleaning.

## Goals / Non-Goals

Both preview sources need the same posting identity before grouping. This step reads no destination page and retains no raw link for later use.

## Decisions

### Policy

`PolicyPack.tracking_hosts` uses the nullable list and `HOST_PATTERN` of `login_wall_hosts`. The app uses `pack.tracking_hosts or []` because the code holds no default host. GET and PUT on `/policy-pack/tracking-hosts` share the login-wall body and validation pattern. PUT trims, lowercases, drops blanks, deduplicates in order and rejects invalid lists atomically. The gated writer updates only this field. IntakeView reuses the editor pattern for „Tracking-Hosts“ with „Die Vorschau kann beim Anbieter Klicks auslösen.“

The policy pack keeps schema version 1. The implementer runs `uv run --directory backend python -m jobadvaisor.data.schemas` and checks `test_schemas.py::test_committed_schemas_match_the_models`. Older readers reject unknown fields, so README „Update“ tells users to update every instance before saving even an empty list.

### Finder

`alert_mail.preview` reads the current pack via `read_policy_pack` once per mail and passes the hosts to `find_postings` (default empty for offline callers). Both pasted mail and mailbox checks already use this path. The module docstring must distinguish header requests from page reads.

The finder keeps rule selection, guard screening and model input unchanged. The model path resolves validated numbered picks before grouping. Fixed-rule entries retain their existing canonical links and cause no tracking requests. Unread links and invalid picks cause no request. A per-mail map reuses identical raw picks. The finder groups successful results by cleaned URL, keeps first occurrence order, collapses equivalent titles and preserves ambiguity for different titles. The finder drops a failure whose normalized title equals that of a resolved entry or of an earlier failure, because the image, title and company links of one posting share its title. The cost: two different postings with one title, one resolved and one failed, show only the resolved one. The other failures keep their positions. The existing final cap and truncation flag apply after grouping.

### Request boundary

A private resolver in `alert_mail.py` sends streaming GETs with redirects off and no shared cookies, credentials or referrer. The resolver validates each actual request URL with `public_link` and `fetch.host_matches`, rejects user info, malformed ports or conflicting parsed hosts, and closes each response without reading its body. The resolver joins relative Location values against the current request and accepts 301, 302, 303, 307 and 308 only. The first unlisted public target ends the chain without a request. The last allowed response may yield a target. Another listed hop after `fetch.MAX_REDIRECTS` fails.

The resolver uses five seconds per HTTP timeout phase because it needs only headers. Requests run sequentially without the run throttle. Large mails can take longer because the output cap follows grouping. Each failure affects only its own entry.

The resolver applies `dropped` to the destination with empty text and checks decoded, case-folded path segments for `login`, `log-in`, `signin`, `sign-in`, `anmelden`, `account`, `konto`. It passes remaining targets to `clean_link`. These checks apply only to resolved targets so unlisted mail keeps its current behavior.

The implementation must prevent HTTP client request logging and transport debug output from recording URLs or Location headers, including on errors. A local transport boundary can bypass client request logging and suppress transport records for this operation. The resolver converts errors to fixed codes inside that boundary and exposes at most the exception class. No raw address enters tracing, serialized state or exceptions that escape the resolver.

### Entry contract

A non-null `resolution_error` flags a locked row. The entry carries `url: null`, its title, false ambiguity and login-wall flags and null duplicate and settlement. Other entries keep their URL and have no error. Both pick lists use „Kein Stellenlink“ and „Text einfügen“.

| Code | Condition | Reason |
|---|---|---|
| timeout | HTTP timeout | Die Anfrage hat zu lange gedauert. |
| request_failed | Transport or error status | Der Link konnte nicht abgerufen werden. |
| no_redirect | Other status or missing Location | Der Link leitet nicht weiter. |
| too_many_redirects | Hop limit | Der Link leitet zu oft weiter. |
| invalid_target | Malformed or non-public address | Das Ziel ist keine öffentliche Webadresse. |
| not_posting | Dropped or excluded path | Das Ziel ist keine Stellenanzeige. |

The preview skips URL lookups for failures. Both `_marked_offered` passes and `MailboxChecks.finish` skip them before normalization. The UI skips link rendering and selection for failures and uses row positions to distinguish them. Successful entries feed existing duplicate, settlement, login-wall, offer, run and unsettled-link logic unchanged.

The mailbox marks a mail handled after the pick list finishes even if a resolution failed. Before that, `MailboxChecks.finish` writes each locked entry of a handled mail to the optional `locked` list of `unsettled-links.json` (`keep_locked`): title, reason code and time, never an address. It skips a title that an entry with a link of the same pick list carries, keeps one entry per `title_key`, and writes before the run starts, so an unwritable list refuses the finish with nothing marked. The field stays absent while empty, so an older app still reads the file. „Offene Links“ lists the entries under „Ohne Link (n)“ with „Text einfügen“ and „Entfernen“ (`DELETE /unsettled-links/locked`), and the badges count them. A pasted mail keeps no locked entry: the user holds that mail in the text field. The next check reads an unhandled mail again if the user leaves the pick list unfinished.

### Runs

The backend checks both supplied and cleaned hosts before run registration. A newly submitted listed address becomes a failed entry with an empty URL and a fixed title before state serialization. The UI omits its link. The run excludes these entries from key comparison, held keys and list writes. A retry of an existing cleaned row keeps that row and records the failed try. The worker also checks the current list before `add_from_url` and returns failed with `tracking host` for runnable listed entries, including retries. The existing settled and repeated-entry rules still apply. The run passes the exclusion list through its fetch guards for secondary requests, redirects and browser routes. Other intake sources retain their current behavior.

## Risks / Trade-offs

The host list includes subdomains. A broad entry can authorize more requests than intended. The editor warns about clicks. The public-link check retains its existing DNS limitations.

## Regression coverage

Default pytest uses the existing unknown-redirect fixture, a fake model and a recording transport for identity, request boundaries, reasons, marker secrecy, mailbox offers and run refusal. API and frontend tests cover live policy edits and both pick lists. The alert-mail eval data, prompt and metrics stay unchanged because the model still receives the same masked host and path and returns numbered picks before resolution.
