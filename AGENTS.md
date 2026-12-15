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

- `187-long-failing-links` (#187; ADR 0023): „Offene Links“ shows an open link as long-failing and sorts it first, in the frontend only (no backend or schema change; the list serves `tries`, `added_at` and `last_tried_at` already). `isLongFailing(link)` (`lib/unsettled-links.ts`) is true for a row with `settled` null, `tries >= LONG_FAILING_TRIES` (2) and `daysInList(link) >= LONG_FAILING_DAYS` (3); `daysInList` is the whole days between `added_at` and `last_tried_at` (0 without a try), so the time until now never counts and only a new failed try can make a link long-failing. `UnsettledLinksView` renders and moves the focus over one sorted `open` array (long-failing rows first, each group in the served order), and „Alle erneut versuchen“ keeps the served order for its `MAX_RETRY` cap. `LinkRow` adds the pill „Über n Tage erfolglos“ (`CalendarX`, bordered, text in the foreground colour) beside the outcome word and the advice sentence before `AttemptDetails`, also for a row in a run; the head appends „, n davon zum Entscheiden“ (a single open link: „, zum Entscheiden“). A hand outcome hides the pill and the advice, and its undo restores them. The hint changes nothing about a retry or a removal. The demo persona's open `Flutter Developer · Demo Co. Birch` link enters the list 4 days before its last try (`test_demo_persona.py` checks that exactly one open demo link is long-failing), and `test_mailbox_walkthrough.py` writes its open row as two tries over 4 days, checks the pill, the advice and the head, checks by bounding boxes at 390 px that the pill stays inside the row, and restores the row.
- `206-tracking-link-preview` (#206, #115; ADR 0024): alert-mail previews (pasted mail and mailbox check) resolve a picked link on a listed tracking host by its redirect headers. The policy pack (schema version stays 1) holds the optional `tracking_hosts` (`PolicyPack`, `write_tracking_hosts`, `GET`/`PUT /policy-pack/tracking-hosts`, editor „Tracking-Hosts“ on the add page; an older app rejects a pack with the field, README „Update“). `alert_mail._resolver` sends a GET without redirects and without reading the body over `tracking_transport()` (the test seam), 5 s timeouts, up to `MAX_REDIRECTS` requests; the first `Location` on an unlisted host is the destination (`_destination`: public, no account path, `clean_link`), never requested. A failure gives a locked entry: `url` null and a `resolution_error` code (`RESOLUTION_ERRORS`), shown with „Kein Stellenlink“, a German reason (`resolutionReason`, `lib/alert.ts`) and „Text einfügen“, never selectable; a failure whose title matches another entry is dropped. A finished mailbox pick list keeps each locked entry of a handled mail as a title-only row in the optional `locked` list of `unsettled-links.json` (`keep_locked`, written before the run starts, one per `title_key`, skipped when an entry with a link carries the title, the field absent while empty); „Offene Links“ shows them under „Ohne Link (n)“ with „Text einfügen“ and „Entfernen“ (`DELETE /unsettled-links/locked`), and the badges count them. The `_Quiet` filter mutes the httpx and httpcore loggers while `_reading` is set. Alert runs never request a listed host: the API flags `RunEntry.tracking` (`tracking_entry`), a new tracking submission ends `{url: "", title: "Tracking-Link", state: "failed", reason: "tracking host"}` with no row, a listed row records a failed try, `add_entry` checks the current pack, and `fetch.excluded_hosts` refuses the hosts in `download_plain` (`check_excluded`), `company_facts.fetch_page` and the browser context's route (`route_action`, frames, popups and subresources included; with hosts listed, `_follow_outside` fetches each other request one redirect hop at a time with the browser's rules for the method and the `Authorization` header and aborts a hop to a listed host, no service worker starts, and a WebSocket to a listed host never connects); a host with a trailing dot counts as listed. Single and batch link intake are not refused. `test_tracking_secrecy.py` runs the header reads over the real transport through a local proxy and checks that no query marker reaches a response, a log record, a state file, the data repository or a model input.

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

Issue tracker: GitHub (therealmodbom/jobadvaisor, project therealmodbom/4)
Active issue limit: 5

Open points and deferred work are GitHub Issues in this repository, with the board named in the tracker line above. The tracker holds the valid labels: `gh label list --repo therealmodbom/jobadvaisor`. An agent that has the shared skill `issue-triage` may use it; the skill reads the tracker line above.

## .env handling

Never commit a filled `.env`. `env.example` documents required keys without values.

Secrets (`SECRETS` in `backend/jobadvaisor/settings.py`) come from a gitignored `.env` in the repository root or from the environment; agents never read or print `.env`. On macOS they can live in the Keychain instead, service `jobadvaisor`, account = setting name in lower case with dashes (`llm-api-key`). The app reads them itself; do not export them from a shell profile. Agents never print a Keychain value: check presence with `security find-generic-password -s jobadvaisor -a <account>` without `-w`. `local.env` (gitignored, repository root) holds every non-secret setting (models, URLs, paths, thresholds, `LANGFUSE_PUBLIC_KEY`), and agents may edit it; never put a secret there. Precedence: Keychain, environment, `.env`, `local.env`. Tests never read the Keychain (`tests/conftest.py`). In a worktree, symlink `local.env` (and `.env`, if one exists) from the main checkout.

## Language

All code, docs, specs and issues are in English.
