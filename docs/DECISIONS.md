# Technical decisions

Significant design decisions, newest last. Numbers are permanent: a replaced decision is marked
superseded, never deleted. Where it isn't recorded why one option was chosen over another, the
entry says **Not recorded**.

## D-001: The run artifact is the product; version it explicitly (2026-09-22)
- **Problem:** CI gates, the API, dashboards and human review all read run results. An
  incompatible file produced a confusing pydantic error deep inside validation.
- **Decision:** Every consumer reads one `EvalRun` JSON object carrying `schema_version`. A
  mismatched version is rejected with a clear "re-run the suite" message.
- **Reasoning:** Changing the artifact's shape is a compatibility decision, so it should be
  explicit and fail readably.
- **Alternatives considered:** Not recorded.
- **Trade-offs:** Old files are rejected outright rather than migrated.
- **Consequences:** New fields get defaults and don't bump the version unless old data can't
  satisfy them; `git_branch` and `suite_version` were added this way. Both storage backends must
  validate through the same function (`storage.parse_run`).
- **Status:** Accepted. `models.py:EvalRun`, `storage.py:parse_run` (`c80f7e4`).

## D-002: Postgres is additive to the file backend, not a replacement (2026-09-22)
- **Problem:** Listing runs meant parsing every run file per `/runs` request, which is O(n).
- **Decision:** With `EVALFORGE_DATABASE_URL` set, `run`, `ab` and `replay` write to Postgres *in
  addition to* the JSON file. `psycopg` is an optional extra, imported lazily.
- **Reasoning:** Existing file-based local and CI workflows don't change.
- **Alternatives considered:** Not recorded.
- **Trade-offs:** Two backends must behave the same (`db.latest_run` vs.
  `storage.find_latest_on_branch`). The lazy import must be protected by a CI job without the
  extra.
- **Consequences:** Incompatible rows are skipped with a logged warning, and `/runs/{key}`
  returns 409 for them (aligned in `06d7aa4`).
- **Status:** Accepted. `db.py`, `cli.py:_persist` (`78eab6b`).

## D-003: Retries are opt-in; HTTP retries only transient failures (2026-09-22)
- **Problem:** Agent calls can fail transiently, but retrying re-invokes any real tool calls the
  agent makes.
- **Decision:** `--retries N` (default 0) with exponential backoff. The HTTP adapter retries only
  timeouts and 500/502/503/504, never a 4xx.
- **Reasoning:** Side effects make retries unsafe as a default. A 4xx is deterministic.
- **Alternatives considered:** Not recorded.
- **Trade-offs:** Flaky agents fail by default, so users opt in knowingly. The command adapter
  retries any failure, including deterministic ones.
- **Status:** Accepted. `adapters/http.py`, `adapters/command.py` (`c80f7e4`).

## D-004: LLM-judge credentials and endpoint come from the environment only (2026-09-22, extended 2026-11-05)
- **Problem:** Suite YAML is committed. A key in it would leak, and an endpoint in it could send
  the environment-held key to any host.
- **Decision:** `EVALFORGE_JUDGE_API_KEY` and, since 0.3.0, `EVALFORGE_JUDGE_BASE_URL` are read
  only from the environment. `GraderSpec` rejects `config.base_url` for `llm_judge` when the suite
  loads. `model` may still be set per suite.
- **Reasoning:** The key is sent to the endpoint, so whoever chooses the endpoint controls where
  the key goes.
- **Alternatives considered:** Not recorded.
- **Trade-offs:** One judge endpoint per CI environment; it can't be chosen per suite. This was a
  breaking change for suites that set `base_url`.
- **Status:** Accepted. `graders/llm_judge.py`, `models.py:GraderSpec` (`c80f7e4`, `fb6e098`).

## D-005: Rate limiting is in-memory and per-process (2026-09-22)
- **Problem:** The API needs basic abuse protection.
- **Decision:** A fixed-window limiter per client IP, held in process memory.
- **Reasoning:** It's simple and needs no extra infrastructure.
- **Alternatives considered:** A shared store such as Redis.
- **Trade-offs:** With several replicas it limits each one, not the total.
- **Status:** Superseded by D-010 when a database is configured; still the fallback without one
  (`d2d072c`).

## D-006: `suite_version` is a content hash; a mismatch warns, it doesn't block (2026-09-22)
- **Problem:** A baseline produced by a different suite isn't directly comparable.
- **Decision:** The suite version is a SHA-256 of the suite's canonical JSON, without
  `description` and `concurrency`, truncated to 12 hex characters. `run` and `compare` warn when
  the baseline's version differs.
- **Reasoning:** Those two fields are cosmetic or a performance knob, so editing them shouldn't
  invalidate baselines. Why it warns rather than blocks is not recorded.
- **Alternatives considered:** Blocking on a mismatch; not recorded why it was rejected.
- **Trade-offs:** Gates can compare against a baseline from a different suite. The warning is the
  only signal.
- **Status:** Accepted. `models.py:compute_suite_version` (`3ac76b2`).

## D-007: No git-repo fallback for the branch name (2026-09-22)
- **Problem:** `--baseline-branch` needs the current branch.
- **Decision:** Read `GITHUB_HEAD_REF`, then `GITHUB_REF_NAME`, then `GIT_BRANCH`. Never shell out
  to `git`.
- **Reasoning:** Consistent with how `git_sha` is resolved, from the environment only.
- **Alternatives considered:** Running `git rev-parse --abbrev-ref HEAD`.
- **Trade-offs:** Local users must set `GIT_BRANCH` themselves.
- **Status:** Accepted (`3ac76b2`).

## D-008: Pin ruff's minor version and lint in CI (2026-10-08)
- **Problem:** With no code change, a new ruff minor version reported 15 findings, because the
  default rule set grows. Lint didn't run in CI.
- **Decision:** `ruff>=0.16.10,<0.17`, and `ruff check` runs in the CI `eval` job. Findings were
  fixed, and broad `except`s were narrowed. The two intentional catch-all handlers (per trial, and
  the judge call) carry `noqa` comments with reasons. TRY004 is ignored project-wide.
- **Reasoning:** This keeps ruff's stricter current defaults without surprise breakage.
- **Alternatives considered:** An explicit `select` list, which is more stable but means curating
  rules by hand.
- **Trade-offs:** Bumping ruff is a deliberate act, and new rules arrive in batches.
- **Status:** Accepted. `pyproject.toml`, `.github/workflows/evalforge.yml` (`e76813c`).

## D-009: Structured logs go to stderr as JSON (2026-09-22)
- **Problem:** Per-trial failures were recorded only inside the run artifact, so nobody saw them.
  API requests had no correlation ID.
- **Decision:** One JSON line per API request (method, path, status, duration, request ID) and
  per run start, run end and failed trial. `X-Request-ID` is generated, or echoed back if the
  caller sends one.
- **Reasoning:** stderr keeps logs out of the CLI's tables and out of artifacts piped through
  stdout.
- **Alternatives considered:** Not recorded.
- **Trade-offs:** The handler must survive stderr being swapped, which led to `_StderrProxy`.
- **Status:** Accepted. `logging_utils.py` (`d2d072c`).

## D-010: Count the rate limit in Postgres when one is configured (2026-10-08)
- **Problem:** The in-memory limiter (D-005) bounds each replica, not the total.
- **Decision:** With a database configured, each request does an atomic
  `INSERT … ON CONFLICT DO UPDATE SET hits = hits + 1 RETURNING hits` into
  `rate_limits(window_start, client)`, using a fixed one-minute window. Expired windows are pruned
  in the same transaction.
- **Reasoning:** Postgres is already a dependency of any multi-replica deployment here, so no new
  infrastructure is needed.
- **Alternatives considered:** Redis (new infrastructure); a sliding window (more state per
  client).
- **Trade-offs:** One extra database round trip per request. A burst across a window boundary can
  reach about twice the limit. Behind a reverse proxy, all clients share the proxy's IP.
- **Status:** Accepted. `db.py:hit_rate_limit`, `api.py:_check_rate_limit` (`06d7aa4`).

## D-011: Docker Compose refuses to start without secrets and binds to localhost (2026-10-08)
- **Problem:** The previous Compose file came up with the API open (no key), published on all
  interfaces, and a committed database password.
- **Decision:** `POSTGRES_PASSWORD` and `EVALFORGE_API_KEY` are required through `${VAR:?…}` from a
  gitignored `.env` (template: `.env.example`). The API is published on `127.0.0.1` only.
- **Reasoning:** Fail closed, so an insecure deployment can't happen by accident.
- **Alternatives considered:** Not recorded.
- **Trade-offs:** One more setup step. An existing database volume keeps its original password.
  Exposing the API beyond the host needs a TLS reverse proxy.
- **Status:** Accepted. `docker-compose.yml`, `.env.example` (`06d7aa4`).

## D-012: Hash-pinned lockfiles, one per install profile (2026-10-08)
- **Problem:** Every install re-resolved version ranges, so new lint rules and dependency
  deprecations appeared without any code change.
- **Decision:** `requirements/runtime.lock`, `dev.lock` and `dev-postgres.lock`, generated by
  `make lock` (`uv pip compile --universal --generate-hashes`). Consumers install with
  `--require-hashes`, then the project with `--no-deps`.
- **Reasoning:** Reproducible installs, plus protection against a tampered package published
  under the same version.
- **Alternatives considered:** One combined lock. Rejected because the CI `eval` job must not get
  `psycopg`, to prove the lazy import (D-002).
- **Trade-offs:** Dependency changes need `make lock`. CI doesn't check that the locks are fresh.
- **Status:** Accepted. `Makefile`, `requirements/`, `Dockerfile` (`06d7aa4`).

## D-013: A regression gate with no baseline is a failed gate, not an exception (2026-10-08)
- **Problem:** `evaluate_gates` raised an error, which printed a full traceback in CI. A typo'd
  gate metric was found only after every agent call had been made.
- **Decision:** It returns `GateResult(passed=False, note="no baseline")`, which shows as a FAIL
  row and exit 2. Unknown gate metrics are rejected when the suite loads. Invalid inputs exit 1
  with one line on stderr.
- **Reasoning:** The CLI already warned that regression gates "will fail without a baseline". A
  FAIL row keeps that promise readably.
- **Alternatives considered:** Not recorded.
- **Trade-offs:** None significant. The save-before-gates ordering is still tested by simulating a
  raise.
- **Status:** Accepted. `regression.py`, `models.py:GateSpec` (`06d7aa4`).

## D-014: Distribute as `evalforge-agents`, import as `evalforge_agents` (2026-10-11)
- **Problem:** `evalforge` is taken on PyPI by an unrelated project. That project's wheel also
  ships a top-level `evalforge` import package, so installing both would overwrite files.
- **Decision:** The distribution is `evalforge-agents` and the import package is
  `evalforge_agents`. The CLI command stays `evalforge`.
- **Reasoning:** Keeps the project's name while avoiding both clashes.
- **Alternatives considered:** A rebrand (`trajgate`). Names one character away from existing
  packages (`agent-gate`, `eval-gate`, `agent-ci`) were rejected as confusable, and
  `evalforge-ci` was already taken.
- **Trade-offs:** The name space is crowded with similar tools. Logger names became
  `evalforge_agents.<module>`, a visible change in log output.
- **Consequences:** Releases go through `release.yml`. It checks that the tag matches the version,
  re-runs the checks, and publishes with PyPI Trusted Publishing (OIDC) from a protected `pypi`
  environment.
- **Status:** Accepted. `pyproject.toml` (`83e8105`, `eff4971`).

## D-015: Exit code 2 means only "a gate failed"; usage errors exit 1 (2026-11-05)
- **Problem:** Click usage errors also exited 2, so CI couldn't tell a blocked change from a
  misconfigured step.
- **Decision:** A `TyperGroup` subclass sets `exit_code = 1` on usage errors raised from
  `make_context` and `invoke`. Click's message is unchanged.
- **Reasoning:** "2 = gate failed" is the documented CI contract, and moving usage errors breaks
  nothing documented.
- **Alternatives considered:** A new code for gate failure (such as 3). Rejected because it would
  break scripts that rely on 2.
- **Trade-offs:** Typer 0.27 vendors Click and doesn't export `UsageError`, so the class is found
  by name in `typer.BadParameter.__mro__`. This relies on Click's exception names and on where it
  parses.
- **Status:** Accepted. `cli.py:_GateExitCodeGroup` (`b747942`).

## D-016: A replay is a new run that keeps the original's provenance (2026-11-05)
- **Problem:** `replay` re-grades a saved run without calling the agent. It had two bugs. It
  re-graded errored trials' empty placeholder output, so graders such as `no_forbidden_claims`
  could pass a trial the agent never answered. It also kept the original run's `id`, so
  persisting it overwrote the original row in Postgres.
- **Decision:**
  - Errored trials are copied unchanged: still failed, with no grades.
  - Pass/fail uses the runner's own rule, `runner.trial_success(grades, error)`.
  - A replay gets a new `id` and records `metadata.replayed_from`.
  - It keeps the original `created_at`, `git_sha` and `git_branch`, but takes `suite_version` from
    the suite file it was re-graded with.
  - `replay` exits 1 if the run has trials for tasks that aren't in the suite.
- **Reasoning:** The timestamp and git fields describe when and where the agent produced the
  outputs. A newer `created_at` would let a replay of an old run displace newer real runs as the
  `--baseline-branch` baseline. `suite_version` describes the graders that produced the new grades.
- **Alternatives considered:** Skipping trials for missing tasks. Rejected because it would
  silently change the replayed summary.
- **Trade-offs:** A replay can't be told apart from a real run by `created_at`; you check
  `metadata.replayed_from`. `replay` saves its result but doesn't evaluate gates.
- **Status:** Accepted. `cli.py:replay`, `runner.py:trial_success` (`3003b23`, `37573e5`).
