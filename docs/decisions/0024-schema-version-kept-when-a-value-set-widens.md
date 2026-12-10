# 0024. Schema version kept when a value set widens

## Status

Accepted, 2026-12-10.

## Context

A posting's application status allows three values: `open`, `applied`, `done`. [#177 (Application status: in progress, waiting for a reply, rejected instead of a broad erledigt)](https://github.com/therealmodbom/jobadvaisor/issues/177) adds `in_progress`, `interview` and `rejected`, also in the values of the list import's mapping. Every file of the data repository carries `schema_version`, and the loader rejects a version it does not list ([ADR 0006](0006-pydantic-models-as-schema-source.md)). ADR 0006 asks for a version bump on an incompatible change. Version 2 of a posting added the fields `status` and `origin`; the later optional fields `availability` and `added_urls` changed no version.

A wider value set is compatible in one direction only. The new app loads every file stored before the change. An app version older than the change rejects a posting with a new value, because its model allows only the old values and the loader validates strictly. Its loader then rejects the whole data repository, since it fails on any invalid file. The app and the data repository are deployed for one user; the same data repository can be read by a local app and by a server instance.

## Decision

A posting with a new status keeps schema version 2, and a policy pack whose import mapping names a new status keeps version 1. "Incompatible" in ADR 0006 means: a file stored before the change no longer fits the new model. A change that only an older app cannot read keeps the version. The README tells the user to update every app instance before setting a new status or confirming an import mapping with one.

## Alternatives considered

- **Version 3 for a posting with a new status:** rejected. The older app rejects a version 3 file as it rejects a version 2 file with an unknown value; only the error message differs ("schema version 3 is not supported" instead of a validation error naming `status`). The writer would set version 3 only for the new values and the loader would accept three versions, for no other gain.
- **Version 3 for every posting written after the change:** rejected. An older app would then also reject postings that use only the old values.
- **A migration that rewrites stored postings:** rejected. Stored statuses keep their meaning (`applied` is shown as „wartet auf Antwort“), so no file needs a change.

## Consequences

- Every posting stored before the change loads without a migration.
- An older app that reads the data repository after the user set a new status loads no data at all: its loader rejects the data repository with a validation error that names the file and the field (`status` in a posting, `import_mapping.values.<value>` in `policy-pack.json`). The fix is to update that app.
- The next widening of a value set follows the same rule; a removed or renamed value still needs a version bump.
