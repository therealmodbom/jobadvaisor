# 0023. Failed days counted in the browser from stored times

## Status

Accepted, 2026-12-03.

## Context

„Offene Links“ marks a link whose tries failed on at least 3 different calendar days ([#187 (Unsettled links: mark a link that failed on several days for a decision by hand)](https://github.com/therealmodbom/jobadvaisor/issues/187)). A calendar day depends on a time zone. The server runs in UTC on Linux, and the user's day is the local day. The app shows every date of a row in the browser's time zone (`whenLabel`). No other part of the app reads the mark: the pick lists, the run view and the badge ignore it.

## Decision

The backend stores the times of failed tries on the row, without a time zone decision. Per UTC date it keeps the first and the last time, for the newest 10 dates. The browser groups the times into calendar days of its own time zone and decides the mark.

A UTC date overlaps at most two calendar days of any time zone, and every time of that date lies between its first and its last time. The first and the last time therefore cover every local day that the date's tries fell on.

## Alternatives considered

- **The backend stores calendar dates in UTC:** rejected. A try shortly after local midnight counts on the previous day, so the mark can differ from the dates the row shows.
- **The backend stores dates in a configured time zone:** rejected. The setting duplicates the browser's time zone and can disagree with it, and the repository would need a default zone.
- **The backend stores every time of a failed try:** rejected. Retries on one day grow the row without bound.

## Consequences

- The mark and the row's dates use one time zone.
- The threshold lives in the frontend. A later backend reader of the mark, such as an automatic retry ([#183 (Unsettled links, step 3: try a link again)](https://github.com/therealmodbom/jobadvaisor/issues/183)), has to choose a time zone itself or count UTC dates.
- An older release rejects a row with the new field, because its models refuse unknown fields.
