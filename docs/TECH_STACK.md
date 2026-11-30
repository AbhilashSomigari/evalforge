# Technology stack

The ranges below are the supported ranges declared in `pyproject.toml`. "Locked" is the version
pinned in `requirements/*.lock` as of v0.3.0.

## Runtime

| Technology | Range (locked) | Role | Why chosen |
|---|---|---|---|
| Python | `>=3.11` (CI, Docker: 3.12) | Language | Async-first (`asyncio`) and typed throughout. Why the floor is 3.11 rather than 3.10 isn't recorded; no 3.11-only feature (e.g. `tomllib`, `TaskGroup`, `ExceptionGroup`) is used |
| pydantic | `>=2.8,<3` (2.14.0) | Data model and validation for suites and run artifacts | Validates YAML/JSON at the boundary, generates JSON, and gives one schema for files, Postgres and the API |
| PyYAML | `>=6,<7` (6.0.3) | Suite files | Human-written, diff-friendly suites committed next to the agent code |
| Typer (Click) | `>=0.12,<1` (0.27.3; Click 8.5.0) | CLI | Type-hint-driven options. Typer 0.27 vendors Click (see D-015) |
| Rich | `>=13,<15` (14.3.4) | CLI tables and output | Readable gate and comparison tables in CI logs |
| httpx | `>=0.27,<1` (0.28.1) | HTTP agent adapter and LLM judge client | Async client with timeouts; `MockTransport` for tests |
| FastAPI | `>=0.115,<1` (0.143.0; Starlette 1.7.0) | Run API | Dependency injection for auth and rate limiting; pydantic response models |
| uvicorn | `>=0.30,<1` (0.54.0) | ASGI server for `evalforge serve` | Standard FastAPI server |
| psycopg 3 + psycopg_pool | `>=3.1,<4`, optional `postgres` extra (3.3.6 / 3.3.3) | Postgres backend | Modern driver with a connection pool and JSONB support. Optional and lazily imported, so file-only users don't need it (D-002) |

## Development and delivery

| Tool | Purpose | Configuration |
|---|---|---|
| pytest + pytest-asyncio | Tests (`tests/`, 15 files). Postgres tests skip without `EVALFORGE_DATABASE_URL` | `[tool.pytest.ini_options]` in `pyproject.toml` |
| httpx2 | Test client dependency for Starlette 1.7 | `dev` extra |
| ruff (`>=0.16.10,<0.17`) | Lint. The minor version is pinned because the default rules grow (D-008) | `[tool.ruff]` |
| mypy | Type checking `src/` | `[tool.mypy]` |
| uv | Generates the hash-pinned lockfiles (`make lock`). Needed only to regenerate them (D-012) | `Makefile` |
| setuptools | Build backend (src layout) | `[build-system]` |
| GitHub Actions | `evalforge.yml`: `eval` (lint, types, tests, demo suite; no DB), `db` (Postgres service), `package` (build + `twine check --strict`). `release.yml`: publishing on `v*` tags | `.github/workflows/` |
| PyPI Trusted Publishing | OIDC publish from the `pypi` environment, with no stored token | `release.yml` |
| Docker / Compose | Non-root `python:3.12-slim` image, plus Postgres. Refuses to start without secrets and binds to localhost (D-011) | `Dockerfile`, `docker-compose.yml`, `.env.example` |

## Lockfiles

| File | Profile | Used by |
|---|---|---|
| `requirements/runtime.lock` | runtime + `postgres` | Docker image |
| `requirements/dev.lock` | `dev` (no `postgres`) | CI `eval` job: proves nothing imports psycopg at module level |
| `requirements/dev-postgres.lock` | `dev` + `postgres` | CI `db` job, local development |

Install with `pip install --require-hashes -r <lock>`, then `pip install --no-deps -e .`.
Regenerate the locks after any dependency change; CI doesn't check that they're fresh.
