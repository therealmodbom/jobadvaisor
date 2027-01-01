# Store a posting from the mail's text

## Why

An alert mail's link can lead to a page behind a login. The run then opens the page through the mail's login address. This fails when the job board no longer accepts the address. The app then stores no posting, although the mail states title, company, place and other facts.

## What Changes

An alert run stores the posting from the mail's text when it cannot read the page. The app marks the posting with „Nur Mailtext“ and replaces the text when a later mail makes the page readable.

### Examples

1. **Page not readable.** The user adds an entry, and the run gets only the sign-in page. The app stores the lines of the mail that describe the posting. The run row shows „Hinzugefügt“, „Nur Mailtext“ and the attempts. The link leaves „Offene Links“.
2. **Later mail, page readable.** The user presses „Postfach prüfen“ or pastes a mail. The app finds a stored posting with the same cleaned link and the source type "mail", and preselects its row. The user starts the run. The app **replaces the mail text, deletes the score and keeps the rating**. The row shows „Voller Text ergänzt“. The app has no background job for this.
3. **Later mail, no new text.** The page is not readable or gone, or the app cannot store its text. The app keeps the posting, its text and its score, does not set it to closed, and says so in the row.
4. **Closed posting.** The page of a new entry says that the posting is closed, or the attempts disagree about it. The run searches the web, as today, and does not store the mail text.
5. **No usable mail text.** The mail states only the title, or the lines exceed 3,000 characters. The run searches the web for the posting, as today.
6. **Error while storing.** The content guard or the model fails. The run reports the entry as not read with the error's type, and the link stays in „Offene Links“. A retry from there has no mail text.
7. **Link added by hand.** The user pastes the link of such a posting. The app only names the stored posting.
8. **Scoring during a replacement.** A run replaces the text while the app scores the old one. The app discards that score and reports it as failed. The user or the next pass scores again.

### What the user sees

- „Nur Mailtext“ appears on the posting page, in the pool, in the pick list and in the run. The pool filter „Nur Mailtext“ lists these postings with any status and availability. The run gets the filter „ergänzt“.
- The posting page heads the text with „Text aus der Mail“, explains it, links the original ad and says that a score is based only on the short text.
- The pick list preselects such a posting only when the new mail supplies a login address. The list locks the entry otherwise. It also locks an ambiguous link, a link settled by hand and the same posting in a second mail of the check.

### Stored data, privacy and cost

- **Replacement:** the app also replaces the screening result, drops the user's release of a flagged posting and can flag it again. It fills title, company and place only where they are unknown. It keeps status, date and corrections. It sets the availability from the page, also over a value that the user set. The posting then loses the mark, and the availability check covers it under the usual rules for status and link. The user can delete the posting during the read. The app then stores the page as a new posting, or reports a duplicate when the user has already added the link again.
- **Memory:** the app holds the mail text beside the login address and drops both together, by today's rules for the address. Several mails of a check can list the same posting. The app then keeps the address of the mail received last and the longest text among the mails that gave the link a login address. It does not keep a longer text from a mail without such an address.
- **Recipients:** the content guard, the intake model and the scoring model get the stored text like any posting text, and the trace store gets it when tracing is on. The text can hold a sentence about the user when that sentence also states a fact.
- **Places without the text:** the app stores the mail text only as the text of a posting. The app does not put it into a preview answer, the state of a check or a run, an attempt, a log, an error message, the record of how each mail was read or „Offene Links“. The pick list therefore does not show the text before the run.
- **Cost:** the run skips the paid web search when it stores the mail text. The model's answer per mail gets longer.
- **Update:** an older app version cannot load the data once it holds such a posting. The user updates every instance first.
- **Public test data:** the eval uses twelve anonymized real mails of one job board. The user reads them before the first push. Each of the two paid eval runs needs a separate yes.

## Decisions

- **The model names line numbers, and the app copies the lines** ([ADR 0026](../../../docs/decisions/0026-the-model-names-the-mail-lines-of-a-posting.md)), so the model cannot change a fact. The app drops a line that the model names for two postings. Rejected: a text that the model writes, and a fixed rule around the link.
- **Only a run with a new login address reads the page again**, because other reads mostly reach the sign-in page. Rejected: a read for every added link.
- **The app deletes the score at the replacement**, because the score describes the old text. Rejected: keeping it until the next scoring.
- **The app sets no minimum length for a text that holds more than the title**, because a short card can state company and salary. Rejected: a minimum length. The maximum is 3,000 characters.
- **The availability check leaves these postings out** („nicht geprüft“), because a sign-in page would count as available. Rejected: checking the link.
- **The app compares these postings by link only**, because short texts are too similar. Rejected: the usual text comparison.
- **The eval requires 0.9 as the mean over five kinds of mail**, for the lines found and for the lines correct. Rejected: invented mails, because they show only layouts that the author imagines.

## Accepted risks

- The pool can list a posting twice when the app also stored it from another source.
- The model can assign a wrong line to a posting. The eval figures hold for one job board only.
- A temporary error, such as HTTP 429, also leads to the mail text. Only a later mail leads to another try.
- A run can replace a flagged text while the user has it open. The user then releases a text that they have not read.
- A crash of the app during a replacement can delete the score although the mail text stays. The user or the next pass scores again.
- A personal value that the anonymization misses stays public after the push.

## Non-goals

- Replacing or correcting a stored text by hand (#217), reading without a new mail (#183), and keeping the user's login session (#214).
- A mail text for an entry without a login address.
- A different scoring of short texts.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `posting-intake`: mail text, second read, replacement and eval.
- `data-repository`: source type "mail", no result of an earlier text.
- `posting-pool`: row field, filter and availability check.
- `web-ui`: mark, posting page, pick list, run rows and filters.

## Impact

Backend: intake, scoring, screening and data modules. Frontend: add, pool and posting views. API: new fields and the run state `completed`.
