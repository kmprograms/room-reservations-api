# Architektura (C4)

## Poziom 1: kontekst

```mermaid
flowchart LR
    user["Pracownik<br/>[Osoba]<br/>Rezerwuje sale"]
    api["API rezerwacji sal<br/>[System]<br/>Sale i rezerwacje"]
    user -- "HTTPS, JSON, token Bearer" --> api
```

## Poziom 2: kontenery

```mermaid
flowchart LR
    user["Pracownik<br/>[Osoba]"]
    subgraph system["API rezerwacji sal"]
        app["Aplikacja API<br/>[Python, FastAPI, Uvicorn]"]
        db[("Baza danych<br/>[SQLite, plik]")]
    end
    user -- "HTTPS, JSON" --> app
    app -- "SQLAlchemy async, aiosqlite" --> db
```

## Poziom 3: komponenty aplikacji

```mermaid
flowchart TB
    routers["api/<br/>routery HTTP"] --> services["services.py<br/>przypadki użycia"]
    routers --> auth["auth.py<br/>bieżący użytkownik"]
    services --> domain["domain.py<br/>czyste reguły"]
    services --> repo["repository.py<br/>dostęp do danych"]
    services --> clock["clock.py<br/>bieżący czas"]
    repo --> db["db.py<br/>silnik, sesja, BEGIN IMMEDIATE"]
```

## Struktura katalogów

```text
rezerwacje-api/
├── pyproject.toml
├── src/rezerwacje/
│   ├── main.py          # create_app(settings), app = create_app(), routery, handlery wyjątków, lifespan: schemat i dispose silnika
│   ├── config.py        # Settings (pydantic-settings): DATABASE_URL, limit oczekiwania na blokadę (ADR-003)
│   ├── db.py            # tworzenie silnika i fabryki sesji, BEGIN IMMEDIATE (ADR-001), get_session (ADR-003), bez globalnego silnika
│   ├── models.py        # modele SQLAlchemy: User, Room, Reservation
│   ├── schemas.py       # modele Pydantic żądań i odpowiedzi
│   ├── domain.py        # czyste funkcje: MIN_DURATION, MAX_DURATION, sprawdzenie przedziału, nachodzenie, wyjątki domenowe
│   ├── clock.py         # Clock (Protocol) i SystemClock
│   ├── auth.py          # HTTPBearer, get_current_user (ADR-002, ADR-003)
│   ├── repository.py    # zapytania do bazy
│   ├── services.py      # przypadki użycia: utwórz, wylistuj, anuluj
│   ├── api/
│   │   ├── rooms.py
│   │   └── reservations.py
│   └── seed.py          # dane startowe i tokeny
└── tests/
    ├── conftest.py      # aplikacja z bazą w tmp_path, FakeClock, klient httpx, dispose silnika
    ├── test_config.py   # Settings: wartości domyślne, DATABASE_URL ze środowiska
    ├── test_db.py       # UTC w bazie, BEGIN IMMEDIATE, limit blokady, klucze obce, CHECK, seed
    ├── test_domain.py
    ├── test_auth.py
    ├── test_rooms.py
    └── test_reservations.py
```

## Zasady

- Całość działa asynchronicznie: endpointy `async def`, `AsyncSession`, aiosqlite.
- Routery nie zawierają logiki biznesowej. Wywołują funkcje z `services.py`.
- `domain.py` nie importuje FastAPI ani SQLAlchemy.
- Bieżący czas pochodzi wyłącznie z `Clock`, wstrzykiwanego jako zależność FastAPI. Testy podmieniają go na `FakeClock` przez `app.dependency_overrides`.
- REQ-04 do REQ-06, REQ-16 i REQ-17 sprawdza schemat Pydantic. Pola `start` i `end` to `AwareDatetime` z walidatorem `BeforeValidator`. Walidator przyjmuje tylko tekst w kształcie RFC 3339, czyli profilu ISO 8601: `YYYY-MM-DDTHH:MM[:SS[.ułamek]]` oraz `Z` lub `±HH:MM`. Nie używamy `strict=True`, bo FastAPI waliduje treść przez `validate_python` i tryb ścisły odrzuciłby każdy tekst. Schemat żądania ma `extra="forbid"`. `room_id` jest liczbą całkowitą w trybie ścisłym. REQ-07 wymaga zegara, więc sprawdza go serwis i zwraca 422.
- Regułę 15 min i 4 h (REQ-05, REQ-06) zawiera `domain.py`: stałe `MIN_DURATION`, `MAX_DURATION` i czysta funkcja sprawdzająca przedział. Funkcja zgłasza `InvalidInterval` z kodem błędu `end_not_after_start` lub `invalid_duration`. `model_validator` w `schemas.py` wywołuje tę funkcję i zamienia wyjątek na `PydanticCustomError`. FastAPI zwraca wtedy 422 w formacie listy (ADR-003).
- Wyjątki domenowe są mapowane na kody HTTP w jednym miejscu: handlery wyjątków w `main.py`. `RoomNotFound` i `ReservationNotFound` dają 404. `ReservationConflict` i `ReservationAlreadyStarted` dają 409. `ReservationInPast` daje 422 w formacie listy z jednym elementem o `type` równym `start_in_past` (ADR-003). `OperationalError` z komunikatem "database is locked" daje 503 z nagłówkiem `Retry-After: 1` (REQ-18, ADR-003).
- Jedno żądanie, jedna sesja, jedna transakcja (ADR-003). `get_current_user` i endpoint dostają tę samą `AsyncSession` z `get_session`. Serwis zatwierdza transakcję jawnie przed zwróceniem wyniku.
- Sprawdzenie kolizji i zapis rezerwacji odbywają się w jednej transakcji (ADR-001).
- `create_app(settings: Settings | None = None)` tworzy silnik i fabrykę sesji i przechowuje je w `app.state`. `db.py` nie ma globalnego silnika. Lifespan zamyka silnik (`dispose`). Testy tworzą aplikację z bazą w `tmp_path`.
- `ASGITransport` nie uruchamia lifespan, więc w testach schemat tworzy, a silnik zamyka (`dispose`) fixture w `conftest.py`.
- Tabele: `users` (`id`, `name`, `token_hash` unikalny), `rooms` (`id`, `name`, `capacity`), `reservations` (`id`, `room_id`, `user_id`, `start`, `end`).
  - Klucze obce: `reservations.room_id` do `rooms.id` oraz `reservations.user_id` do `users.id`.
  - `PRAGMA foreign_keys=ON` w zdarzeniu `connect`, obok ustawień z ADR-001.
  - Indeksy: `(room_id, start)` dla sprawdzania kolizji, `(user_id, start)` dla listy rezerwacji.
  - `CHECK (end > start)` jako dodatkowe zabezpieczenie na poziomie bazy.
- Adres bazy pochodzi ze zmiennej środowiskowej `DATABASE_URL`. Wartość domyślna: `sqlite+aiosqlite:///./rezerwacje.db`. Pliki `*.db` i `*.db-journal` są w `.gitignore`.
- `seed` usuwa i tworzy tabele od nowa. Dodaje sale "Sala A" (8 osób), "Sala B" (12 osób), "Sala C" (4 osoby) oraz użytkowników "ala" i "bartek". Wypisuje ich tokeny na konsolę.

## Uruchomienie

```bash
uv sync
uv run python -m rezerwacje.seed      # czyści bazę, tworzy 3 sale, użytkowników "ala" i "bartek", wypisuje tokeny
uv run uvicorn rezerwacje.main:app --reload
```

Swagger UI: `http://127.0.0.1:8000/docs`, przycisk "Authorize" przyjmuje token z `seed`.

Pakiet nie ma skryptu konsolowego (`[project.scripts]`) ani funkcji `main` w `src/rezerwacje/__init__.py`. Aplikację uruchamia `uvicorn`, a dane startowe `uv run python -m rezerwacje.seed`.

TLS zapewnia reverse proxy przed aplikacją. Jego konfiguracja jest poza zakresem projektu. Lokalnie API działa po HTTP wyłącznie na `127.0.0.1`.
