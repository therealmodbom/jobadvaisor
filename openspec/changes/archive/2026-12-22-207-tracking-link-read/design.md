# Design

## Context

[ADR 0025](../../../../docs/decisions/0025-a-run-reads-through-the-first-redirect-address-of-a-tracking-link.md) records why a run reads through the first redirect address and which refusals stay. #206 resolves a picked tracking link in the preview (`alert_mail._resolve`), cleans the first address on an unlisted host (`_destination`) and discards the raw address. This change keeps that address as the entry's login address and lets the run read through it.

## Goals / Non-Goals

Goals: a posting behind a fresh tracking link reaches the pool with its text and its cleaned link, and no login address leaves server memory. The personal parts of the logged-in page never reach the content guard, a model or the data repository.

Non-goals: the [proposal](proposal.md) lists them.

## Decisions

### D1 The resolver hands the login address to its caller

`_resolve` returns the address it hands to `_destination`, unchanged, as a third value beside the cleaned link and the error. `_resolver`'s per-mail cache keeps it with the result. `Entry` gets `login: str | None`, declared with `field(repr=False)`, so a repr of an entry in a log or an assertion message shows no address. `_model_path` gives each group the login address of its first tracking link in mail order, also when a direct link to the same posting comes before it. A fixed-rule entry and an entry on an unlisted host have none.

The login address is the address `_destination` receives, so it is public and passed the sign-in and navigation checks of #206. A target that a fixed rule reads (`rule_for`) gives no login address: the rule can rewrite the host, and D5 lets parameters through on the entry link's own host only.

### D2 Where the preview keeps the addresses

`preview` takes a keyword `hold: Callable[[dict[str, str]], None] | None`. It calls `hold` once after the finder, with `{normalize_url(entry.url): entry.login}` for the entries that have one, and never puts an address into its answer or its record line. The fake finders in the tests take the keyword too. The `Finder` type of `mailbox_checks` gains the keyword.

- **Pasted preview:** `create_app` keeps one `PastedLogins` object (in `alert_runs.py`, a dict behind a lock, with a `__repr__` that shows only the count). The preview route calls `begin()` before the finder runs: it clears the held addresses and returns a new generation number. The route passes `hold = partial(pasted.replace, generation)`, and `replace` stores its addresses only while that generation is still the newest. So each pasted preview drops the addresses of the previous one, also when it fails or finds no tracking link, and an older preview that finishes after a newer one stores nothing. The bound is one mail's `MAX_ENTRIES`.
- **Mailbox check:** `_Check` gets `logins: dict[str, tuple[datetime, str]]`, declared `field(repr=False)` and never part of `state`. `_read_mail` and `read_oversized` collect the mail's addresses through `hold` and add them under the lock, each with the mail's `received` time. A link keeps the address of the mail received last, because the check reads the oldest mail first (`find_candidates`) and an older link expires sooner. `_close` clears `logins`, which covers a finished pick list, a replaced one and an account change. `_run` clears them too when the check does not become the pending one (failed, or done without mails), so a failed check keeps no address until a restart.

Rejected: putting the addresses into the preview answer or `check.state`. `MailboxChecks.read` deep-copies the state into the API answer.

### D3 The run takes the addresses at its start

`AlertRuns.start` takes a keyword `logins: Callable[[list[RunEntry]], dict[str, str]] | None`. It calls it after the slot is claimed and the start write succeeded, and keeps the result in `self._logins`, beside `_held` and outside `_state`, because `read` returns `_state` to the API. A refused start (busy, unreadable list) never calls it, so the addresses stay with their preview. A `tracking` entry gets no address.

- The paste route passes `pasted.take`, which removes and returns the addresses of the entries' links. A retry from „Offene Links“ uses the same route, and the route cannot tell it from a first run. A retry therefore finds an address only while the pasted preview that produced it was never run: after the first run of an entry, no retry holds one. This deviates from issue decision 6; the review of the spec pull request (#223) accepted it. Such a retry takes the address even when its read fails, so a later run from the same preview reads the cleaned link. Rejected: an extra field in the run body for retries, because issue decision 2 keeps the bodies unchanged and the deviation stores nothing outside memory. Also rejected: refusing addresses to links that have a row in „Offene Links“, because a fresh mail for a posting that failed before is the case this change exists for.
- `MailboxChecks.finish` builds the dict of the chosen entries' addresses under its own lock and passes a function that returns it and takes no lock, since `finish` holds the non-reentrant mailbox lock while `start` runs. `_close` then drops the rest.
- The worker pops the address of an entry under the lock when it reaches the entry and passes it to `add_entry`. A settled entry and a `same_as` entry pop nothing. The `finally` of `_run` and the `except` of `start` clear `_logins` where they clear `_held`.

A text duplicate stored anyway (the run view's second run) holds no address and reads the cleaned link. This is a known limit: keeping the address past the run would let any later run of the same link log in.

### D4 The read through the login address

`add_entry(intake, entry, login=None)` passes a `LoginRead(address, clean)` to `add_from_url(..., login=...)`, which hands it to `find_posting`. `LoginRead` is a frozen dataclass with `address` declared `repr=False`; `clean` is `alert_mail.clean_link`, passed in because `ladder` and `postings` cannot import `alert_mail` (it imports them). `add_from_url` runs its duplicate and hand-settled checks first, as today, so a stored or settled link sends no login request.

`find_posting` tries the step `login` before `fetch_posting`, with no login-wall check (issue decision 12). The step calls `ladder.read_through_login(address, link, clean)`. It lives in `ladder.py`, not in `fetch.py`, because it compares with `duplicates.normalize_url`, and `duplicates` imports `fetch` through `bundesagentur`:

1. `fetch.download_rendered(address, own_host=url_host(link))` reads the page in a new browser, as every call does.
2. The read counts only when `normalize_url(clean(final_url)) == normalize_url(link)`. Otherwise it raises `FetchError(LOGIN_ELSEWHERE)`, `"login link ended elsewhere"`.
3. `page_from_html(link, html)` reads the text with the entry's link as the page's address, so `Page.url`, `posting_urls` and the cut rules all see the cleaned link.

The step records one `Attempt("login", link, outcome)`. A success returns the page and ends `find_posting`. A failure adds the attempt and goes on with today's path (issue decision 14): the ladder on `link`, then the intake loop, which receives the attempts and never the address.

A failed login read must not change the verdict on the link itself: an expired token can answer 404, and a browser failure would dispute a real 404 of the cleaned link. So `ladder._on` leaves out the attempts of the step `login`, except the closed outcomes (`CLOSED_OUTCOMES`), which a logged-in page states about the posting itself. `is_gone`, `gone_disputed` and the alert run's `unclear` follow from `_on`. The frontend's `isGone` (`attempts.tsx`) applies the same rule: it leaves out an attempt of the step `login`, except one with a closed outcome.

The step's outcome is always a fixed text. `read_through_login` maps `browser failed: <message>` to `browser failed`, since the browser's message can name the address, and any other exception to `fetch failed: <type name>`. The other outcomes (`HTTP <status>`, `too many redirects`, the refusals, `no posting text`, the closed outcomes) are fixed already.

Only the browser requests the login address. No plain HTTP request carries it, so the httpx loggers never see it.

### D5 The guard exception

`download_rendered` gets the keyword `own_host`. The guard takes the call's own `url` (the login address) as the exempt start when `own_host` is set, in place of `guarded_link`. `add_entry` sets `guarded_link` to the cleaned link. Every later main-frame hop goes through `blocked`. `blocked` keeps its order: excluded host, closed redirect, then `_refusal`. `_refusal` lets a public hop on `own_host` itself (`url_host` equality, no subdomain) pass with any parameters. A hop to any other host still needs `navigation_allowed`.

The chain of a logged-in page redirects within the platform's host with parameters after the start address, and today's guard ends the read at such a hop as `redirect with personal parameters`. ADR 0025 names the rejected wider rule. Subdomains of `own_host` stay under `navigation_allowed`, because the read does not need them.

Two more rules keep the address inside the read while `own_host` is set:

- `route.fetch(max_redirects=0)` in `check` sends the login address now. A Playwright `Error` there aborts the route and records `browser failed`, so its call log, which names the address, never reaches a log or stderr.
- A request of the page to another host than `own_host` goes out without a `Referer` header, because the page's own address can still carry the token. Requests to `own_host` keep it. The rule holds per hop: `_follow_outside` drops the header before each redirect hop to another host, also when the request started on `own_host`. `check` sends every request that is not the page's own navigation through `_follow_outside` while `own_host` is set, also while no tracking host is listed, since `route.continue_` lets Chromium follow a redirect unseen.

Five more rules keep the address from a document or a request of another host while `own_host` is set:

- `_follow_outside` applies `_refusal(target, None, own_host)` to every redirect target of a page request. A refused target ends that request only, and the read goes on. A main-frame hop that `blocked` refuses still ends the read. The first address of a page request is not checked, so a page loads a resource of another host with a query.
- `check` aborts a frame or popup navigation to another host than `own_host`, and `_follow_outside` aborts a redirect of a frame or popup to another host, with or without parameters. A document of another host could read the page's address from `document.referrer`, and a `<meta name="referrer">` or a `referrerpolicy` attribute of the page can override a `Referrer-Policy` response header, so the app does not rely on one. The read takes no text from such a frame: `download_rendered` returns the content and the address of the tab's main document only.
- `check` ends a navigation of the main frame to another host that the page starts itself, when the request has a `Referer` or is not a GET. `check` then opens it again as a new navigation, after the checks of `blocked`. The reopened request is a GET without a referrer and without a body. A plain GET without a `Referer` goes out directly.
- `check` aborts a request whose content type is `application/csp-report` or whose resource type is `ping`, for every host. A CSP violation report to a `report-uri` address names the page's address in its body, and a hyperlink ping names it in `Ping-From`. The own host is included, because it can answer a report with a redirect to another host. Playwright gives `navigator.sendBeacon` the type `ping` too, so a login read sends no beacon.
- An init script removes `window.SharedWorker` from every page and frame, because the route sees no request of a shared worker.

Frames, popups, subresources, service workers and WebSockets keep the refusal of tracking hosts (`excluded_hosts` stays set by `add_entry`). The browser starts per call and closes at its end, so no cookie or session outlives the read (issue decision 3).

### D6 The pick list flag

`preview` computes `login_walled` as `is_login_walled(url, walled) and key not in logins`. The frontend preselects by that flag already (`lib/alert.ts`), so a held address shows the entry preselected and without the hint. Nothing changes for a host that is not on the login-wall list.

A mailbox check holds addresses from several mails, and each mail's preview sees only its own. `_Check.keep_logins` therefore clears the flag on every entry of the check whose link has a held address, also on an entry of another mail.

### D7 Cut rules

`PolicyPack.cut_rules: list[CutRule] | None`, with `CutRule(host, start, end=None)`: `host` under `HOST_PATTERN`, `start` and `end` non-empty strings. The schema keeps version 1. The implementer regenerates the schema (`uv run --directory backend python -m jobadvaisor.data.schemas`) and checks `test_schemas.py::test_committed_schemas_match_the_models`. The README „Update“ section names the field beside `tracking_hosts`: an older app rejects a pack that holds it. No API and no editor writes the field (#146); the user edits `policy-pack.json`.

`fetch.cut_rules` is a context variable like `closed_rules`, and `ladder.closed_rules_of(pack)` sets both, so every thread that reads pages with the pack's closed rules cuts too. `fetch.cut(url, text)` applies the rules of `url`'s host (`host_matches`, subdomains included, as for closed rules) in pack order. Each rule finds its start marker ignoring case (`re.search(re.escape(marker), text, re.IGNORECASE)` on the original text; `casefold` would change the length of a text with „ß“ and shift the cut), then its end marker after it, and removes the text from the start of the start marker through the end of the end marker, or to the end of the text without an end marker. A rule whose start marker or end marker is missing cuts nothing (issue decision 11; the same reasoning holds for a missing end marker, since cutting to the end could remove the employer's text).

`page_from_html` checks the closed text marker on the uncut text, as today, then cuts each candidate text (the JSON-LD description, the LinkedIn body, the visible text) before the `MIN_PAGE_TEXT` test. The intake loop's page view cuts its `html_text` fallback by the final address too. The content guard and the intake model receive only the cut text, because both read `Submission.text` or the loop's view. The job-board adapter and `research_company` build their page text without `page_from_html`, so each calls `cut` itself. The loop's view lists the page's links (`page_links`) only for a host that no cut rule names (`fetch.has_cut_rule`). A page of a host with a cut rule reaches the guard and the model without links, because a link's text or address can come from a part that a rule removes. `page_links` reads the HTML with its navigation and footer, and the cut works on one of three texts (the JSON-LD description, the LinkedIn body, the visible text), so a link has no place in the cut text. The loop therefore drops every link of such a page. It maps no single link to the text, and it does not test whether a rule cut this page, because that test would have to cover each of the three texts.

### D8 Frontend

`components/attempts.tsx` gets the step `login`, „Abruf über den Login-Link der Mail“, and the reason `login link ended elsewhere`, „Login-Link führte nicht zur Anzeige“. The `api.ts` comment on `login_walled` says that a held login address clears it. The intro of the login-wall host editor in `views/IntakeView.tsx` no longer says „nie abgerufen“ and names the read of an alert-mail entry with a tracking link. The intro of the tracking host editor says that a run reads the posting through the redirect address and that the posting's site registers a click and a login on the user's account: the user turns the read on by listing a tracking host. No other view changes, and no API body changes.

### D9 Module texts

The `alert_mail.py` module docstring and the `_resolver` docstring say that the first redirect address is handed to the caller and kept in memory. The `fetch.py` docstrings of `download_rendered` and `_refusal` name `own_host`. The `ladder.py` module docstring says that a login-walled host is read through a held login address.

## Rollout

The agent enters the real cut rules into the data repository's `policy-pack.json` after the deploy. It takes them from the pages of the checks in #115 and never writes them into this repository. The owner then checks a mailbox with a fresh digest mail (issue's last criterion).

## Risks / Trade-offs

- A login address is a login to the user's account while it lives. It stays in memory from the preview until the run reads its entry, the next pasted preview, the pick list's end or a restart. Mitigation: D2 and D3 keep it off every answer and file, and the run pops it once.
- The platform can redirect a logged-in read through an address on another host with personal parameters. The read then fails and the entry takes today's path.
- A script that the logged-in page loads from another host runs in the main document and can read the page's address. The rules of D5 do not prevent this. Blocking the scripts of other hosts would, and it could keep a posting page from rendering.
- The rules of D5 close the paths that two reviews found. A browser has more ways to send a page's address to another host, and no test proves the list complete. One known open path: a report through the Reporting API (`Reporting-Endpoints`, `report-to`). A probe saw no such report during a read or within 5 seconds after the browser closed, but it saw none in an ordinary read either, so it proves nothing.
- The user accepts the two open paths above, the script of another host and the Reporting API. A click on the mail's link in the user's own browser exposes the address in the same way. Rejected: a login read that sends no request to another host. The posting page may then not render, and only a read on the real platform shows whether it does.
- A renamed marker on the page leaves the personal part in the stored text until the rule is adjusted (issue decision 11). #217 lets the user correct a stored text.
- One run reads through each login address once. A text duplicate stored anyway and a retry read the cleaned link (D3).

## Regression coverage

The cut and the guard are deterministic code. Their tests run in the default `pytest`, and the change changes no prompt, so it needs no eval.

- `test_tracking_secrecy.py` gains a read through a login address on fictional `example.com` hosts, in the real browser with the launch patch of `test_tracking_runs.py`: a tracking host redirects to a login address with marker parameters, which redirects on its own host with further marker parameters to the posting page. The test asserts that no marker reaches the data repository, `unsettled-links.json`, the run state, the preview answers, the mailbox check state, a log record at DEBUG (the `asyncio` logger included), stderr or the intake model's and the content guard's input, and that the browser sent no request to the tracking host and no `Referer` with a marker to another host. A second run of the test lets a hop's `route.fetch` fail. A mutation check removes the `repr=False`, the fixed browser reason and the `Page.url` replacement one at a time, and the test fails each time.
- Further tests: a read that ends on the sign-in page stores nothing from it and reaches the ladder; an expired login read answering 404 leaves the entry's verdict to the attempts on the cleaned link; two reads use two browsers; a held address on a login-walled host is read and preselected; a hop with personal parameters to another host is refused, and a hop to another host with only a posting parameter is followed; a page resource that redirects to another host with personal parameters is not requested there and the read goes on; no frame or popup of another host loads in a login read, under a referrer policy set by header, by meta tag or by attribute; a page that leaves for another host is reopened without a referrer, and a form that leaves takes no body there; a login read sends no CSP report and no ping, and starts no shared worker; a page with both personal parts under two cut rules gives a stored text, a guard input and a model input without either part; a page without a start marker is stored uncut; the intake loop's view of a page on a host with a cut rule holds no link, with and without the rule's markers on the page, and the view of a page on another host lists its links; a pasted preview replaces the previous one's addresses; a refused run start keeps them; a finished pick list drops them; a retry after the run holds none.
