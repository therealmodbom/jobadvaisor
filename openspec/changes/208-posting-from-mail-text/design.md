# Design

## Context

An alert run reads a posting through the login address of its tracking link and drops the address afterwards (#207). The run starts the intake loop when this read and the fetch ladder both fail. The loop searches the web with the model, and the run usually reports the entry as `failed`. The finder keeps only the posting's title from the mail. [ADR 0026](../../../docs/decisions/0026-the-model-names-the-mail-lines-of-a-posting.md) records how the app takes the posting's text from the mail.

## Goals / Non-Goals

Goals:

- The app stores a posting with the mail's text when it cannot read the posting's page.
- The UI shows the user that the text comes from the mail.
- An alert run replaces the mail text with the full text when a later mail makes the page readable.
- The app stores the mail text only as a posting's text. The content guard and the intake model get it like any posting text. The trace store gets it too when tracing is configured.

Non-goals: the [proposal](proposal.md) lists them.

## Decisions

### D1 Numbered lines in the finder

**View.** `model_view` splits each text block into sentences with the pattern `(?<=[.!?])\s+(?=[A-ZÄÖÜ])`. It writes every line as `L<n> <text>`. It writes a link as one line, `L<n> [text](#N host/path)`. It returns the masked text of each line, the view and the numbered links. The pattern also splits after some abbreviations, such as „& Co.“. The app joins the two parts again when the model names both. The eval measures how often the model names only one. `MAX_MODEL_TEXT` keeps its value, and the line numbers count towards it.

**Answer.** `_Pick` gets the field `lines: list[int]`. The instructions ask for the lines that state facts about the posting: title, company, place, salary, work model, tasks, skills, contract and benefits. The instructions exclude lines that only address the reader or claim a fit, and the sender's navigation and footer.

**Copy.** `_model_path` builds one text per group. A group holds all picks with the same cleaned link. The text consists of the valid lines that the group's picks name, in mail order. `_model_path` joins sentences of one block with a space and blocks with a line break. It drops these numbers:

- a number that the view does not hold
- a number that two groups name, because a line in the wrong posting does more harm than a missing line

`_model_path` returns no text in these cases:

- The group is ambiguous.
- The text is longer than `MAX_MAIL_TEXT` = 3,000 characters.
- The lines hold only the title (`title_key`).

Rejected: a minimum length, because a short card can state company, place and salary.

**Entry.** `Entry` gets two fields with `repr=False`. `mail_text` holds the usable text or an empty string. `named_lines` holds the text of every line that the model named for the entry, including the dropped ones. It holds an empty string for a number that the view does not hold. Only the eval reads `named_lines`.

**Subject.** The finder does not get the mail's subject. Many senders cut the title in the subject, the body holds the full title, and a pasted mail has no subject.

### D2 One record held between preview and run

The frozen dataclass `HeldRead(address, mail_text)` replaces the bare address everywhere that #207 holds a login address. Both fields have `repr=False`. `preview` calls `hold` with a `dict[str, HeldRead]` that holds only entries with a login address. `PastedLogins`, `_Check.logins`, `AlertRuns.start(logins=…)` and `_logins` hold the record. They keep their names, their locks and their rules for dropping an address. The `Finder` type and the fake finders of the tests get the new signature.

`_Check.keep_logins` keeps the address of the mail that was received last, as today. It keeps the longest mail text of all mails that gave the link an address, because a job board often sends a short digest after a longer notification of the same posting.

Rejected: a separate store for the mail text. It would need the same locks and the same four places that drop the address.

### D3 Fallback to the mail text

**Search.** `LoginRead` gets the fields `mail_text` and `title`. `add_entry` fills both. `find_posting` tries the login step and the ladder first. It then returns without the intake loop when both gave no page and the call has a usable `mail_text`. It still runs the loop when `is_gone` or `gone_disputed` holds for the link, so a closed or disputed link gets the same outcome as today.

**Store.** `add_from_url` stores `Submission(mail_text, "mail", [url], {"title": title})` through `add_submission`. It calls `look_up` for the company, as for a link. `_prepare` screens the text, fills the missing fields and sets no availability.

**Duplicates.** `add_submission` and `_recheck` pass no text to `duplicate_of` for a `mail` submission. They do not use `allow_text_duplicate`, because that flag also limits the link comparison to `stored_with` and detaches links. Rejected: the usual comparison by text, because the short texts of two different postings can be nearly equal.

**Answer.** `add_entry` returns `{state: "stored", posting_id, mail_text: true, attempts}`. It reports the entry as `failed` when the guard, the model or the write raises. The reason is always `type(error).__name__` in this case. Today `add_entry` returns the message of a `ValueError`. A parser's message quotes the model's answer, and that answer can hold lines of the mail.

`find_posting` still runs the intake loop for an entry with a login address but no usable mail text, because the app has no other text for it.

### D4 Reading a posting with a mail text again

**Preview.** `preview` adds `mail_text: bool` to `duplicate`. It is true when the stored posting has the source type `mail`. `preview` also adds `reread: bool` to every entry. `reread` is true when all of these hold:

- `duplicate.mail_text` is true.
- The app holds a login address for the link.
- The link is not ambiguous.
- The user has not settled the link by hand.

`keep_logins` sets `reread` where it clears `login_walled` today, because a mailbox check holds the addresses of several mails.

**Read.** `add_from_url` returns a stored posting by URL before it fetches anything. It now continues when the call has a `login` and the stored posting has the source type `mail`. It then runs the hand-settled check, the login step and the ladder, but never the loop. Only `add_entry` passes a `login`. A single link, several links and a list import therefore return the stored posting as today.

Rejected: a second read on every path. The read mostly returns the sign-in page without a login address. A list import would also delete scores without telling the user.

**Outcomes.**

- **The read returns no page.** `add_from_url` returns the stored posting as a duplicate by link, with the attempts. `add_entry` returns `{state: "duplicate", duplicate_by: "url", mail_text: true, attempts}`. Both return the same for a link that is gone.
- **The read returns a page.** The app replaces the text (D5). `Duplicate` gets the field `completed: bool = False`, and `add_entry` returns `{state: "completed", posting_id}`.
- **The app cannot store the page**, because the guard, the model or the write raises. The app keeps the posting and its score. `add_entry` returns the same answer as without a page, with one more attempt that names only the error's type. It does not return `failed`, because the app would then list a stored link in „Offene Links“, and it would reject a text that the user pastes there as a duplicate.

`AlertRuns.read` counts `completed` as done. `_settled` needs no change, because it removes the link's row for every state except `failed`.

### D5 Replacing the text

`complete_posting(intake, posting_id, submission)` in `postings.py` does the following:

1. It runs `_prepare` outside the locks. It passes the page's text, the source type `url`, the links of `posting_urls` and the supplied fields. The supplied fields are the stored values that are not "unknown", then the values of the page.
2. It takes `_STORE_LOCK` and `write_gate` and reads the posting again.
   - It runs `_recheck` in the same locked section when the user has deleted the posting, as every other store does. It then stores a new posting or returns the duplicate. It looks up the company of a new posting.
   - It changes nothing when the source type is no longer `mail`, and returns the posting as a duplicate.
3. It calls the new writer `replace_text(root, posting_id, updates)`.

`replace_text` works under `write_gate`:

1. It renames `scores/<id>.json` to the writer's temporary name `.<id>.json.tmp`. The loader does not read this name.
2. It writes the posting by rename.
3. It removes the renamed score.

`replace_text` renames the score back and raises the error again when writing the posting raises. The posting then keeps the mail text and its score. A process crash between these steps leaves the mail text without a score, which is a valid state.

Rejected: keeping the old score until the next scoring, because the user would read it as a score of the full text.

Rejected: writing the posting first and deleting the score afterwards. A crash or a failed delete would leave the old score on the full text.

The updates hold `text`, `source_type`, `guard` (null without a classifier), `availability` and the new links. They hold `title`, `company` and `location_raw` only where the file has "unknown" at that moment. A correction by the user therefore stays, even when the user makes it during the read. The app keeps the rating, the status, the ID and `added_at`. The label index compares a hash of the text, so its next `sync` embeds the new text.

The app does not compare the full text with other stored postings (see „Risks“).

### D6 No score or screening result of an earlier text

A pass loads the postings at its start and writes the scores at its end. A run can replace a text in between, and the pass would then write the score of the old text. A single score and the pass's screening have the same problem.

- **`write_score`** gets the required keyword `text`, which holds the text that the judge read. The keyword is required, so every new caller has to pass it. `write_score` compares it with the stored text under `write_gate` and raises `TextChangedError` when they differ.
- **`score_one`** turns this error into `ScoringFailed`. The API answers 502 `scoring failed`, and the user can score again.
- **`store_scores`** marks the posting as `failed` and continues with the next one. It counts only written scores in the pass record and returns the changed results. It writes no record when it wrote no score, because a record would restart the count of corrections.
- **`write_guard`** gets the required keyword `text` too. `ContentGuard.store` passes `repository.postings[posting_id].text`, the text of the screened posting. `write_guard` writes nothing when the stored text differs, and returns the stored posting. The caller continues with the text and the screening result of the returned posting. It treats a returned posting without a result as unscreened.

Both writers compare only the field `text`. They do not compare the output of `screened_text`, because it also holds the title, the company and the place. Only a replacement changes the third-party content, and a replacement always writes `text`. The app therefore keeps a result when the user corrects the title, company or place during a screening or a judgement, as today.

The other writers need no such check. „Risks“ names the one exception, the release by the user.

- The availability check does not cover a `mail` posting, and `write_availability` compares the value from the check's start.
- The rating, the status and the field corrections do not depend on the text.
- A delete holds `write_gate`, and `complete_posting` reads the posting again under it.

Rejected: the alert run takes the scoring slot. The run would have to wait minutes for a pass, or it would refuse the replacement and lose the login address.

### D7 Source type and availability

`Posting.source_type` and `Submission.source_type` get the value `mail`. The model and the JSON schema require a link for `url` and `mail`. The schema version stays 2. The README section „Update“ names the new value, because an older app version rejects it.

`availability._links` returns no link for a `mail` posting, so `check_batch` and `checkable` leave the posting out. A sign-in page answers with HTTP 200, and a check would report the posting as available. The posting has the source type `url` after a replacement, and the availability check covers it by the usual rules.

`fill_company_facts` handles `mail` postings like `url` postings.

Rejected: a flag beside the source type `url`. Every function that reads `url`, such as the one that sets the availability on intake, would have to read the flag too.

### D8 Frontend

The [design canvas](https://claude.ai/artifact/Mh2QLjMe1YCHUB6yGqVyib) shows the approved views and today's views with fictional data.

- `components/posting.tsx` gets `MailTextBadge` with the text „Nur Mailtext“, a mail icon and a neutral colour. The posting page, `PoolView`, `alert-pick` and `alert-run` use it.
- The posting page shows the heading, the note and the sentence about the score from the web-ui spec.
- `locked` and `preselected` in `lib/alert.ts` treat an entry with `reread` as a new one. `PickRow` shows the note „Auch in der Mail von …“ for such an entry too, because `offered_in` still locks the copy in a second mail.
- The pick list of a pasted mail starts with „Neue Stellen und Stellen ohne vollen Text sind ausgewählt, nichts wurde bisher abgerufen.“ when it lists such an entry.
- `lib/alert-run.ts` gets the outcome `completed`. Its filter word „ergänzt“ follows „hinzugefügt“.
- `PoolView` gets the filter „Nur Mailtext“ in the group „Weitere“, after „Herkunft“. The filter reads the new row field `mail_text`.

The pick list shows the new row only when the app holds a login address. It shows today's row otherwise, because the run would fetch nothing.

## Eval

The finder is the only LLM-backed behavior that changes. The eval `alert_mail` measures it.

**Metrics.** The eval gets two metrics beside `postings_found` and `links_correct`:

- `lines_found`: the share of the expected lines that the model named.
- `lines_correct`: the share of the named lines that are expected.

The eval finds the expected lines of a posting by the posting's link and compares them with `named_lines`. A line that the app drops therefore still counts as wrong. The eval compares lines by their text and counts equal lines of one posting once. It gives a posting 0 in both metrics when the model does not pick it or names no line for it. A mail can list `optional` lines, such as a sentence that mixes a fact with a statement about the user. The eval counts them in neither metric.

A mail's figure is the mean over its postings. A kind's figure is the mean over its mails. The report holds both metrics per kind and their mean over the kinds, so a kind with many postings or mails does not decide the result. The eval leaves a mail without expected lines out of both metrics.

**Data.** The change adds twelve anonymized real mails of one job board to `fixtures/intake/alert-mails/`. The board routes every link through a tracking host. Each fixture is an `.html` file with the HTML part of the mail only, without the mail's headers.

| Kind | Mails | What the kind tests |
|---|---|---|
| `digest` | 2 | several cards with skills; one mail has a label above each card, and a footer with a company address follows the last card |
| `compact` | 2 | several cards without skills; one mail puts place, salary and work model into one line |
| `single` | 2 | one card; one mail adds a list of benefits, the other a closing sentence about the company |
| `assessment` | 2 | one card and a generated text that compares the posting with the user's profile, partly after the last link |
| `notification` | 2 | sentences that mix facts with statements about the user, and one link |
| `none` | 2 | no posting; one mail lists the user's own job preferences, which look like a posting |

The mails of the kind `none` count only in `postings_found` and `links_correct`.

The rules of the change [`2026-11-16-alert-mail-intake`](../archive/2026-11-16-alert-mail-intake/design.md) apply to the anonymization. The author keeps the markup and the sentence patterns. The author replaces these values with invented ones:

- the name of the job board, its hosts, its address, its register numbers and the names of its staff
- the user's name, preferences, skills and work history, and every sentence that states one of them
- employers, titles, places, salaries, skills and dates of the postings
- IDs and tokens, in links, image addresses and attributes

The cards of one mail get different values, so a line of another card never equals an expected line. The original mails, the mapping and the deny-list stay outside the repository. The author checks each fixture against the deny-list. The user reads the anonymized mails and their expected lines locally before the first push, because a pushed file stays public.

**Links.** All links of these mails have the same host and path and differ only in their token. The `.json` of such a mail is an object with `kind`, `postings` and `redirects`, the redirect target of each token. The older forms, a list and `{"held": true}`, stay valid. `find_postings` gets the optional argument `transport`. The eval passes the fixtures' tracking host as `tracking_hosts` and a transport that answers from `redirects`. The finder then gives each posting its own link, and the eval sends no request.

**Existing fixtures.** The model-read fixtures get no expected lines. They come from other senders, and their lines would enter a mean that describes one sender. They measure `postings_found` and `links_correct` as before.

**Limit.** The line figures hold for this one sender. They say nothing about the mails of other senders. A mail of a new sender becomes a new case later.

**Bar.** The means of `lines_found` and `lines_correct` over the five kinds with postings reach 0.9 with the configured intake model. `postings_found` and `links_correct` are not lower than before the prompt change, measured with the same model on the same mails, the new ones included.

**Cost.** The eval needs two paid runs, one before and one after the prompt change. The agent names the price before each run and waits for the user's yes.

The default `pytest` covers the line numbering, the copy, the dropped numbers and the limits with a fake model, because this code is deterministic.

## Risks / Trade-offs

- **The model names a line of another posting.** The app drops a line that the model names for two postings, the eval measures the other wrong lines, and the mark tells the user where the text comes from.
- **A sentence mixes a fact with a statement about the user.** The app can then store this statement, and the judge reads it. The data repository is private, and the judge already gets the user's profile.
- **The line eval covers one sender.** The model can select lines of another sender's mails worse than the figures say. The mark and the text on the posting page show the user what the app took.
- **An anonymized mail stays public.** A value that the author misses cannot be taken back after the push. The deny-list check and the user's reading before the push reduce this risk.
- **A score of a short text says less than a score of a full text.** The posting page says so, and the pool filter lists these postings. The app deletes the score when it replaces the text.
- **The pool can list one posting twice** when the app also stored it from another source. The mail text is too short for a comparison, and the app does not compare the full text either. The app would have to choose between two ratings to merge two postings. The user deletes one of them.
- **The ladder fails temporarily**, for example with HTTP 429. The app then stores the mail text, and the user cannot retry the link from „Offene Links“. The app reads the page again only when a later mail lists the posting.
- **The user releases a text without seeing it.** A release does not name the text it applies to. A run can replace a flagged mail text while the user has it open in the add view. The user then releases the full text without having read it. This needs an open add view during a run, and the posting page shows the full text afterwards. The change accepts this risk.
- **A line can hold a personal link text.** The view masks addresses in it, as it does for the model today.

## Regression coverage

- `test_tracking_secrecy.py` puts a marker sentence into the mail text. It asserts that the stored posting holds the sentence. It also asserts that no preview answer, check state, run state, attempt, log record, preview record or row of „Offene Links“ holds it. The developer removes each `repr=False` once and checks that the test fails.
- The race tests of D6 replace the text between judge and write, in a pass, in a single score and during a screening. They synchronise with events and not with sleeps.
- The tests of #207 pass unchanged for entries without a mail text.
