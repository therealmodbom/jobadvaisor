# 0026. The model names the mail lines of a posting

## Status

Proposed, 2026-12-26.

## Context

An alert run stores a posting from the mail's text when it cannot read the posting's page. The app therefore has to know which lines of a mail belong to which posting. The structure of a mail depends on the sender: a digest lists several cards, and a notification describes one posting in sentences. A mail also holds text that does not describe a posting, such as a greeting, a claim that the user fits, and the sender's footer with a company address.

The intake model already picks posting links by number, and the app takes the addresses from its own copy of the mail ([ADR 0011](0011-alert-mails-read-by-link-rules-and-a-model-that-picks-link-numbers.md)).

## Decision

The app numbers the lines of the mail that the model reads. It splits a paragraph into sentences first, so the model can leave out a single sentence. The model names the numbers of the lines that describe a posting, for each posting it picks. The app copies these lines unchanged from the masked copy that it gave to the model.

## Alternatives considered

- **A fixed rule takes the lines around the posting's link.** This rule needs no model output. Rejected, because the position of the facts depends on the sender. Some mails state the facts before the only link and others after it. The rule would also take in the sender's footer after the last card of a digest, because no further link marks the end of that card.
- **The model writes the posting's text.** The model could combine and shorten the facts. Rejected, because the model could add or change a fact, and the user could not distinguish this text from the mail's own text.

## Consequences

- ADR 0011 states that a wrong answer can at worst pick a wrong link number. This no longer holds. The model can now also assign a line of another posting, or a line about the user, to a posting. The app drops a line that the model names for two postings. The posting page shows the user the text with its mark.
- The stored text holds only words of the mail. It holds no link target, because the masked copy holds none.
- The model's answer gets longer by the line numbers. The alert mail eval has to measure the named lines.
- The app stores or drops a sentence only as a whole, also when the sentence mixes a fact about the posting with a statement about the user.
