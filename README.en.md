<!-- Language switch -->
[Polski](README.md) · **English**

---

> ### 🎥 YouTube recording
> There is a video recording for this repository. In it, I show step by step how to write a specification and then have an AI agent build a working API.
> If you prefer watching to reading, start with the video and treat this README as supplementary material.
>
> 👉 **[Watch the recording on YouTube](https://youtu.be/ADjsremtiTI)**

---

# room-reservations-api

A small FastAPI HTTP API that lets employees book conference rooms without double bookings.

The project shows Spec Driven Development with an AI agent. First, the specification is written in the `spec/` directory: a PRD, requirements in EARS notation, a C4 architecture and ADR decisions. The agent reviews it and points out ambiguities, contradictions and missing edge cases. Then it prepares a plan and implements it in six stages. After each stage it runs the tests, the linter and the type checker, and I make the commit myself after reviewing the changes. The whole path from an empty directory to a working API can be reproduced from the files in this repository.

## Table of contents

- [What this project shows](#what-this-project-shows)
- [Spec-driven workflow](#spec-driven-workflow)
- [Architecture](#architecture)
- [Directory structure](#directory-structure)
- [Tech stack](#tech-stack)
- [Requirements](#requirements)
- [Installation](#installation)
- [Configuration](#configuration)
- [Running](#running)
- [Endpoints](#endpoints)
- [Reservation rules](#reservation-rules)
- [Error messages](#error-messages)
- [Concurrency and database locking](#concurrency-and-database-locking)
- [Tests and code quality](#tests-and-code-quality)
- [Known discrepancies and next steps](#known-discrepancies-and-next-steps)

## What this project shows

- **The specification as the source of truth.** The agent implements what `spec/` describes. When the specification is unclear or contradictory, it stops and asks.
- **Requirements in EARS notation.** Each requirement has an identifier from `REQ-01` to `REQ-18`. Test names include that identifier, e.g. `test_req09_overlapping_reservation_is_rejected`.
- **BDD scenarios in Gherkin.** They describe examples of behavior. Tests are written in pytest, without pytest-bdd.
- **Decisions in ADRs.** Each ADR file records one decision, its rationale, and its pros and cons.
- **`AGENTS.md` as instructions for the agent.** It describes the way of working, the tools and the definition of done. `CLAUDE.md` contains only the reference `@AGENTS.md`.
- **No double bookings without extra infrastructure.** SQLite with `BEGIN IMMEDIATE` serializes transactions, so concurrent requests cannot store overlapping reservations.
- **One request, one session, one transaction.** Authentication and the service work on the same `AsyncSession`. The service commits the transaction explicitly before the endpoint returns a response.
- **A pure domain and an injected clock.** `domain.py` does not import FastAPI or SQLAlchemy. The current time comes from `Clock`, and tests replace it with `FakeClock`.
- **A consistent error format.** Every 422 response is a list, like in FastAPI. Responses 401, 404, 409 and 503 have the form `{"detail": "tekst"}`.

## Spec-driven workflow

| Step | What happens | Result |
| --- | --- | --- |
| 1 | Project skeleton: `uv init --package --name rezerwacje` | `pyproject.toml`, `src/rezerwacje/` |
| 2 | Specification and instructions for the agent | `spec/PRD.md`, `spec/WYMAGANIA.md`, `spec/ARCHITEKTURA.md`, `spec/adr/`, `AGENTS.md`, `CLAUDE.md` |
| 3 | The agent reviews the specification and writes no code | `odpowiedz1.md` |
| 4 | I make decisions, the agent applies them to `spec/` | `decyzje1.md`, specification v2, `ADR-003` |
| 5 | The agent prepares a plan, I answer its questions | `plan.md`, specification v3 |
| 6 | Six implementation stages, each with its own prompt and its own commit | code in `src/`, tests in `tests/` |
| 7 | Final review: comparing the code with the specification | `podsumowanie.md` |

Implementation stages from `plan.md`:

1. Project configuration.
2. Domain and clock.
3. Database and seed data.
4. Authentication and the room list.
5. Creating reservations.
6. Listing and cancelling reservations.

All the prompts I sent to the agent are in `prompty.txt`. In the recording I worked with Claude Code. I keep `prompty.txt` in the repository only so that the workflow can be reproduced. In a regular project it does not need to be there.

## Architecture

Application component diagram from `spec/ARCHITEKTURA.md`:

```mermaid
flowchart TB
    routers["api/<br/>routery HTTP"] --> services["services.py<br/>przypadki użycia"]
    routers --> auth["auth.py<br/>bieżący użytkownik"]
    services --> domain["domain.py<br/>czyste reguły"]
    services --> repo["repository.py<br/>dostęp do danych"]
    services --> clock["clock.py<br/>bieżący czas"]
    repo --> db["db.py<br/>silnik, sesja, BEGIN IMMEDIATE"]
```

| Module | Responsibility |
| --- | --- |
| `api/` | HTTP routers. They contain no business logic and call `services`. Authentication is a router dependency. |
| `auth.py` | `hash_token` (SHA-256) and the `get_current_user` dependency based on `HTTPBearer(auto_error=False)`. |
| `services.py` | Use cases: room list, creating, listing and cancelling reservations. Each function commits the transaction explicitly. |
| `domain.py` | `MIN_DURATION`, `MAX_DURATION`, `validate_interval`, `overlaps`, `has_started` and the domain exceptions. |
| `repository.py` | Database queries. They do not commit transactions. |
| `db.py` | Engine with `BEGIN IMMEDIATE`, session factory, `create_schema`, `get_session`. No global engine. |
| `clock.py` | `Clock` (Protocol), `SystemClock` and the `get_clock` dependency. |
| `models.py` | SQLAlchemy models `User`, `Room`, `Reservation` and the `UTCDateTime` column type. |
| `schemas.py` | Pydantic request and response models with date validation. |
| `config.py` | `Settings` based on `pydantic-settings`. |
| `seed.py` | Seed data and user tokens. |
| `main.py` | `create_app(settings)`, routers, exception handlers and lifespan. |

Domain exceptions are mapped to HTTP status codes in one place: the handlers in `main.py`. `create_app` creates the engine and the session factory and stores them in `app.state`, so tests build the application with their own database.

## Directory structure

```
rezerwacje-api/
├── AGENTS.md                        # agent working rules and definition of done
├── CLAUDE.md                        # reference @AGENTS.md
├── odpowiedz1.md                    # specification review prepared by the agent
├── decyzje1.md                      # decisions after the specification review
├── plan.md                          # implementation plan in 6 stages
├── podsumowanie.md                  # final comparison of code and specification
├── prompty.txt                      # prompts from the consecutive stages
├── pyproject.toml
├── spec/
│   ├── PRD.md                       # goal, scope, endpoints, data model, error messages
│   ├── WYMAGANIA.md                 # REQ-01 to REQ-18 (EARS) and BDD scenarios
│   ├── ARCHITEKTURA.md              # C4 diagrams, rules, tables, running
│   └── adr/
│       ├── ADR-001-sqlite-blokada-zapisu.md
│       ├── ADR-002-uwierzytelnianie-token.md
│       └── ADR-003-sesja-i-format-bledow.md
├── src/rezerwacje/
│   ├── __init__.py
│   ├── main.py
│   ├── config.py
│   ├── db.py
│   ├── models.py
│   ├── schemas.py
│   ├── domain.py
│   ├── clock.py
│   ├── auth.py
│   ├── repository.py
│   ├── services.py
│   ├── seed.py
│   └── api/
│       ├── __init__.py
│       ├── rooms.py
│       └── reservations.py
└── tests/
    ├── conftest.py                  # app with a database in tmp_path, FakeClock, httpx clients
    ├── test_config.py
    ├── test_db.py
    ├── test_domain.py
    ├── test_auth.py
    ├── test_rooms.py
    └── test_reservations.py
```

## Tech stack

| Dependency | Version in `pyproject.toml` | Role |
| --- | --- | --- |
| `fastapi` | `>=0.165.2` | HTTP framework |
| `uvicorn[standard]` | `>=0.56.0` | ASGI server |
| `sqlalchemy[asyncio]` | `>=2.1.10` | ORM in async mode |
| `aiosqlite` | `>=0.22.1` | Asynchronous SQLite driver |
| `pydantic-settings` | `>=2.16.4` | Configuration from environment variables |

Development dependencies: `httpx`, `pytest`, `pytest-asyncio`, `ruff` and `ty`.

## Requirements

- Python **3.14** or newer
- [uv](https://docs.astral.sh/uv/) for dependency management
- Git

## Installation

```bash
git clone https://github.com/kmprograms/room-reservations-api
cd rezerwacje-api
uv sync
```

## Configuration

`Settings` in `src/rezerwacje/config.py` reads two environment variables:

| Variable | Type | Default | Description |
| --- | --- | --- | --- |
| `DATABASE_URL` | `str` | `sqlite+aiosqlite:///./rezerwacje.db` | Database URL for SQLAlchemy in async mode. |
| `DB_LOCK_TIMEOUT` | `float` | `5.0` | Database lock wait limit in seconds (ADR-001, ADR-003, REQ-18). |

The `*.db` and `*.db-journal` files are in `.gitignore`.

## Running

```bash
uv run python -m rezerwacje.seed
uv run uvicorn rezerwacje.main:app --reload
```

The first command drops the tables and creates them again. It adds the rooms "Sala A" (8 people), "Sala B" (12 people) and "Sala C" (4 people) and the users "ala" and "bartek". It prints their tokens to the console once, in this form:

```
User tokens (the database stores only their SHA-256 hashes):
ala: <token>
bartek: <token>
```

The database stores only the SHA-256 hashes of the tokens. Every `seed` run creates new tokens and deletes all reservations.

The second command starts the API. Swagger UI is available at `http://127.0.0.1:8000/docs`. The "Authorize" button accepts a token from `seed`. The documentation (`/docs`, `/redoc`, `/openapi.json`) is public, and all other endpoints require a token.

The package has no console script (`[project.scripts]`). The application is started by `uvicorn`. Locally the API runs over HTTP on `127.0.0.1`. TLS is meant to be provided by a reverse proxy, and its configuration is out of the project's scope.

## Endpoints

| Method | Path | Description | Requirements |
| --- | --- | --- | --- |
| GET | `/rooms` | Room list | REQ-02 |
| POST | `/reservations` | New reservation | REQ-03 to REQ-11, REQ-16 |
| GET | `/reservations` | My reservations | REQ-11, REQ-12 |
| DELETE | `/reservations/{id}` | Cancel a reservation | REQ-13 to REQ-15 |

Every request requires the `Authorization: Bearer <token>` header (REQ-01).

New reservation (request):

```json
{"room_id": 1, "start": "2027-01-15T10:00:00+01:00", "end": "2027-01-15T11:30:00+01:00"}
```

Reservation (response to the request above, times in UTC):

```json
{"id": 10, "room_id": 1, "start": "2027-01-15T09:00:00Z", "end": "2027-01-15T10:30:00Z"}
```

Reservation list (response):

```json
{"items": [{"id": 10, "room_id": 1, "start": "2027-01-15T09:00:00Z", "end": "2027-01-15T10:30:00Z"}], "total": 1}
```

`GET /reservations` accepts `limit` from 1 to 100 (default 20) and `offset` from 0 to `2**63 - 1` (default 0). The list includes past, ongoing and future reservations. It is sorted by `start`, and by `id` when `start` is equal. `total` is the number of all reservations of the user.

## Reservation rules

- `start` and `end` are ISO 8601 strings with a time zone, e.g. `2027-01-15T10:00:00+01:00` or `2027-01-15T09:00Z`.
- Times must be full minutes. Non-zero seconds or fractions of a second give 422 (REQ-16).
- `end` must be later than `start`. A reservation lasts from 15 minutes to 4 hours, and both bounds are allowed.
- `start` must be later than the current time.
- Reservations of the same room must not overlap. Touching reservations (one ends exactly when the other starts) are allowed.
- A user sees and cancels only their own reservations. Only a reservation that has not started yet can be cancelled.
- Times are stored in UTC, and responses return them with the `Z` suffix, without fractions of a second.

Order of checks when creating a reservation: REQ-01, schema validation (REQ-04 to REQ-06, REQ-16, REQ-17), REQ-07, REQ-08, REQ-09. The only exception is a body that is not valid JSON. It gives 422 even before the token is checked.

## Error messages

| Situation | Code | Body |
|---|---|---|
| Missing or unknown token (REQ-01) | 401 | `{"detail": "Not authenticated"}` |
| Room does not exist (REQ-08) | 404 | `{"detail": "Room not found"}` |
| Reservation does not exist or belongs to someone else (REQ-14) | 404 | `{"detail": "Reservation not found"}` |
| Conflict (REQ-09, REQ-10) | 409 | `{"detail": "Room is already reserved for this time"}` |
| Reservation has already started (REQ-15) | 409 | `{"detail": "Reservation has already started"}` |
| `end` is not later than `start` (REQ-05) | 422 | list, `type`: `end_not_after_start` |
| Duration outside 15 min to 4 h (REQ-06) | 422 | list, `type`: `invalid_duration` |
| `start` is not in the future (REQ-07) | 422 | list, `type`: `start_in_past` |
| Not a full minute (REQ-16) | 422 | list, `type`: `not_full_minute` |
| Time that cannot be converted to UTC (REQ-17) | 422 | list, `type`: `datetime_out_of_range`, `loc` points to the field |
| Database busy for more than 5 s (REQ-18) | 503 | `{"detail": "Database is busy, retry later"}` |

Example of a 422 error:

```json
{"detail": [{"type": "start_in_past", "loc": ["body", "start"], "msg": "Start must be in the future"}]}
```

A missing reservation and someone else's reservation give an identical 404 response, so the API does not reveal that other users' reservations exist. The 401 response has the `WWW-Authenticate: Bearer` header, and the 503 response has the `Retry-After: 1` header.

## Concurrency and database locking

A plain "SELECT first, then INSERT" has a race condition. Two requests can see a free slot at the same time and both store a reservation. ADR-001 solves this in SQLite: every transaction starts with `BEGIN IMMEDIATE`, so only one connection can write at a time. The conflict check and the insert run in the same transaction, so the second request waits and then sees the stored reservation.

The engine in `src/rezerwacje/db.py`:

```python
engine = create_async_engine(
    settings.database_url,
    connect_args={"timeout": settings.db_lock_timeout},
)
event.listen(engine.sync_engine, "connect", _on_connect)
event.listen(engine.sync_engine, "begin", _on_begin)
```

`_on_connect` sets `isolation_level = None` and `PRAGMA foreign_keys=ON`. `_on_begin` sends `BEGIN IMMEDIATE`. When the lock wait exceeds `DB_LOCK_TIMEOUT`, a handler in `main.py` turns an `OperationalError` with the message "database is locked" into 503. Other `OperationalError` errors give 500.

The price is serialized transactions, including read-only ones. ADR-001 considers this acceptable at this scale. For heavy traffic it points to moving to PostgreSQL with an `EXCLUDE USING gist` constraint.

## Tests and code quality

The definition of done from `AGENTS.md`. All commands must finish without errors:

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run ty check
```

- Tests use `pytest-asyncio` with `asyncio_mode = "auto"` and an `httpx.AsyncClient` with `ASGITransport`.
- Each test has a database in a file in `tmp_path`, not in `:memory:`, because every connection to `:memory:` sees a separate database.
- Time in tests is set by `FakeClock` through `app.dependency_overrides`.
- REQ-10 tests send concurrent requests with `asyncio.gather` and check that exactly one reservation was created.
- Ruff enables the `E`, `F`, `I`, `B`, `UP`, `ANN`, `ASYNC`, `S` rules. In `tests/**`, `S101`, `S105` and `S106` are disabled because the tokens in tests are fake.
- The type checker is `ty`.

| Test file | Scope |
| --- | --- |
| `tests/test_config.py` | `Settings` defaults and reading from the environment |
| `tests/test_db.py` | UTC in the database, `BEGIN IMMEDIATE`, lock timeout, foreign keys, `CHECK`, indexes, `seed` |
| `tests/test_domain.py` | Interval, overlap and reservation start rules |
| `tests/test_auth.py` | REQ-01 and the public API documentation |
| `tests/test_rooms.py` | REQ-02 and REQ-18 |
| `tests/test_reservations.py` | Creating, listing and cancelling reservations, input validation |

At the time of the final review (`podsumowanie.md`), `pytest` reported 233 passed, and `ruff check`, `ruff format --check` and `ty check` reported no issues.

## Known discrepancies and next steps

The final review in `podsumowanie.md` confirms that all requirements from REQ-01 to REQ-18 are implemented and tested. It also found discrepancies that I did not fix in the recording:

1. **Connection pool vs REQ-18.** The engine uses the default pool. With many concurrent requests, 503 may arrive later than after 5 s, and under longer overload the pool's `TimeoutError` gives 500. This comes from code analysis, not from a load test.
2. **Unusual number formats in path and query.** For example, `limit=1.0` gives 200, and `DELETE /reservations/1_0` cancels the reservation with id 10. In the request body the same value gives 422.
3. **Order of REQ-01 and REQ-18.** With a locked database, an unknown token gives 503 instead of 401, because checking the token requires a database read.
4. **Date validator.** The regular expression makes the time zone optional, and a date without a time zone is rejected only by `AwareDatetime`. The client still gets 422.
5. **Overlap rule in two places.** The SQL query in `repository.py` is what runs, while `domain.overlaps` is used only by the domain tests.
6. **Shape of the `start_in_past` error.** It lacks the `input` and `ctx` fields that default FastAPI errors have.

Items 1, 2, 3 and 6 need a decision in the specification. Items 4 and 5 can be fixed in the code alone. Each fix is another pass through the same loop: change the specification, commit, new plan, stages and review.

An extra exercise from the recording: change the `GET /rooms` response from a plain array to an object with a `rooms` key whose value is the room list. Start with the specification, not the code.