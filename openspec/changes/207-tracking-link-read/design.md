# Design

## Context

[ADR 0025](../../../docs/decisions/0025-a-run-reads-through-the-first-redirect-address-of-a-tracking-link.md) records why a run reads through the first redirect address and which refusals stay. #206 resolves a picked tracking link in the preview (`alert_mail._resolve`), cleans the first address on an unlisted host (`_destination`) and discards the raw address. This change keeps that address as the entry's login address and lets the run read through it.

## Goals / Non-Goals

Goals: a posting behind a fresh tracking link reaches the pool with its text and its cleaned link, and no login address leaves server memory. The personal parts of the logged-in page never reach the content guard, a model or the data repository.

Non-goals: the fallback to the mail's text (#208), a kept user session (#214), persistence across a restart (#179), an editor for the cut rules (#146).

## Decisions

### D1 The resolver hands the login address to its caller

`_resolve` returns the address it hands to `_destination`, unchanged, as a third value beside the cleaned link and the error. `_resolver`'s per-mail cache keeps it with the result. `Entry` gets `login: str | None`, declared with `field(repr=False)`, so a repr of an entry in a log or an assertion message shows no address. `_model_path` gives each group the login address of its first pick in mail order. A fixed-rule entry and an entry on an unlisted host have none.

The login address is the address `_destination` receives, so it is public and passed the sign-in and navigation checks of #206.

### D2 Where the preview keeps the addresses

`preview` takes a keyword `hold: Callable[[dict[str, str]], None] | None`. After the finder, it calls `hold` once with `{normalize_url(entry.url): entry.login}` for the entries that have one, and never puts an address into its answer or its record line. The fake finders in the tests take the keyword too. The `Finder` type of `mailbox_checks` gains the keyword.

- **Pasted preview:** `create_app` keeps one `PastedLogins` object (in `alert_runs.py`, a dict behind a lock). The preview route passes its `replace` as `hold`, so each pasted preview replaces the addresses of the previous one, also with an empty dict. The bound is one mail's `MAX_ENTRIES`.
- **Mailbox check:** `_Check` gets `logins: dict[str, str]`, never part of `state`. `_read_mail` and `read_oversized` collect the mail's addresses through `hold` and add them under the lock with `setdefault`, so the first mail that offers a link holds its address, as `_marked_offered` makes the first mail the offering one. `_close` clears `logins`, which covers a finished pick list, a replaced one and an account change.

Rejected: putting the addresses into the preview answer or `check.state`. `MailboxChecks.read` deep-copies the state into the API answer.

### D3 The run takes the addresses at its start

`AlertRuns.start` takes a keyword `logins: Callable[[list[RunEntry]], dict[str, str]] | None`. It calls it after the slot is claimed and the start write succeeded, and keeps the result in `self._logins`, beside `_held` and outside `_state`, because `read` returns `_state` to the API. A refused start (busy, unreadable list) never calls it, so the addresses stay with their preview. A `tracking` entry gets no address.

- The paste route passes `pasted.take`, which removes and returns the addresses of the entries' links. A retry from „Offene Links“ uses the same route. It finds an address only while the pasted preview that produced it was never run, so after the first run of an entry no retry holds one.
- `MailboxChecks.finish` passes a function that returns the addresses of the chosen entries from `check.logins`; `_close` then drops the rest.
- The worker pops the address of an entry under the lock when it reaches the entry and passes it to `add_entry`. A settled entry and a `same_as` entry pop nothing. The `finally` of `_run` and the `except` of `start` clear `_logins` where they clear `_held`.

A text duplicate stored anyway (the run view's second run) holds no address and reads the cleaned link. This is a known limit: keeping the address past the run would let any later run of the same link log in.

### D4 The read through the login address

`add_entry(intake, entry, login=None)` passes a `LoginRead(address, clean)` to `add_from_url(..., login=...)`, which hands it to `find_posting`. `LoginRead` is a frozen dataclass with `address` declared `repr=False`; `clean` is `alert_mail.clean_link`, passed in because `fetch`, `ladder` and `postings` cannot import `alert_mail` (it imports them). `add_from_url` runs its duplicate and hand-settled checks first, as today, so a stored or settled link sends no login request.

`find_posting` tries the step `login` before `fetch_posting`, with no login-wall check (issue decision 12). The step calls `fetch.read_through_login(address, link, clean)`:

1. `download_rendered(address, own_host=url_host(link))` reads the page in a new browser, as every call does.
2. The read counts only when `normalize_url(clean(final_url)) == normalize_url(link)`. Otherwise it raises `FetchError(LOGIN_ELSEWHERE)`, `"login link ended elsewhere"`.
3. `page_from_html(link, html)` reads the text with the entry's link as the page's address, so `Page.url`, `posting_urls` and the cut rules all see the cleaned link.

The step records one `Attempt("login", link, outcome)`. A success returns the page and ends `find_posting`. A failure adds the attempt and goes on with today's path (issue decision 14): the ladder on `link`, then the intake loop, which receives the attempts and never the address. A login attempt counts in `is_gone` like any attempt on the link.

The step's outcome is always a fixed text. `read_through_login` maps `browser failed: <message>` to `browser failed`, since the browser's message can name the address, and any other exception to `fetch failed: <type name>`. The other outcomes (`HTTP <status>`, `too many redirects`, the refusals, `no posting text`, the closed outcomes) are fixed already.

Only the browser requests the login address. No plain HTTP request carries it, so the httpx loggers never see it.

### D5 The guard exception

`download_rendered` gets the keyword `own_host`. With it, the guard treats the call as guarded from the start: the start address is exempt as today (`_refusal`'s start rule), and every later main-frame hop goes through `blocked`. `blocked` keeps its order: excluded host, closed redirect, then `_refusal`. `_refusal` lets a public hop on `own_host` itself (`url_host` equality, no subdomain) pass with any parameters. A hop to any other host still needs `navigation_allowed`.

Reason: the chain of a logged-in page redirects within the platform's host with parameters after the start address. A read with today's guard ends at such a hop as `redirect with personal parameters`. Rejected: no parameter rule for the whole read, which would send the token-bearing chain to any host the platform redirects to. Rejected: the host's subdomains, which the read does not need.

Frames, popups, subresources, service workers and WebSockets keep the refusal of tracking hosts (`excluded_hosts` stays set by `add_entry`). The browser starts per call and closes at its end, so no cookie or session outlives the read (issue decision 3).

### D6 The pick list flag

`preview` computes `login_walled` as `is_login_walled(url, walled) and key not in logins`. The frontend preselects by that flag already (`lib/alert.ts`), so a held address shows the entry preselected and without the hint. With the host off the login-wall list, nothing changes.

### D7 Cut rules

`PolicyPack.cut_rules: list[CutRule] | None`, with `CutRule(host, start, end=None)`: `host` under `HOST_PATTERN`, `start` and `end` non-empty strings. The schema keeps version 1. The implementer regenerates the schema (`uv run --directory backend python -m jobadvaisor.data.schemas`) and checks `test_schemas.py::test_committed_schemas_match_the_models`. The README „Update“ section names the field beside `tracking_hosts`: an older app rejects a pack that holds it. No API and no editor writes the field (#146); the user edits `policy-pack.json`.

`fetch.cut_rules` is a context variable like `closed_rules`, and `ladder.closed_rules_of(pack)` sets both, so every thread that reads pages with the pack's closed rules cuts too. `fetch.cut(url, text)` applies the rules of `url`'s host (`host_matches`, subdomains included, as for closed rules) in pack order. Each rule finds its start marker ignoring case (`casefold`), then its end marker after it, and removes the text from the start of the start marker through the end of the end marker, or to the end of the text without an end marker. A rule whose start marker or end marker is missing cuts nothing (issue decision 11; the same reasoning holds for a missing end marker, since cutting to the end could remove the employer's text).

`page_from_html` checks the closed text marker on the uncut text, as today, then cuts each candidate text (the JSON-LD description, the LinkedIn body, the visible text) before the `MIN_PAGE_TEXT` test. The intake loop's page view cuts its `html_text` fallback by the final address too. The content guard and the intake model receive only the cut text, because both read `Submission.text` or the loop's view.

### D8 Frontend

`components/attempts.tsx` gets the step `login`, „Abruf über den Login-Link der Mail“, and the reason `login link ended elsewhere`, „Login-Link führte nicht zur Anzeige“. The `api.ts` comment on `login_walled` says that a held login address clears it. No other view changes, and no API body changes.

### D9 Module texts

The `alert_mail.py` module docstring and the `_resolver` docstring say that the first redirect address is handed to the caller and kept in memory. The `fetch.py` docstrings of `download_rendered` and `_refusal` name `own_host`.

## Risks / Trade-offs

- A login address is a login to the user's account while it lives. It stays in memory from the preview until the run reads its entry, the next pasted preview, the pick list's end or a restart. Mitigation: D2 and D3 keep it off every answer and file, and the run pops it once.
- The platform can redirect a logged-in read through an address on another host with parameters. The read then fails and the entry takes today's path.
- A renamed marker on the page leaves the personal part in the stored text until the rule is adjusted (issue decision 11). #217 lets the user correct a stored text.
- One run reads through each login address once. A text duplicate stored anyway and a retry read the cleaned link (D3).

## Regression coverage

The cut and the guard are deterministic code. Their tests run in the default `pytest`, and the change changes no prompt, so it needs no eval.

- `test_tracking_secrecy.py` gains a read through a login address on fictional `example.com` hosts, in the real browser with the launch patch of `test_tracking_runs.py`: a tracking host redirects to a login address with marker parameters, which redirects on its own host with further marker parameters to the posting page. The test asserts that no marker reaches the data repository, `unsettled-links.json`, the run state, the preview answers, the mailbox check state, a log record at DEBUG or the intake model's and the content guard's input, and that the browser sent no request to the tracking host. A mutation check removes the `repr=False`, the fixed browser reason and the `Page.url` replacement one at a time, and the test fails each time.
- Further tests: a read that ends on the sign-in page stores nothing from it and reaches the ladder; two reads use two browsers; a held address on a login-walled host is read and preselected; a hop with parameters to another host is refused; a page with both personal parts under two cut rules gives a stored text, a guard input and a model input without either part; a page without a start marker is stored uncut; a pasted preview replaces the previous one's addresses; a refused run start keeps them; a finished pick list drops them; a retry after the run holds none.
