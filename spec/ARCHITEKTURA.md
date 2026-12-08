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
│   ├── main.py          # create_app(), app = create_app(), routery, handlery wyjątków, schemat w lifespan
│   ├── config.py        # Settings (pydantic-settings), DATABASE_URL
│   ├── db.py            # silnik, sesje, BEGIN IMMEDIATE (ADR-001)
│   ├── models.py        # modele SQLAlchemy: User, Room, Reservation
│   ├── schemas.py       # modele Pydantic żądań i odpowiedzi
│   ├── domain.py        # czyste funkcje: walidacja przedziału, nachodzenie, wyjątki domenowe
│   ├── clock.py         # Clock (Protocol) i SystemClock
│   ├── auth.py          # HTTPBearer, get_current_user (ADR-002)
│   ├── repository.py    # zapytania do bazy
│   ├── services.py      # przypadki użycia: utwórz, wylistuj, anuluj
│   ├── api/
│   │   ├── rooms.py
│   │   └── reservations.py
│   └── seed.py          # dane startowe i tokeny
└── tests/
    ├── conftest.py      # baza w tmp_path, FakeClock, klient httpx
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
- REQ-04 do REQ-06 sprawdza schemat Pydantic (`AwareDatetime`, `model_validator`). REQ-07 wymaga zegara, więc sprawdza go serwis i zwraca 422.
- Wyjątki domenowe są mapowane na kody HTTP w jednym miejscu: handlery wyjątków w `main.py`. `RoomNotFound` i `ReservationNotFound` dają 404. `ReservationConflict` i `ReservationAlreadyStarted` dają 409. `ReservationInPast` daje 422.
- Sprawdzenie kolizji i zapis rezerwacji odbywają się w jednej transakcji (ADR-001).
- `ASGITransport` nie uruchamia lifespan, więc w testach schemat tworzy fixture w `conftest.py`.
- Tabele: `users` (`id`, `name`, `token_hash` unikalny), `rooms` (`id`, `name`, `capacity`), `reservations` (`id`, `room_id`, `user_id`, `start`, `end`).
- Adres bazy pochodzi ze zmiennej środowiskowej `DATABASE_URL`. Wartość domyślna: `sqlite+aiosqlite:///./rezerwacje.db`. Pliki `*.db` są w `.gitignore`.
- `seed` usuwa i tworzy tabele od nowa. Dodaje sale "Sala A" (8 osób), "Sala B" (12 osób), "Sala C" (4 osoby) oraz użytkowników "ala" i "bartek". Wypisuje ich tokeny na konsolę.

## Uruchomienie

```bash
uv sync
uv run python -m rezerwacje.seed      # czyści bazę, tworzy 3 sale, użytkowników "ala" i "bartek", wypisuje tokeny
uv run uvicorn rezerwacje.main:app --reload
```

Swagger UI: `http://127.0.0.1:8000/docs`, przycisk "Authorize" przyjmuje token z `seed`.
