# Plan implementacji

Podstawa: specyfikacja v3 oraz `decyzje1.md`. Etap 0 z `decyzje1.md` (punkty 1.12, 1.13, 2.6) to w tym planie etap 1.

Każdy etap kończy się poleceniami z "Definicji ukończenia": `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run ty check`. Plan nie zawiera niczego z sekcji "Poza zakresem" w PRD.

## Etap 1. Konfiguracja projektu

Pliki:

- `pyproject.toml`
  - zależności przez `uv add`: `fastapi`, `uvicorn[standard]`, `sqlalchemy[asyncio]`, `aiosqlite`, `pydantic-settings`,
  - zależności deweloperskie przez `uv add --dev`: `pytest`, `pytest-asyncio`, `httpx`, `ruff`, `ty`,
  - usunięcie `[project.scripts]` (1.12),
  - `[tool.ruff]`: `target-version = "py314"`, reguły `E, F, I, B, UP, ANN, ASYNC, S`, `per-file-ignores` dla `tests/**`: `S101`, `S105`, `S106` (1.13),
  - pytest: `asyncio_mode = "auto"`, `testpaths = ["tests"]`,
  - `[tool.ty]`: Python 3.14.
- `uv.lock`: aktualizuje go uv.
- `src/rezerwacje/__init__.py`: usunięcie funkcji `main` (1.12).
- `.gitignore`: `*.db`, `*.db-journal` (2.6).
- `src/rezerwacje/config.py`: `Settings` z polami `database_url` (zmienna `DATABASE_URL`, domyślnie `sqlite+aiosqlite:///./rezerwacje.db`) oraz `db_lock_timeout` (zmienna `DB_LOCK_TIMEOUT`, domyślnie 5 s).
- `tests/test_config.py`: wartości domyślne i odczyt `DATABASE_URL` ze środowiska (decyzja 1).

Wymagania: brak bezpośrednich. Etap przygotowuje REQ-18 (limit 5 s).
ADR: ADR-001 (limit 5 s), ADR-003 (limit w `Settings`, żeby test mógł go skrócić).

## Etap 2. Domena i zegar

Pliki:

- `src/rezerwacje/domain.py`, bez importów FastAPI i SQLAlchemy:
  - `MIN_DURATION` (15 min), `MAX_DURATION` (4 h),
  - `validate_interval(start, end)`: najpierw REQ-05, potem REQ-06. Zgłasza `InvalidInterval` z kodem `end_not_after_start` lub `invalid_duration`,
  - `overlaps(a_start, a_end, b_start, b_end)`: warunek z REQ-09, przedziały stykające się nie nachodzą,
  - `has_started(start, now)`: wspólna reguła REQ-07 i REQ-15 ("`start` nie jest późniejszy niż bieżący czas"),
  - wyjątki: `InvalidInterval`, `ReservationInPast`, `RoomNotFound`, `ReservationNotFound`, `ReservationConflict`, `ReservationAlreadyStarted`.
- `src/rezerwacje/clock.py`: `Clock` (Protocol z metodą `now()`), `SystemClock` (czas UTC ze strefą), zależność `get_clock`.
- `tests/test_domain.py`.

Testy:

- `test_req05_end_equal_to_start_is_invalid`
- `test_req05_end_before_start_reports_only_end_not_after_start`
- `test_req06_duration_bounds`: 15 min i 4 h poprawne, 14 min i 4 h 1 min błędne
- `test_req09_overlap_rules`: stykanie z obu stron, nachodzenie od początku i od końca, zawieranie w obie strony, przedziały identyczne, przedziały rozłączne
- `test_req07_start_equal_to_now_has_started`
- `test_req15_start_before_now_has_started`

Wymagania: REQ-05, REQ-06, REQ-07, REQ-09, REQ-15 (czyste reguły).
ADR: brak. Zasady z `ARCHITEKTURA.md`: czysta domena, czas wyłącznie z `Clock`.

## Etap 3. Baza danych i dane startowe

Pliki:

- `src/rezerwacje/models.py`:
  - `UTCDateTime` (`TypeDecorator`): zapis w UTC bez strefy, odczyt z `tzinfo=UTC`,
  - `User` (`id`, `name`, `token_hash` unikalny), `Room` (`id`, `name`, `capacity`), `Reservation` (`id`, `room_id`, `user_id`, `start`, `end`),
  - klucze obce do `rooms.id` i `users.id`, indeksy `(room_id, start)` i `(user_id, start)`, `CHECK (end > start)`.
- `src/rezerwacje/db.py`, bez globalnego silnika:
  - `create_engine(settings)` z `connect_args={"timeout": settings.db_lock_timeout}`,
  - zdarzenie `connect`: `isolation_level = None`, `PRAGMA foreign_keys=ON`,
  - zdarzenie `begin`: `BEGIN IMMEDIATE`,
  - `create_session_factory(engine)` z `expire_on_commit=False`, `create_schema(engine)`.
- `src/rezerwacje/auth.py`: na razie tylko `hash_token` (SHA-256), bo potrzebuje go `seed`.
- `src/rezerwacje/seed.py`: `drop_all` i `create_all`, sale "Sala A" (8), "Sala B" (12), "Sala C" (4), użytkownicy "ala" i "bartek" z tokenami `secrets.token_urlsafe(32)`. Baza dostaje tylko skrót. Tokeny trafiają na konsolę. Uruchomienie: `uv run python -m rezerwacje.seed`.
- `tests/conftest.py`: fixture `settings` (baza w pliku w `tmp_path`) oraz `engine` (schemat i `dispose`).
- `tests/test_db.py` (decyzja 1).

Testy:

- `test_req11_datetime_is_stored_in_utc_and_read_as_aware`: zapis z `+01:00`, surowa wartość w bazie w UTC, odczyt przez ORM z `tzinfo=UTC`
- `test_req10_transaction_takes_write_lock_at_begin`: druga sesja czeka na pierwszą także przy samym odczycie
- `test_req18_lock_wait_over_timeout_raises_operational_error`: skrócony limit, komunikat "database is locked"
- `test_foreign_keys_are_enforced`
- `test_check_end_after_start_is_enforced`
- `test_seed_creates_rooms_and_users_with_hashed_tokens`: 3 sale, 2 użytkowników, w bazie skrót, na konsoli token

Wymagania: REQ-10, REQ-11, REQ-18 (warstwa bazy).
ADR: ADR-001 w całości (przed pierwszym endpointem), ADR-002 (skrót tokenu, `seed`).

## Etap 4. Uwierzytelnianie i lista sal

Pliki:

- `src/rezerwacje/db.py`: `get_session`. Jedna `AsyncSession` na żądanie z `app.state`. Po `yield` tylko wycofanie niezatwierdzonych zmian i zamknięcie, bez `commit`.
- `src/rezerwacje/auth.py`: `HTTPBearer(auto_error=False)`, `get_current_user` na tej samej sesji. Brak lub nieznany token daje `401`, `{"detail": "Not authenticated"}` i `WWW-Authenticate: Bearer`.
- `src/rezerwacje/repository.py`: `get_user_by_token_hash`, `list_rooms` (sortowanie po `id`).
- `src/rezerwacje/services.py`: `list_rooms` z jawnym `commit`.
- `src/rezerwacje/schemas.py`: `RoomOut`.
- `src/rezerwacje/api/__init__.py`, `src/rezerwacje/api/rooms.py`: `GET /rooms`.
- `src/rezerwacje/main.py`: `create_app(settings=None)`, silnik i fabryka sesji w `app.state`, lifespan (schemat i `dispose`), routery, handler `OperationalError` z "database is locked" na 503 z `Retry-After: 1`. Inne `OperationalError` dalej dają 500. Na końcu `app = create_app()`.
- `tests/conftest.py`: aplikacja z bazą w `tmp_path`, `FakeClock` przez `app.dependency_overrides`, klient `httpx.AsyncClient` z `ASGITransport`, schemat i `dispose` w fixture, dane: sale 1 i 2, użytkownicy "ala" i "bartek" ze sztucznymi tokenami.
- `tests/test_auth.py`, `tests/test_rooms.py`.

Testy:

- `test_req01_missing_authorization_returns_401`: kod, treść, nagłówek `WWW-Authenticate: Bearer`
- `test_req01_unknown_token_returns_401`
- `test_req01_invalid_authorization_header_returns_401`: `"Basic TOKEN_ALI"`, `"Bearer"`, `"Bearer "`, `"Bearer  TOKEN_ALI"`
- `test_req01_scheme_is_case_insensitive`: `"bearer TOKEN_ALI"` daje 200
- `test_req02_rooms_are_sorted_by_id`
- `test_req02_no_rooms_returns_empty_list`
- `test_req18_locked_database_returns_503_with_retry_after`: osobne połączenie trzyma `BEGIN IMMEDIATE`, limit skrócony w `Settings`
- `test_api_docs_are_public`: `/docs`, `/redoc`, `/openapi.json` bez tokenu dają 200 (wyjątek z PRD)

Wymagania: REQ-01, REQ-02, REQ-18.
ADR: ADR-002, ADR-003 (jedna sesja na żądanie razem z `auth.py`, 503, format 401).

## Etap 5. Tworzenie rezerwacji

Pliki:

- `src/rezerwacje/schemas.py`:
  - `ReservationCreate`: `extra="forbid"`, `room_id` jako ścisły `int` od 1 do `2**63 - 1`, `start` i `end` jako `AwareDatetime` z `BeforeValidator` (decyzja 4),
  - `BeforeValidator`: tylko tekst (inny typ daje `datetime_type`), kształt RFC 3339 (inny daje `datetime_parsing`), pełna minuta sprawdzana na tekście (REQ-16, `not_full_minute`), bo parser obcina ułamek dłuższy niż 6 cyfr,
  - `AfterValidator`: przeliczenie na UTC z błędem 422 przy przepełnieniu (REQ-17, decyzja 3),
  - `model_validator(mode="after")`: wywołuje `validate_interval` i zamienia `InvalidInterval` na `PydanticCustomError`,
  - `ReservationOut`: daty w formacie `2027-01-15T09:00:00Z` (REQ-11).
- `src/rezerwacje/repository.py`: `room_exists`, `find_conflict` (warunek z REQ-09 w SQL dla jednej sali, indeks `(room_id, start)`), `add_reservation`.
- `src/rezerwacje/services.py`: `create_reservation`. Kolejność: REQ-07 (`has_started`), REQ-08, REQ-09, zapis i `commit` w jednej transakcji.
- `src/rezerwacje/api/reservations.py`: `POST /reservations`, kod 201.
- `src/rezerwacje/main.py`: handlery `ReservationInPast` na 422 w formacie listy (`type` `start_in_past`, `loc` `["body", "start"]`), `RoomNotFound` na 404, `ReservationConflict` na 409.
- `tests/test_reservations.py`.

Testy (czas z `FakeClock`: 2027-01-15 08:00 UTC, "ala" ma salę 1 od 09:00 do 10:00):

- `test_req03_valid_reservation_is_created`: 201, treść, wiersz w bazie z `user_id` użytkownika "ala"
- `test_req03_same_user_can_overlap_in_other_room`
- `test_req04_datetime_without_timezone_is_rejected`
- `test_req04_number_instead_of_datetime_is_rejected`
- `test_req04_invalid_datetime_text_is_rejected`: m.in. `"1800000000"`, spacja zamiast `T`, `+0100`
- `test_req04_impossible_datetime_is_rejected`: miesiąc 13, 30 lutego, godzina 24
- `test_req04_req17_missing_field_is_rejected`
- `test_req04_iso_8601_variants_are_accepted`: bez sekund, `-00:00`, `+05:30`
- `test_req05_end_not_after_start_is_rejected`: równe i wcześniejsze, dokładnie jeden błąd
- `test_req05_rules_apply_after_utc_conversion`
- `test_req06_duration_bounds`: 15 min i 4 h dają 201, 14 min i 4 h 1 min dają 422 `invalid_duration`
- `test_req07_start_not_in_future_is_rejected`: start równy i wcześniejszy od bieżącego czasu, kształt listy
- `test_req07_start_1min_after_now_is_accepted`
- `test_req07_schema_errors_are_reported_before_start_in_past`
- `test_req07_is_checked_before_req08`
- `test_req08_unknown_room_returns_404`: także `2**63 - 1`
- `test_req09_touching_reservation_is_accepted`
- `test_req09_overlapping_reservation_is_rejected`: 09:30 do 10:30, 08:30 do 09:30, 09:15 do 09:45, 08:30 do 10:30, 09:00 do 10:00
- `test_req09_overlap_with_ongoing_reservation_is_rejected`: bieżący czas 09:30
- `test_req09_same_user_cannot_overlap_own_reservation`
- `test_req10_concurrent_identical_requests_create_one_reservation`: 10 żądań, jedno 201, dziewięć 409, jeden wiersz w bazie
- `test_req10_concurrent_partial_overlaps_create_one_reservation`: 5 przedziałów z `WYMAGANIA.md`, jedno 201, cztery 409
- `test_req11_datetimes_are_converted_to_utc_with_z_suffix`
- `test_req16_seconds_or_fractions_are_rejected`: sekundy i ułamki w `start` i `end`, także `.0000001`
- `test_req16_zero_seconds_and_fractions_are_accepted`
- `test_req17_invalid_body_is_rejected`: `user_id`, `room_id` jako `"1"`, 0, -1, `2**63`, data `9999-12-31T23:00:00-05:00`
- `test_req17_body_must_be_json_object`
- `test_req01_auth_is_checked_before_body_validation`
- `test_req01_malformed_json_returns_422_before_auth`

Testy REQ-10 używają bazy w pliku w `tmp_path` i `asyncio.gather`.

Decyzja 4 (podjęta w trakcie etapu 5): FastAPI 0.165 waliduje treść przez `validate_python`, więc `AwareDatetime` ze `strict=True` odrzucał każdy tekst. Tryb ścisły dla JSON przyjmował z kolei tekst `"1800000000"` jako znacznik czasu Unix, wbrew REQ-04. Zamiast `strict=True` działa `BeforeValidator` z kształtem RFC 3339.

Wymagania: REQ-01 (kolejność), REQ-03 do REQ-11, REQ-16, REQ-17.
ADR: ADR-001 (sprawdzenie kolizji i zapis w jednej transakcji), ADR-003 (format 422, jawny `commit`).

## Etap 6. Lista i anulowanie rezerwacji

Pliki:

- `src/rezerwacje/schemas.py`: `ReservationList` (`items`, `total`).
- `src/rezerwacje/repository.py`: `list_user_reservations` (sortowanie po `start`, potem `id`), `count_user_reservations`, `get_reservation`, `delete_reservation`.
- `src/rezerwacje/services.py`: `list_reservations`, `cancel_reservation`. Brak lub cudza rezerwacja daje `ReservationNotFound`. Rozpoczęta daje `ReservationAlreadyStarted`. Potem usunięcie i `commit`.
- `src/rezerwacje/api/reservations.py`:
  - `GET /reservations`: `limit` od 1 do 100 (domyślnie 20), `offset` od 0 do `2**63 - 1` (domyślnie 0),
  - `DELETE /reservations/{id}`: `id` od 1 do `2**63 - 1`, kod 204.
- `src/rezerwacje/main.py`: handlery `ReservationNotFound` na 404, `ReservationAlreadyStarted` na 409.
- `tests/test_reservations.py`.

Testy:

- `test_req12_returns_only_own_reservations`
- `test_req12_sorted_by_start_then_id`
- `test_req12_includes_past_ongoing_and_future`
- `test_req12_total_ignores_limit_and_offset`
- `test_req12_default_limit_is_20`
- `test_req12_offset_beyond_total_returns_empty_items`: offset 1 i 5
- `test_req12_user_without_reservations_gets_empty_list`
- `test_req12_limit_and_offset_out_of_range_are_rejected`: `limit` 0 i 101, `offset` -1 i `2**63`
- `test_req11_list_returns_utc_with_z_suffix`
- `test_req13_own_future_reservation_is_deleted`: 204, brak wiersza w bazie
- `test_req14_missing_and_foreign_reservation_give_identical_404`
- `test_req14_is_checked_before_req15`: cudza rozpoczęta rezerwacja daje 404
- `test_req13_req14_concurrent_cancel_gives_204_and_404`
- `test_req15_started_reservation_cannot_be_cancelled`: start równy bieżącemu czasowi, trwająca, zakończona (bieżący czas 10:30)
- `test_req17_invalid_reservation_id_is_rejected`: `abc`, 0, -1, `2**63`
- `test_req01_auth_is_checked_before_query_and_path_validation`: bez tokenu z `limit=0`, `offset=-1`, `id=abc`

Na końcu etapu: tabela wymaganie, plik testu, nazwa testu (`AGENTS.md`, punkt 7).

Wymagania: REQ-01 (kolejność), REQ-11, REQ-12 do REQ-15, REQ-17.
ADR: ADR-001, ADR-003 (równoczesne anulowanie szeregowane przez `BEGIN IMMEDIATE`).

## Pokrycie wymagań

| Wymaganie | Etapy z testami |
|---|---|
| REQ-01 | 4, 5, 6 |
| REQ-02 | 4 |
| REQ-03, REQ-04, REQ-08, REQ-16 | 5 |
| REQ-05, REQ-06, REQ-07, REQ-09 | 2, 5 |
| REQ-10 | 3, 5 |
| REQ-11 | 3, 5, 6 |
| REQ-12, REQ-13, REQ-14 | 6 |
| REQ-15 | 2, 6 |
| REQ-17 | 5, 6 |
| REQ-18 | 3, 4 |

Przypadki z `decyzje1.md`: 3.3 i 3.9 w etapie 5, 3.4 w etapach 2, 5 i 6, 3.5 i 3.7 w etapie 6, 3.6 i 3.8 w etapie 4.

## Decyzje

1. **Dodatkowe pliki testów.** Zgoda na `tests/test_config.py` (etap 1) i `tests/test_db.py` (etap 3).
2. **Nieznane parametry zapytania (REQ-17).** Nieznane parametry zapytania są ignorowane. Nieznane pole sprawdzamy tylko w treści żądania.
3. **Data spoza zakresu UTC (REQ-17).** Odpowiedź 422 z `type` `datetime_out_of_range` i `loc` wskazującym pole, np. `["body", "start"]`.
