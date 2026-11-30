# Roadmap

Status definitions:
- **Planned**: agreed, not started.
- **In progress**: work started.
- **Implemented**: code exists, but isn't verified yet.
- **Tested**: tests ran and passed.
- **Completed**: tested, documented and released.
- **Blocked**: can't proceed; the reason is given.

User-facing changes per release are in the [CHANGELOG](../CHANGELOG.md).

## Completed

| Feature | Evidence | Released |
|---|---|---|
| Suite → runner → graders → gates pipeline; command and HTTP adapters; JSON run artifacts | `tests/test_runner.py`, `test_adapters.py`, `test_cli.py`; CI demo suite | 0.1.0 (2026-10-11) |
| 11 grader types: 9 deterministic, `llm_judge`, `human` | Unit tests cover only `tool_sequence`, `no_forbidden_claims`, `human` and `llm_judge` (`tests/test_graders.py`, `test_human_grader.py`, `test_llm_judge.py`). The CI demo suite runs `contains`, `tool_arguments` and `citation_groundedness` end to end. **`exact_match`, `regex`, `similarity` and `json_contract` have no automated test** (see Planned) | 0.1.0 |
| Absolute and regression gates; `--baseline` / `--baseline-branch`; `suite_version` hash | `tests/test_regression.py`, `test_suite_version.py`, `test_cli.py` | 0.1.0 |
| Optional Postgres backend; read-only run API with auth, rate limiting (shared in Postgres) and CORS | `tests/test_db.py` (CI `db` job), `test_api.py`, `test_api_security.py` | 0.1.0 |
| `run`, `ab`, `compare`, `replay`, `inspect` and `serve` commands | `tests/test_cli.py` | 0.1.0 |
| Structured JSON logging with request IDs; Docker image and Compose setup | `tests/test_logging_utils.py` | 0.1.0 |
| `show` (per-task results) and a per-task table in `compare` | `tests/test_cli.py`, `test_breakdown.py` | 0.2.0 (2026-11-04) |
| Real-LLM example agents (Claude, gpt-4o); live suite (8 tasks) and hard suite (7 tasks) | `examples/agents/`, `examples/suites/`; agents linted in CI | 0.2.0 |
| `replay` exits 1 for tasks missing from the suite | `tests/test_cli.py` | 0.2.0 |
| API reports the package version; a test guards version drift | `tests/test_version.py` | 0.2.0 |
| `replay` keeps errored trials failed and writes a new run ID | `tests/test_cli.py` (3 tests) | 0.2.1 (2026-11-05) |
| LLM judge endpoint taken from the environment only (**breaking**) | `tests/test_llm_judge.py` | 0.3.0 (2026-11-05) |
| Exit code 2 reserved for failed gates; usage errors exit 1 | `tests/test_cli.py` (parametrized) | 0.3.0 |

Test suite at v0.3.0: 105 passed, 16 skipped without a database (all run in the CI `db` job).

## Planned: correctness and trust (next)

| Item | Notes |
|---|---|
| Classify metrics by grader type or an explicit category, not by name substrings | Affects `tool_correctness` and `hallucination_rate` |
| Validate grader config when the suite loads | Make a missing or misspelled grader option a config error (exit 1) before any agent call. Also reject unknown suite keys and invalid `concurrency` / `trials_per_task`. Unknown grader *types* are done (see Tested) |
| Send the agent only what it needs | Leave out `expected_output`, grader config and metadata. Protocol change; will be versioned |
| Don't pass EvalForge credentials to the agent subprocess | Filter the inherited environment (judge key, database URL) |
| Statistical regression gates | Confidence intervals or significance tests on deltas; a minimum trial count |
| Unit tests for every grader type, including edge cases | Covers `exact_match`, `contains`, `regex`, `similarity`, `json_contract`, `tool_arguments` and `citation_groundedness` |
| Keep gate evaluation running when Postgres is unavailable during `run` | Warn instead of aborting |
| A `tool_sequence` option that fails on extra or forbidden tool calls | Today extra calls are ignored |
| A negation-aware forbidden-claim option | Currently a substring match |
| Weighted `grader_score` using `GraderSpec.weight` | Non-default weights are rejected until this exists |
| A grader over `AgentOutput.trajectory` events | The trajectory is recorded in every run, but no grader reads it yet |

## Planned: later

From the README roadmap:
- Distributed runner workers.
- Human review queues.
- Richer LLM/NLI groundedness graders.
- Environment snapshots and state-based outcome grading.
- Provider-native OpenAI and Anthropic adapters.
- Statistical confidence intervals and flaky-eval detection.
- Prompt/model matrix experiments.
- GitHub PR annotations.
- An observability UI built on the run schema.

## Tested (not yet released)

| Feature | Evidence |
|---|---|
| Unknown grader types rejected at suite load (exit 1, with a "did you mean" suggestion) | `tests/test_graders.py` (3 tests), `tests/test_cli.py::test_unknown_grader_type_is_a_clean_error_before_running_anything`; all 4 fail on the previous code |
| Non-default grader `weight` rejected at load (it was never used) | `tests/test_graders.py::test_a_non_default_grader_weight_is_rejected_until_weighting_exists` |

## In progress

None.

## Blocked

None.
