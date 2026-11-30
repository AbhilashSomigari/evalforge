# Architecture

This document describes EvalForge for contributors, as of v0.3.0. For usage, see the
[README](../README.md). For setup and checks, see [CONTRIBUTING](../CONTRIBUTING.md). The
reasoning behind the design is in [DECISIONS](DECISIONS.md).

## Overview

EvalForge is a CLI and Python library. It runs a **suite** of tasks against an AI agent, grades
every trial, summarizes the results into metrics, and enforces **gates** on those metrics. The
gates can be absolute thresholds or regression limits against a baseline run. The process exit
code is the CI verdict.

Everything produces or reads one artifact, the **`EvalRun`**. It is always written to a JSON file,
and also to Postgres when one is configured. `cli.py` and `api.py` are thin layers over the same
library functions; no logic lives in only one of them.

```mermaid
flowchart TD
  yaml[Suite YAML] --> load[config.load_suite → SuiteSpec]
  load --> runner[EvalRunner.run]
  runner -->|TaskSpec| adapter[AgentAdapter: command or HTTP]
  adapter <-->|TaskSpec ⇄ AgentOutput| agent[(Agent under test)]
  adapter -->|AgentOutput| graders[run_grader: dispatch by type]
  graders -.-> judge[(LLM judge endpoint)]
  graders -.-> human[(Human scores file)]
  graders -->|GradeResult list| trial[TrialResult]
  trial --> summary[summarize → RunSummary]
  summary --> evalrun[EvalRun]
  files[(runs/*.json)] -->|1. baseline| gates[evaluate_gates]
  pg[(Postgres)] -.->|1. baseline| gates
  evalrun -->|2. save_run| files
  evalrun -.->|2. insert_run| pg
  evalrun -->|candidate| gates
  gates --> exit{{exit code 0 / 2 / 1}}
  files --> api[FastAPI run API]
  pg -.-> api
```

The numbers show the fixed order inside `evalforge run`. Dashed edges are optional: Postgres
only when `EVALFORGE_DATABASE_URL` is set, and the judge and human scores only when a suite uses
those grader types.

## Components

All paths are under `src/evalforge_agents/`.

| Component | Location | Responsibility |
|---|---|---|
| Data model | `models.py` | Pydantic models: `SuiteSpec`, `TaskSpec`, `GraderSpec`, `GateSpec`, `AgentOutput`, `GradeResult`, `TrialResult`, `RunSummary`, `EvalRun`, plus `compute_suite_version` |
| Suite loading | `config.py` | YAML → `SuiteSpec`; validation happens in the models |
| Runner | `runner.py` | One coroutine per task × trial, bounded by `asyncio.Semaphore(concurrency)`. Captures per-trial errors. Holds `trial_success` and `summarize` |
| Adapters | `adapters/` | `AgentAdapter` ABC. `CommandAgentAdapter` (subprocess, TaskSpec JSON on stdin, AgentOutput JSON on stdout, 120 s timeout) and `HttpAgentAdapter` (POST via httpx). Retries are opt-in with exponential backoff |
| Graders | `graders/` | `run_grader` dispatches on `spec.type`: 9 deterministic types (`deterministic.py` `REGISTRY`), `llm_judge` (OpenAI-compatible `/chat/completions`) and `human` (scores from a JSON file) |
| Gates | `regression.py` | `evaluate_gates`: absolute `value` thresholds, and `max_regression` deltas against a baseline |
| Per-task analysis | `breakdown.py` | Per-task pass rates and failing graders; baseline-vs-candidate comparison for `compare` and `show` |
| File storage | `storage.py` | `save_run`, `load_run`, `parse_run` (the shared schema check), `find_latest_on_branch` |
| Postgres storage | `db.py` | Optional. Connection pool, schema DDL, `insert_run`, `fetch_run`, `latest_run`, `list_runs`, `hit_rate_limit` |
| CLI | `cli.py` | Typer app. Commands: `run`, `ab`, `compare`, `show`, `replay`, `inspect` and `serve`. Exit-code policy lives here |
| Run API | `api.py` | FastAPI: `/health`, `/runs`, `/runs/{key}`. Bearer API key, rate limiting, CORS and request IDs |
| Logging | `logging_utils.py` | JSON log lines on stderr. Request IDs come from a `ContextVar` |

## Execution flow: `evalforge run`

1. `cli.run` (`cli.py:187`) checks that exactly one of `--agent`/`--url` is given and at most one
   of `--baseline`/`--baseline-branch`.
2. `_load_suite` → `config.load_suite` parses the YAML into a `SuiteSpec`. Pydantic rejects an
   unknown grader type (with a "did you mean" hint), an unknown gate metric, a gate with neither
   `value` nor `max_regression`, and `llm_judge` with `config.base_url`.
3. `EvalRunner.run` (`runner.py:80`) creates one `_one(task, trial)` coroutine per trial and
   `asyncio.gather`s them. Each one:
   - takes the semaphore and calls `adapter.run(task)`;
   - runs the suite-level graders, then the task-level graders, in order;
   - computes success with `trial_success` (`runner.py:25`).

   Any exception becomes a `TrialResult` with `error` set and no grades.
4. `summarize` (`runner.py:119`) derives the `RunSummary` metrics. `EvalRun` records the git SHA
   and branch from environment variables, plus the `suite_version` hash.
5. **Baseline before save:** `_resolve_baseline` (`cli.py:64`) loads `--baseline`, or the latest run
   of this suite on `--baseline-branch` (from Postgres if configured, otherwise from the run files).
6. **Save before gates:** `save_run` writes the JSON file, then `_persist` writes it to Postgres
   if configured.
7. `evaluate_gates` (`regression.py:30`) produces one `GateResult` per gate. A regression gate
   with no baseline is a failed row (`no baseline`), not an exception.
8. Exit code: `0` if all gates pass, `2` if any gate fails, `1` for any input or config error.

## Data model

```mermaid
classDiagram
  SuiteSpec "1" *-- "many" TaskSpec
  SuiteSpec "1" *-- "many" GraderSpec : suite-level
  SuiteSpec "1" *-- "many" GateSpec
  TaskSpec "1" *-- "many" GraderSpec : task-level
  EvalRun "1" *-- "many" TrialResult
  EvalRun "1" *-- "1" RunSummary
  TrialResult "1" *-- "1" AgentOutput
  TrialResult "1" *-- "many" GradeResult
  AgentOutput "1" *-- "many" ToolCall
```

**`EvalRun`** (`models.py:162`) is the product. Its fields:
- `schema_version` (currently 1);
- `id` (UUID), `suite_name`, `created_at`;
- `git_sha`, `git_branch`, `suite_version`;
- `agent_name`, `results`, `summary`, `metadata`.

New fields get defaults; `schema_version` is bumped only when old data can't satisfy the new
shape.

**Trial success** is `error is None` and every configured grader passed. A trial with no graders
passes.

**`RunSummary` metrics** (`runner.py:119`):

| Metric | Derivation |
|---|---|
| `task_success` | Fraction of trials that succeeded |
| `tool_correctness` | Mean score of grades whose grader *name* contains `tool` (0.0 if none) |
| `hallucination_rate` | 1 − mean score of grades whose name contains `halluc` or `forbidden` (0.0 if none) |
| `grader_score` | Mean of all grade scores (1.0 if none) |
| cost, latency, tokens | Means and totals from `AgentOutput.usage` and per-trial latency. Judge tokens come from grade metadata |
| `trials`, `failed_trials` | Counts; `failed_trials` counts only trials with an `error` |

The name-based grouping for `tool_correctness` and `hallucination_rate` is a known limitation
(see [ROADMAP](ROADMAP.md)).

**`suite_version`** (`models.py:110`) is the first 12 hex characters of a SHA-256 over the suite's
canonical JSON, excluding `description` and `concurrency`. `run` and `compare` warn when the
baseline's version differs.

### Postgres schema (`db.py`)

| Table | Columns | Notes |
|---|---|---|
| `runs` | `id` PK, `schema_version`, `suite_name`, `agent_name`, `created_at`, `task_success`, `git_branch`, `suite_version`, `data JSONB` | Indexes on `(suite_name, created_at DESC)` and `(suite_name, git_branch, created_at DESC)`. The full `EvalRun` is stored in `data` |
| `rate_limits` | `window_start`, `client`, `hits`; PK `(window_start, client)` | Fixed one-minute windows, incremented atomically with `INSERT … ON CONFLICT DO UPDATE` |

The DDL is idempotent (`CREATE … IF NOT EXISTS`, `ADD COLUMN IF NOT EXISTS`). There is no
migration tool.

## External integrations

| Service | Purpose | Configuration (env var names) |
|---|---|---|
| Agent under test | Command (subprocess) or HTTP endpoint | `--agent` / `--url` flags |
| LLM judge | OpenAI-compatible chat completions for `llm_judge` grades | `EVALFORGE_JUDGE_API_KEY`, `EVALFORGE_JUDGE_BASE_URL`, `EVALFORGE_JUDGE_MODEL` (only `model` may be set in the suite) |
| Human scores | JSON file mapping task ID → score | `EVALFORGE_HUMAN_SCORES` or grader config |
| Postgres | Run storage and shared rate-limit counters | `EVALFORGE_DATABASE_URL`, `EVALFORGE_DB_POOL_MAX_SIZE` |
| Run API | Read-only access to runs | `EVALFORGE_API_KEY`, `EVALFORGE_RATE_LIMIT_PER_MINUTE`, `EVALFORGE_CORS_ORIGINS`, `EVALFORGE_PORT` (compose) |
| CI context | Git SHA and branch for runs and baselines | `GITHUB_SHA`/`GIT_COMMIT`; branch: `GITHUB_HEAD_REF` → `GITHUB_REF_NAME` → `GIT_BRANCH` |

## Invariants

These are easy to break, and a single unit test rarely catches it.

- **`EvalRun` shape is a compatibility contract.** Both backends validate through
  `storage.parse_run`. Incompatible runs are skipped with a logged warning, and `/runs/{key}`
  returns 409 for them.
- **Order inside `run`:** resolve the baseline *before* saving. Otherwise a branch's first run
  becomes its own baseline. Save *before* evaluating gates, so a run is never lost.
- **Exit code 2 means only "a gate failed".** Click usage errors are remapped to 1 by
  `_GateExitCodeGroup` (`cli.py:131`).
- **Branch detection has no `git` fallback.** Set `GIT_BRANCH` locally.
- **The API checks the rate limit before auth**, so key guesses are throttled. Keys are compared
  with `secrets.compare_digest`.
- **The judge key and endpoint come only from the environment**, never from committed suite files.
- **`psycopg` is imported lazily.** The CI `eval` job runs without the `postgres` extra to prove
  it.
- **Logging writes through `_StderrProxy`**, not a captured `sys.stderr`, so it survives stderr
  being swapped (as Typer's `CliRunner` does).
- **`db._connect` probes with one direct connection before creating the pool**, so a bad URL fails
  fast with the real error.

## Trust boundaries

- `tool_calls` in `AgentOutput` are **self-reported** by the agent; EvalForge never observes tool
  execution.
- The agent currently receives the full `TaskSpec`, including `expected_output` and grader config.
- The agent subprocess inherits EvalForge's environment.

The last two are tracked in the [ROADMAP](ROADMAP.md).
