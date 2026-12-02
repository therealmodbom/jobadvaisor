# AGENTS.md

Guidance for any AI coding agent working in this repository. This file is the single source of truth. `CLAUDE.md` only points here.

## What this repository is

JobAdvAIsor, a local-first AI job search assistant. Its core is a learning job match: the user rates suggested postings, and those ratings feed future scoring. Later changes add CV tailoring, cover letters, a Markdown and PDF review UI, and job sourcing.

The agreed scope, decisions and open assumptions are in [`docs/kickoff-brief.md`](docs/kickoff-brief.md). Read it before planning any change.

**This section and the ones below are self-contained on purpose.** Write everything here for a reader who has only this repository. Never add instructions that depend on an external repository, a machine-specific path, an environment variable outside `env.example`, or a skill that only exists on one machine.

## Privacy

- No personal data in this repository, ever. That covers CVs, postings someone applied to, ratings, correspondence, and API keys.
- That includes indirect traces: example values, feature names, rule details or docs wording derived from one real user's profile or constraints. Describe mechanisms generically. Concrete rules live in the data repository.
- User data lives in a separate data repository (a plain git repository with the documented JSON-Schema format). The app reads its location from configuration.
- Tests, CI and demos use the fictional demo persona fixture only.

## Git workflow

Feature branch, then PR, then merge to `main`. Never commit to `main`.

```bash
git switch -c feat/my-change     # or fix/…, docs/…
# commit continuously
gh pr create
```

⚠️ **Enable the pre-commit hook once per clone:**

```bash
git config core.hooksPath .githooks
```

That points git at [`.githooks/pre-commit`](.githooks/pre-commit), which blocks commits on `main`. Verify without risking a real commit:

```bash
git config --get core.hooksPath          # expect: .githooks
test -x .githooks/pre-commit && echo executable
.githooks/pre-commit                     # on main: expect BLOCKED, exit 1
```

`core.hooksPath` replaces `.git/hooks`. Set it only once `.githooks/` exists on the checked-out branch.

Worktrees live under `worktrees/` (gitignored), one per branch: `git worktree add worktrees/<kebab-name> -b <branch> origin/main`.

### Review workspace

`scripts/review-workspace.sh` writes `jobadvaisor.code-workspace` (gitignored) next to the repository root: this checkout and every worktree under `worktrees/` as folders, plus the pull-request inbox. Re-run it after adding or removing a worktree, or use the task `0 - Review Workspace`.

A pull request whose branch is already checked out in a worktree cannot be checked out from the pull-request view. Review it in its worktree folder instead. Cursor keeps one window per worktree.

## Current state

The history lives in OpenSpec, not here: `openspec/specs/` is the baseline (one folder per capability) and `openspec/changes/archive/` holds every finished change with its proposal, design and tasks. Open work is in the GitHub issues. Keep this section to a pointer plus the last two archived changes; when archiving a change, drop the oldest entry.

- `189-link-for-stored-posting` (#189; ADR 0021): a link whose page duplicates a stored posting by text is added to it instead of being dropped, on every link path (single link, several links, alert run, list import). `Posting.added_urls` (optional, each one of `urls` by exact string, `null` after a move empties it, no schema version change) names the links a text match added; `stored_with(posting)` (`data/models.py`) is `urls` minus them. `duplicate_of` returns `Duplicate(posting_id, reason, similarity, reopened)`: `similarity` `None` for `url`, 100 for `text`, the floored containment capped at 99 for `similar_text`. `add_submission` acts on a duplicate only through `_recheck` under `with _STORE_LOCK, write_gate:` (right after the first unlocked check and again after `_prepare`): a text duplicate of a link add gets the new URLs in `urls` and `added_urls` and, unless the page showed a closed notice, `{available, now, check}` in one `update_posting`; `reopened` is true only when a closed or unknown posting turned available; a posting deleted meanwhile falls through to a new store; a URL duplicate changes nothing. A forced add (`allow_text_duplicate`, `RunEntry.force`, the form field `force` on `POST /postings`, 422 without `url`) refetches a link that was only added, compares URLs against `stored_with` (`_compared`), creates the new posting and then `_detach`es its URLs from the posting they were added to (availability kept); a failed detach is logged by type and posting IDs and the add still answers the stored posting. `import_entry` reads `listed` from `stored_with`. Answers: `similarity` and `reopened` in the single add, `similarity` in an alert run entry, `duplicate_by` in a batch duplicate. Frontend: `Similarity` (`role="meter"` 80–100, `aria-labelledby` its visible label, gradient `#E8590C` → `#2F9E44` in oklch, end labels and hint), `StoreAsOwn` (the shared confirmation „Als eigene Anzeige speichern?“, focus on „Ja“ when it opens and back on the opener after „Abbrechen“) in the alert run row and in `IntakeResult` (single add of a link only; a confirmed forced add replaces the result), and `outcomeWord` („Schon gespeichert, Link übernommen“ for a batch text duplicate). The e2e walkthrough `test_second_link_walkthrough.py` adds a second link to a check-closed posting and moves it out by keyboard.
- `169-manual-link-outcome` (#169; ADR 0022): the user sets an unsettled link's outcome by hand, and every path skips such a link. `UnsettledLink.settled` (`data/models.py`, `UnsettledOutcome` `{outcome, at}` with `outcome` `closed` or `unreachable`; optional, so the schema version stays 1) leaves `state`, `tries` and `attempts` as they were, so clearing it restores the row; a settled row is never `waiting`. `AlertRuns.settle(url, outcome)` sets or clears it under `write_gate` (`KeyError`, `LinkInRunError` by the rule of `remove`), and `PATCH /unsettled-links` (body `SettleBody` `{url, outcome | null}`; 404 `not found`, 409 `link in run`, 503 `unsettled links unreadable`) exposes it; `GET /unsettled-links` rows carry `settled` and list a settled row by `settled.at`. `hand_settled(root)` (`intake/postings.py`) maps `normalize_url` to the outcome; `add_from_url` raises `HandSettledError` after the duplicate check, so one link, several links (batch `outcome: "settled"`), a forced add and the list import (`skipped_settled`, `SETTLED_WORDS`) refuse it without a fetch (single add: 409 `settled by hand` with `settled: {outcome}`). `AlertRuns.start` marks the entries of a settled link `settled` (`_taken` leaves the row untouched and reports it), `_run` skips them with no fetch, throttle wait or write, and `done` counts them. `alert_mail.preview` gives each entry `settled: {outcome} | null`; the mailbox check does not offer such an entry. Frontend: `HandOutcome`, `HAND_WORDS` and `handMark` (`lib/unsettled-links.ts`; `countOf` leaves settled rows out), `SettleMenu` (Radix `DropdownMenu`, „Von Hand erledigen“ with „Stelle geschlossen“ and „Seite nicht erreichbar“) and `SettledRow` in `UnsettledLinksView` (section `<details>` „Von dir erledigt (n)“ with „Rückgängig“; the three open-row buttons stack in a `sm:w-[220px]` column, the settled column also `max-sm:w-full`), `OpenLinksAnchor` (`components/alert-pick.tsx`) beside the mark in the pick lists (`locked` and `preselected` in `lib/alert.ts` treat `settled` as locked), the run view (`ENDED_STATES`, outcome „von dir erledigt“), `SettledLinkResult` in `IntakeView` and the import's „Übersprungen (von dir erledigt)“. `test_mailbox_walkthrough.py` sets the link to closed by keyboard, pastes a mail and adds the link by itself (nothing is fetched), undoes it, and checks the layout of the row buttons by bounding boxes at 1280 px and 390 px.

The README covers setup, the demo persona, the pool workflow, the deployment and the evals. `docs/company-facts.md` and `docs/extractor-benchmark.md` hold the longer guides.

## README screenshot

`docs/images/pool.png` shows the "Anzeigen" pool on the demo persona, filtered to "Noch nicht bewertet", and `docs/images/posting.png` shows the page of the posting listed first. A change that visibly alters either view retakes both images in the same PR. From the repository root:

```bash
uv run --directory backend python ../scripts/readme_images.py
```

Install first: `uv sync --directory backend`, `uv run --directory backend playwright install chromium` and `npm --prefix frontend ci` (the VS Code task "1 - Setup Worktree" does all three). The script builds the frontend itself and takes about 9 seconds from a clean `frontend/dist`. It costs nothing: no model call, no API key. The scores come from `fixtures/readme-scores/`, laid over a temporary copy of the demo persona. A second run without a UI change leaves `docs/images/` unchanged on the same machine. Another machine may render fonts slightly differently.

## Spec-driven workflow (OpenSpec)

All new work goes through `openspec/changes/<change-id>/` (`proposal.md`, `design.md`, spec deltas under `specs/`, `tasks.md`). `openspec/specs/` (`openspec list --specs`) is the baseline every change modifies.

- **Explore first, only when the kickoff needs it:** `openspec-propose` has its own ambiguity gate and grounding (reads `openspec/config.yaml`, inspects code and specs). Run `openspec-explore` first only when the request cannot answer propose's scope, behavior and "done" questions, and no existing artifact (a brief, a scoped issue) can serve as input.
- **Planning:** the native `openspec-propose` skill (`/opsx:propose` in Claude Code, `/opsx-propose` in Cursor and OpenCode, `$openspec-propose` in Codex). Do not plan new changes with Superpowers' `brainstorming`/`writing-plans`.
- **Execution:** Superpowers' `executing-plans`/`subagent-driven-development`, reading the change's `tasks.md`. TDD per task, a worktree per branch, review checkpoints. Do not use `openspec-apply-change`, since it enforces none of these. Superpowers is a public plugin, not part of this repository: install it from [obra/superpowers](https://github.com/obra/superpowers) per its README. Without it, work through `tasks.md` by hand under the same rules: one task at a time, a failing test before the code, a worktree per branch, and a review before the next task.
- **Spec review:** the change folder stays the review artefact. After every edit to a delta spec, run `openspec-sync-specs` (`/opsx:sync`) so the baseline spec in the PR already shows the target diff. Never paste a hand-made diff into a PR description or comment.
- **Archive:** `openspec archive <change-id> --yes` is the last action of a completed change, run on the branch of the change's last PR before it merges (tick the open tasks first), so code, baseline specs and archive land together. Skipping it leaves `openspec/specs/` stale for the next change. When several open changes touch one capability, archive them in the order they merge. The archive moves the change one directory deeper, so every relative link from its files to a destination outside the change (usually the ADR link in `design.md`) needs one more `../`; links between the change's own files keep their paths. Check that each link resolves before pushing the archive commit.
- **Milestone gate:** after each archived change, the next change starts only on an explicit decision.

## Architecture decisions

A significant, non-obvious decision (a real alternative was rejected) gets an ADR in [`docs/decisions/`](docs/decisions/README.md), in the same change that makes it.

**ADR or OpenSpec `design.md`:** `openspec/specs/` hold *what* the system does, a change's `design.md` holds *how* that change is built, and an ADR holds *why* a significant decision was made and what was rejected. The same decision never lives in both places. `design.md` links the ADR with one sentence and does not restate the rationale.

## Evaluation

Every LLM-backed behavior ships with an automated quality eval in its own change. A structural or mocked test does not count. The mechanism per rule (prompt, retrieval, graph node, guardrail, decision model) is chosen case by case and backed by an eval result.

**Evals and regression tests are two things.** An eval or benchmark measures an LLM: how well a model or a prompt does a task, so that the figures can be compared between models, prompt versions and over time. It lives in `evals/`, runs on request or at a change's wrap-up, and its paid runs name their cost first. A regression test pins the behavior of deterministic code (rules, parsers, graph wiring) to a fixture, runs in the default `pytest` and needs no model. It may report through DeepEval, but it is never an eval and never sits in `evals/`: a figure that is always 1.0 for the same code measures nothing. A fixture belongs to one of the two, and a test names which.

## Issue tracking

Open points and deferred work are GitHub Issues in this repository. Labels: `bug`, `enhancement`, `documentation`, `housekeeping`, `priority:high|medium|low`.

## .env handling

Never commit a filled `.env`. `env.example` documents required keys without values.

Secrets (`SECRETS` in `backend/jobadvaisor/settings.py`) come from a gitignored `.env` in the repository root or from the environment; agents never read or print `.env`. On macOS they can live in the Keychain instead, service `jobadvaisor`, account = setting name in lower case with dashes (`llm-api-key`). The app reads them itself; do not export them from a shell profile. Agents never print a Keychain value: check presence with `security find-generic-password -s jobadvaisor -a <account>` without `-w`. `local.env` (gitignored, repository root) holds every non-secret setting (models, URLs, paths, thresholds, `LANGFUSE_PUBLIC_KEY`), and agents may edit it; never put a secret there. Precedence: Keychain, environment, `.env`, `local.env`. Tests never read the Keychain (`tests/conftest.py`). In a worktree, symlink `local.env` (and `.env`, if one exists) from the main checkout.

## Language

All code, docs, specs and issues are in English.
