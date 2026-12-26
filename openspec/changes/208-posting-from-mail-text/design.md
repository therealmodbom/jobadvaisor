# Design

## Context

#207 lets an alert run read a posting through the login address of its tracking link and drop the address afterwards. When that read and the fetch ladder both fail, the intake loop searches the web with the model, and the entry usually ends as `failed`. The finder drops everything the mail says about the posting except its title. [ADR 0026](../../../docs/decisions/0026-the-model-names-the-mail-lines-of-a-posting.md) records how the app takes the posting's text from the mail.

## Goals / Non-Goals

Goals: a posting whose page cannot be read reaches the pool with the mail's text about it, and the user sees that the text is short. A later mail can bring the full text. The app stores the mail text only as a posting's text. Before that, the content guard and the intake model get it like any posting text, also the trace store when tracing is configured.

Non-goals: the [proposal](proposal.md) lists them.

## Decisions

### D1 Numbered lines in the finder

`model_view` splits each text block into sentences (`(?<=[.!?])\s+(?=[A-ZÄÖÜ])`) and writes every line as `L<n> <text>`. A link stays one line, `L<n> [text](#N host/path)`. The function returns the plain masked text of each line beside the view and the numbered links. The rule also splits after some abbreviations, such as „& Co.“. The copy joins the halves again when the model names both. The eval shows how often it names only one. `MAX_MODEL_TEXT` keeps its value and counts the line numbers too.

`_Pick` gets `lines: list[int]`. The instructions ask for the lines that state facts about the posting (title, company, place, salary, tasks, skills, contract). They tell the model to leave out lines that only address the reader or claim a fit, and the sender's navigation and footer.

`_model_path` builds the text per group (cleaned link): the union of the valid line numbers of the group's picks, in mail order. It joins sentences of one block with a space and blocks with a line break. It drops a number outside the view and a number that two groups name, because a line in the wrong posting is worse than a missing line. It returns no text for an ambiguous group, for a text of more than `MAX_MAIL_TEXT` = 3,000 characters, and for a text whose lines hold only the title (`title_key`). `Entry` gets two fields declared `repr=False`: `mail_text`, the usable text or an empty string, and `named_lines`, the text of every line the model named for the entry before any drop, with an empty string for a number outside the view. Only the eval reads `named_lines`.

The finder does not receive the mail's subject. A subject is often cut, the body holds the full title, and a pasted mail has none.

### D2 One record held between preview and run

A frozen dataclass `HeldRead(address, mail_text)` replaces the bare address in every place of #207 that holds login addresses. Both fields are declared `repr=False`. `preview` calls `hold` with `dict[str, HeldRead]`, only for entries with a login address. `PastedLogins`, `_Check.logins`, `AlertRuns.start(logins=…)` and `_logins` keep their names, their locks and their lifetime rules, and carry the record. The `Finder` type and the tests' fake finders take the new shape.

`_Check.keep_logins` keeps the address of the mail received last, as today, and the longest mail text of all mails that gave the link an address. A digest often follows a longer notification of the same posting.

Rejected: a store of its own for the mail text. It would need the same locks and the same four places that drop it.

### D3 Fallback to the mail text

`LoginRead` gets `mail_text` and `title`, both filled by `add_entry`. `find_posting` changes for a call with a usable `mail_text`: after the login step and the ladder gave no page, it returns the result without the intake loop, unless `is_gone` or `gone_disputed` holds for the link. In these two cases the loop runs as today, so a closed or disputed link keeps its outcome.

`add_from_url` then stores `Submission(mail_text, "mail", [url], {"title": title})` through `add_submission` and calls `look_up` for the company, as for a link. `add_submission` and `_recheck` pass no text to `duplicate_of` for a `mail` submission. They do not use `allow_text_duplicate` for this, because that flag also limits the link comparison to `stored_with` and detaches links. `_prepare` screens the text, fills the missing fields and sets no availability.

`add_entry` returns `{state: "stored", posting_id, mail_text: true, attempts}`. An exception of the guard, the model or the write ends the entry as `failed`. The reason is always `type(error).__name__` here. Today `add_entry` returns the message of a `ValueError`, and a parser's message quotes the model's answer, which can hold lines of the mail.

An entry with a login address but no usable mail text keeps the intake loop, because the search is its only chance.

### D4 Reading a posting with a mail text again

`preview` adds `mail_text: bool` to `duplicate` (the stored posting's source type is `mail`) and `reread: bool` to every entry. `reread` is true when `duplicate.mail_text` is true, the app holds a login address for the link, and the link is neither ambiguous nor settled by hand. A mailbox check holds addresses of several mails, so `keep_logins` sets `reread` where it clears `login_walled` today.

`add_from_url` returns a stored posting by URL before any fetch. With a `login` and a stored posting of the source type `mail`, it now goes on: it runs the hand-settled check, the login step and the ladder, never the loop. Only `add_entry` passes a `login`, so a single link, several links and a list import answer the stored posting as today. Rejected: replacing on every path. Without a login address the read mostly reaches the sign-in page again, and a list import would delete scores without telling the user.

- **No page:** `add_from_url` returns the stored posting as a duplicate by link with the attempts. `add_entry` answers `{state: "duplicate", duplicate_by: "url", mail_text: true, attempts}`. A gone link ends the same way.
- **A page:** D5 replaces the text. `Duplicate` gets `completed: bool = False`, and `add_entry` answers `{state: "completed", posting_id}`.
- **A page that cannot be stored:** an exception of the guard, the model or the write leaves the posting and its score unchanged. The entry ends as for „No page“, with one more attempt that names only the error's type. A `failed` entry would put a stored link into „Offene Links“, where a pasted text would then be dropped as a duplicate.

`AlertRuns.read` counts `completed` as done. `_settled` drops the link's row for every state but `failed`, so it needs no change.

### D5 Replacing the text

`complete_posting(intake, posting_id, submission)` in `postings.py`:

1. It runs `_prepare` outside the locks with the page's text, the source type `url`, the links of `posting_urls`, and as supplied fields the stored values that are not "unknown", then the page's own.
2. Under `_STORE_LOCK` and `write_gate` it reads the posting again. For a deleted posting it runs `_recheck` in the same locked section, as every other store does, and then stores a new posting or returns the duplicate. A new posting gets the company lookup. A posting whose source type is no longer `mail` stays as it is and is returned as a duplicate.
3. It calls the new writer `replace_text(root, posting_id, updates)`. Under `write_gate` the writer renames `scores/<id>.json` to the writer's temporary name `.<id>.json.tmp`, which the loader does not read. It then writes the posting by rename and removes the renamed score. An exception while it writes the posting renames the score back and propagates, so a failed replacement keeps the mail text and its score. A crash in between leaves the mail text without a score, which is a valid state.

   Rejected: writing the posting first and deleting the score afterwards. A failed delete or a crash would leave the old score on the full text.

The updates hold `text`, `source_type`, `guard` (null without a classifier), `availability`, the new links, and each of `title`, `company` and `location_raw` that is "unknown" in the file at that moment. A correction by the user therefore stays, also one made during the read. The rating, the status, the ID and `added_at` stay. The label index compares a hash of the text, so its next `sync` embeds the new text.

The full text is not compared with other stored postings. See „Risks“.

### D6 No score or screening result of an earlier text

A pass scores the postings as loaded at its start and writes the scores at its end. A single score works the same way. A text that a run replaces in between would get the old text's score back. The pass's screening has the same gap.

- `write_score` gets the required keyword `text`, the text that was judged. Required, so that a later caller cannot skip the check unnoticed. Under `write_gate` it compares it with the stored text and raises `TextChangedError` when they differ.
- `score_one` turns this into `ScoringFailed`, so the API answers 502 `scoring failed`, and the user can repeat it.
- `store_scores` marks the posting as `failed` and goes on. It counts only written scores in the pass record, writes no record when no score was written, and returns the changed results. A record without a score would restart the count of corrections.
- `ContentGuard.store` passes `repository.postings[posting_id].text`, the text of the posting that was screened, to `write_guard` (required too). `write_guard` writes nothing when the stored text differs, and returns the stored posting. The caller goes on with that posting: its text, and its own screening result. A returned posting without a result counts as unscreened.

Both writers compare the field `text` only, never the output of `screened_text`, which also holds the title, the company and the place. Only a replacement changes the third-party content, and it always writes `text`. A correction of the title, company or place by the user during a screening or a judgement drops no result, as today.

The other writers need no such check, except the release named under „Risks“. The availability check does not cover a `mail` posting, and `write_availability` compares the value from the check's start. The rating, the status and the field corrections do not depend on the text. A delete holds `write_gate`, and D5 reads the posting again under it.

Rejected: letting the alert run take the scoring slot. The run would have to wait for a pass that takes minutes, or refuse the replacement and lose the login address.

### D7 Source type and availability

`Posting.source_type` and `Submission.source_type` get `mail`. The `urls` rule of the model and of the JSON schema covers `url` and `mail`. The schema version stays 2. The README „Update“ section names the value, because an older app rejects it.

`availability._links` returns no link for a `mail` posting, so `check_batch` and `checkable` leave it out. A sign-in page answers 200, and a check would call the posting available. After D5 the posting is a `url` posting, and checks cover it by the usual rules.

`fill_company_facts` takes `mail` postings like `url` postings.

Rejected: a flag beside the source type `url`. Every reader of `url`, such as the availability on intake, would need the flag too.

### D8 Frontend

The [design canvas](https://claude.ai/artifact/Mh2QLjMe1YCHUB6yGqVyib) shows the approved target and today's views on fictional data.

- `MailTextBadge` („Nur Mailtext“, mail icon, neutral colour) in `components/posting.tsx`, used by the posting page, `PoolView`, `alert-pick` and `alert-run`.
- The posting page: heading, note and score sentence as in the web-ui spec.
- `lib/alert.ts`: `locked` and `preselected` treat an entry with `reread` as a new one. `PickRow` shows the note „Auch in der Mail von …“ for such an entry too, since `offered_in` still locks the copy in a second mail. The head sentence of the pasted mail's pick list reads „Neue Stellen und Stellen ohne vollen Text sind ausgewählt, nichts wurde bisher abgerufen.“ when one is listed.
- `lib/alert-run.ts`: the outcome `completed` with the filter word „ergänzt“ after „hinzugefügt“.
- `PoolView`: the filter „Nur Mailtext“ after „Herkunft“ in the group „Weitere“, by the row's new field `mail_text`.

The canvas shows the approved row of a stored mail text only with a held login address. Without one the row stays as today, since the run would fetch nothing.

## Eval

The finder is the only LLM-backed behavior that changes. The eval `alert_mail` measures it.

- **Metrics:** `lines_found` (expected lines that the model named, over the expected lines) and `lines_correct` (named lines that are expected, over the named lines), beside `postings_found` and `links_correct`. The eval compares `named_lines` per posting, joined by its link, so a line dropped by the app still counts as wrong. A posting without a named line scores 0 in both. A case without expected lines (held, empty, ambiguous) is left out of both means. A line counts by its text. A case can list `optional` lines, such as a sentence that mixes a fact with a statement about the user. They count in neither metric.
- **Data:** the model-read fixtures in `fixtures/intake/alert-mails/` get the expected lines per posting. New fictional fixtures: a digest of cards whose last card stands before a footer with a company address, a single card, a text notification that mixes facts with sentences about the reader, and a notification that states the facts after its only link.
- **Bar:** `lines_found` and `lines_correct` reach 0.9 on average with the configured intake model. `postings_found` and `links_correct` are not lower than in a run of the same model and the same existing fixtures before the prompt change.
- **Cost:** two paid runs, one before and one after the prompt change. The agent names the price and waits for the user's yes before each.

Line numbering, the copy, dropped numbers and the limits are deterministic. The default `pytest` covers them with a fake model.

## Risks / Trade-offs

- The model names a wrong line, and a posting shows a fact of another one. D1 drops lines named twice, the eval measures the rest, and the mark tells the user where the text comes from.
- A mixed sentence can put a statement about the user into the stored text, the judge's input and the data repository. The data repository is private, and the judge knows the user's profile already.
- A score on a short text says less than one on a full text. The posting page says so, and the filter finds such postings. The replacement deletes the score, so no score of the mail text stays on the full text.
- A posting that is stored from another source too appears twice: the mail text is too short to compare, and D5 does not compare the full text. Merging two postings would have to choose between two ratings. The user deletes one.
- A temporary failure of the ladder, such as HTTP 429, also leads to the mail text. The posting then waits for a later mail instead of a retry from „Offene Links“.
- A release by the user names no text. A user who has a flagged mail text open in the add view while a run replaces it can release the full text unseen. The window is one open view during one run, and the posting then shows the full text. The change accepts this.
- A line can carry a personal link text. The view masks addresses in it as it does for the model today.

## Regression coverage

- `test_tracking_secrecy.py` gets a marker sentence in the mail text. The test asserts that the sentence reaches the stored posting and no preview answer, check state, run state, attempt, log record, preview record or row of „Offene Links“. A mutation check removes each `repr=False`, and the test fails.
- The race tests of D6 replace the text between judge and write with events, not sleeps: in a pass, in a single score and during a screening.
- The unchanged tests of #207 stay green for entries without a mail text.
