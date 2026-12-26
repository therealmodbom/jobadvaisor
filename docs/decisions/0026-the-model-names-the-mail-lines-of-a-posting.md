# 0026. The model names the mail lines of a posting

## Status

Proposed, 2026-12-26.

## Context

An alert run stores a posting from the mail's text when the posting's page cannot be read. The app therefore has to know which part of a mail belongs to which posting. Mails differ in shape: a digest lists several cards, a notification describes one posting in sentences. A mail also holds text that is not about a posting, such as a greeting, a claim that the user fits, and the sender's footer with a company address.

[ADR 0011](0011-alert-mails-read-by-link-rules-and-a-model-that-picks-link-numbers.md) lets the intake model pick posting links by number, and the app takes the addresses from its own copy of the mail.

## Decision

The app numbers the lines of the mail that the model reads. The model names, for each posting it picks, the numbers of the lines that describe it. The app copies these lines unchanged from the masked copy that it gave to the model. A paragraph is split into sentences first, so the model can leave out a single sentence.

## Alternatives considered

- **A fixed rule that takes the lines around the posting's link.** It needs no model output. Rejected, because no position holds for all mail shapes. Some mails state the facts before the only link and others after it, and the last card of a digest has no next link that ends it, so the rule takes in the sender's footer.
- **The model writes the posting's text.** It could merge and tidy the facts. Rejected, because the model could add or change a fact, and the user could not tell this text from the mail's own.

## Consequences

- ADR 0011's consequence that a wrong answer can at worst pick a wrong link number no longer holds. A wrong answer can now also give a posting a line of another posting or a line about the user. The app drops a line that the model names for two postings, and the user sees the text on the posting page with its mark.
- The stored text holds only words of the mail. It holds no link target, because the copy that the model reads holds none.
- The finder's answer grows by the line numbers, and its quality needs an eval of its own.
- A sentence that mixes a fact about the posting with a statement about the user is either stored whole or lost.
