# 0023. Long-failing link judged by its time in the list and its tries

## Status

Accepted, 2026-12-03.

## Context

„Offene Links“ shows a link that keeps failing as long-failing, so the user settles it by hand instead of checking it again and again ([#187 (Unsettled links: mark a link that failed on several days for a decision by hand)](https://github.com/therealmodbom/jobadvaisor/issues/187)). The app never read the posting behind such a link, so it does not know the posting's age. A row of `unsettled-links.json` holds the number of tries, the time the link entered the list (`added_at`) and the time of its last try (`last_tried_at`). Every try on a row failed, because a try that stores the link, finds a duplicate or finds it closed removes the row. The user tries links again at irregular intervals, by „Erneut versuchen“ or when a new alert mail lists the same link.

## Decision

The app shows an open link as long-failing when it failed in at least 2 tries and its last try lies at least 3 days after it entered the list. The app measures the time up to the last try, not up to now. The frontend applies the rule to the row's existing fields, and the row gets no new field.

## Alternatives considered

- **Count the different calendar days with a failed try:** rejected. The count depends on how often the user checks: a user who checks every two years needs six years for three failed days. The count also needs a new stored field and a time zone for the calendar day.
- **Measure the time in the list up to now:** rejected. A link that failed twice on one day would become long-failing days later, without a new try that shows it still fails.
- **Judge by the time in the list alone:** rejected. One failure, however old, does not show that a link fails for good; the next try often settles it.
- **A flag computed by the backend:** rejected. No backend code reads it, and the view already holds every input.

## Consequences

- Existing rows are judged at once, with no data migration and no schema change.
- A row that entered the list as not reached counts its time in the list from that run, before its first failed try. Two failed tries on one day can then make it long-failing, if the link waited at least 3 days before.
- A failure on the app's side, such as an outage of the model provider, counts as a try like a failure of the link.
- A later backend reader of the rule, such as an automatic retry ([#183 (Unsettled links, step 3: try a link again)](https://github.com/therealmodbom/jobadvaisor/issues/183)), applies the same rule to the same fields.
