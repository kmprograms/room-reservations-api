<!-- Przelacznik jezyka -->
**Polski** · [English](README.en.md)

---

> ### 🎥 Nagranie na YouTube
> Do tego repozytorium powstało nagranie wideo. Pokazuję w nim krok po kroku, jak napisać specyfikację, a potem zlecić agentowi AI zbudowanie działającego API.
> Jeśli wolisz obejrzeć zamiast czytać, zacznij od filmu, a README traktuj jako materiał uzupełniający.
>
> 👉 **[Obejrzyj nagranie na YouTube](https://youtu.be/ADjsremtiTI)**

---

# room-reservations-api

Małe API HTTP w FastAPI, w którym pracownicy rezerwują sale konferencyjne bez podwójnych rezerwacji.

Projekt pokazuje programowanie sterowane specyfikacją (Spec Driven Development) z agentem AI. Najpierw powstaje specyfikacja w katalogu `spec/`: PRD, wymagania w notacji EARS, architektura C4 i decyzje ADR. Agent przegląda ją i wskazuje niejasności, sprzeczności i brakujące przypadki brzegowe. Potem przygotowuje plan i wdraża go w sześciu etapach. Po każdym etapie uruchamia testy, linter i type checker, a commit robię sam po przeglądzie zmian. Całą drogę od pustego katalogu do działającego API da się odtworzyć z plików w repozytorium.

## Spis treści

- [Co pokazuje ten projekt](#co-pokazuje-ten-projekt)
- [Sposób pracy ze specyfikacją](#sposób-pracy-ze-specyfikacją)
- [Architektura](#architektura)
- [Struktura katalogów](#struktura-katalogów)
- [Stos technologiczny](#stos-technologiczny)
- [Wymagania](#wymagania)
- [Instalacja](#instalacja)
- [Konfiguracja](#konfiguracja)
- [Uruchomienie](#uruchomienie)
- [Endpointy](#endpointy)
- [Reguły rezerwacji](#reguły-rezerwacji)
- [Komunikaty błędów](#komunikaty-błędów)
- [Współbieżność i blokada bazy](#współbieżność-i-blokada-bazy)
- [Testy i jakość kodu](#testy-i-jakość-kodu)
- [Znane rozbieżności i dalsza praca](#znane-rozbieżności-i-dalsza-praca)

## Co pokazuje ten projekt

- **Specyfikacja jako źródło prawdy.** Agent implementuje to, co opisuje `spec/`. Gdy specyfikacja jest niejasna albo sprzeczna, zatrzymuje się i pyta.
- **Wymagania w notacji EARS.** Każde wymaganie ma identyfikator od `REQ-01` do `REQ-18`. Nazwa testu zawiera ten identyfikator, np. `test_req09_overlapping_reservation_is_rejected`.
- **Scenariusze BDD w Gherkinie.** Opisują przykłady działania. Testy są w pytest, bez pytest-bdd.
- **Decyzje w ADR.** Każdy plik ADR zapisuje jedną decyzję, jej powód oraz plusy i minusy.
- **`AGENTS.md` jako instrukcja dla agenta.** Opisuje sposób pracy, narzędzia i definicję ukończenia. `CLAUDE.md` zawiera tylko odwołanie `@AGENTS.md`.
- **Brak podwójnych rezerwacji bez dodatkowej infrastruktury.** SQLite z `BEGIN IMMEDIATE` szereguje transakcje, więc równoległe żądania nie zapiszą nachodzących rezerwacji.
- **Jedno żądanie, jedna sesja, jedna transakcja.** Uwierzytelnienie i serwis pracują na tej samej `AsyncSession`. Serwis zatwierdza transakcję jawnie, zanim endpoint zwróci odpowiedź.
- **Czysta domena i wstrzykiwany zegar.** `domain.py` nie importuje FastAPI ani SQLAlchemy. Bieżący czas pochodzi z `Clock`, a testy podmieniają go na `FakeClock`.
- **Spójny format błędów.** Każdy kod 422 ma postać listy jak w FastAPI. Kody 401, 404, 409 i 503 mają postać `{"detail": "tekst"}`.

## Sposób pracy ze specyfikacją

| Krok | Co się dzieje | Wynik |
| --- | --- | --- |
| 1 | Szkielet projektu: `uv init --package --name rezerwacje` | `pyproject.toml`, `src/rezerwacje/` |
| 2 | Specyfikacja i instrukcje dla agenta | `spec/PRD.md`, `spec/WYMAGANIA.md`, `spec/ARCHITEKTURA.md`, `spec/adr/`, `AGENTS.md`, `CLAUDE.md` |
| 3 | Agent przegląda specyfikację i nie pisze kodu | `odpowiedz1.md` |
| 4 | Podejmuję decyzje, agent wprowadza je do `spec/` | `decyzje1.md`, specyfikacja v2, `ADR-003` |
| 5 | Agent przygotowuje plan, odpowiadam na jego pytania | `plan.md`, specyfikacja v3 |
| 6 | Sześć etapów implementacji, każdy osobnym promptem i osobnym commitem | kod w `src/`, testy w `tests/` |
| 7 | Przegląd końcowy: porównanie kodu ze specyfikacją | `podsumowanie.md` |

Etapy implementacji z `plan.md`:

1. Konfiguracja projektu.
2. Domena i zegar.
3. Baza danych i dane startowe.
4. Uwierzytelnianie i lista sal.
5. Tworzenie rezerwacji.
6. Lista i anulowanie rezerwacji.

Wszystkie prompty, które wysłałem agentowi, są w `prompty.txt`. W nagraniu pracowałem z Claude Code. Plik `prompty.txt` trzymam w repozytorium tylko po to, żeby dało się odtworzyć przebieg pracy. W zwykłym projekcie nie musi tam trafiać.

## Architektura

Diagram komponentów aplikacji z `spec/ARCHITEKTURA.md`:

```mermaid
flowchart TB
    routers["api/<br/>routery HTTP"] --> services["services.py<br/>przypadki użycia"]
    routers --> auth["auth.py<br/>bieżący użytkownik"]
    services --> domain["domain.py<br/>czyste reguły"]
    services --> repo["repository.py<br/>dostęp do danych"]
    services --> clock["clock.py<br/>bieżący czas"]
    repo --> db["db.py<br/>silnik, sesja, BEGIN IMMEDIATE"]
```

| Moduł | Odpowiedzialność |
| --- | --- |
| `api/` | Routery HTTP. Nie zawierają logiki biznesowej, wywołują `services`. Uwierzytelnienie jest zależnością routera. |
| `auth.py` | `hash_token` (SHA-256) i zależność `get_current_user` oparta na `HTTPBearer(auto_error=False)`. |
| `services.py` | Przypadki użycia: lista sal, utworzenie, lista i anulowanie rezerwacji. Każda funkcja zatwierdza transakcję jawnie. |
| `domain.py` | `MIN_DURATION`, `MAX_DURATION`, `validate_interval`, `overlaps`, `has_started` i wyjątki domenowe. |
| `repository.py` | Zapytania do bazy. Nie zatwierdzają transakcji. |
| `db.py` | Silnik z `BEGIN IMMEDIATE`, fabryka sesji, `create_schema`, `get_session`. Bez globalnego silnika. |
| `clock.py` | `Clock` (Protocol), `SystemClock` i zależność `get_clock`. |
| `models.py` | Modele SQLAlchemy `User`, `Room`, `Reservation` i typ kolumny `UTCDateTime`. |
| `schemas.py` | Modele Pydantic żądań i odpowiedzi z walidacją dat. |
| `config.py` | `Settings` z `pydantic-settings`. |
| `seed.py` | Dane startowe i tokeny użytkowników. |
| `main.py` | `create_app(settings)`, routery, handlery wyjątków i lifespan. |

Wyjątki domenowe zamieniają się na kody HTTP w jednym miejscu: w handlerach w `main.py`. `create_app` tworzy silnik i fabrykę sesji i przechowuje je w `app.state`, więc testy budują aplikację z własną bazą.

## Struktura katalogów

```
rezerwacje-api/
├── AGENTS.md                        # zasady pracy agenta i definicja ukończenia
├── CLAUDE.md                        # odwołanie @AGENTS.md
├── odpowiedz1.md                    # przegląd specyfikacji przygotowany przez agenta
├── decyzje1.md                      # decyzje po przeglądzie specyfikacji
├── plan.md                          # plan implementacji w 6 etapach
├── podsumowanie.md                  # końcowe porównanie kodu ze specyfikacją
├── prompty.txt                      # prompty z kolejnych etapów
├── pyproject.toml
├── spec/
│   ├── PRD.md                       # cel, zakres, endpointy, model danych, komunikaty błędów
│   ├── WYMAGANIA.md                 # REQ-01 do REQ-18 (EARS) i scenariusze BDD
│   ├── ARCHITEKTURA.md              # diagramy C4, zasady, tabele, uruchomienie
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
    ├── conftest.py                  # aplikacja z bazą w tmp_path, FakeClock, klienci httpx
    ├── test_config.py
    ├── test_db.py
    ├── test_domain.py
    ├── test_auth.py
    ├── test_rooms.py
    └── test_reservations.py
```

## Stos technologiczny

| Zależność | Wersja w `pyproject.toml` | Rola |
| --- | --- | --- |
| `fastapi` | `>=0.165.2` | Framework HTTP |
| `uvicorn[standard]` | `>=0.56.0` | Serwer ASGI |
| `sqlalchemy[asyncio]` | `>=2.1.10` | ORM w trybie async |
| `aiosqlite` | `>=0.22.1` | Asynchroniczny sterownik SQLite |
| `pydantic-settings` | `>=2.16.4` | Konfiguracja ze zmiennych środowiskowych |

Zależności deweloperskie: `httpx`, `pytest`, `pytest-asyncio`, `ruff` i `ty`.

## Wymagania

- Python **3.14** lub nowszy
- [uv](https://docs.astral.sh/uv/) do zarządzania zależnościami
- Git

## Instalacja

```bash
git clone https://github.com/kmprograms/room-reservations-api
cd rezerwacje-api
uv sync
```

## Konfiguracja

`Settings` w `src/rezerwacje/config.py` czyta dwie zmienne środowiskowe:

| Zmienna | Typ | Domyślnie | Opis |
| --- | --- | --- | --- |
| `DATABASE_URL` | `str` | `sqlite+aiosqlite:///./rezerwacje.db` | Adres bazy danych dla SQLAlchemy w trybie async. |
| `DB_LOCK_TIMEOUT` | `float` | `5.0` | Limit oczekiwania na blokadę bazy w sekundach (ADR-001, ADR-003, REQ-18). |

Pliki `*.db` i `*.db-journal` są w `.gitignore`.

## Uruchomienie

```bash
uv run python -m rezerwacje.seed
uv run uvicorn rezerwacje.main:app --reload
```

Pierwsze polecenie usuwa tabele i tworzy je od nowa. Dodaje sale "Sala A" (8 osób), "Sala B" (12 osób) i "Sala C" (4 osoby) oraz użytkowników "ala" i "bartek". Tokeny wypisuje jeden raz na konsolę w takiej postaci:

```
User tokens (the database stores only their SHA-256 hashes):
ala: <token>
bartek: <token>
```

Baza przechowuje wyłącznie skróty SHA-256 tokenów. Każde uruchomienie `seed` tworzy nowe tokeny i kasuje rezerwacje.

Drugie polecenie uruchamia API. Swagger UI jest pod adresem `http://127.0.0.1:8000/docs`. Przycisk "Authorize" przyjmuje token z `seed`. Dokumentacja (`/docs`, `/redoc`, `/openapi.json`) jest publiczna, a pozostałe endpointy wymagają tokenu.

Pakiet nie ma skryptu konsolowego (`[project.scripts]`). Aplikację uruchamia `uvicorn`. Lokalnie API działa po HTTP na `127.0.0.1`. TLS ma zapewnić reverse proxy, a jego konfiguracja jest poza zakresem projektu.

## Endpointy

| Metoda | Ścieżka | Opis | Wymagania |
| --- | --- | --- | --- |
| GET | `/rooms` | Lista sal | REQ-02 |
| POST | `/reservations` | Nowa rezerwacja | REQ-03 do REQ-11, REQ-16 |
| GET | `/reservations` | Moje rezerwacje | REQ-11, REQ-12 |
| DELETE | `/reservations/{id}` | Anulowanie rezerwacji | REQ-13 do REQ-15 |

Każde żądanie wymaga nagłówka `Authorization: Bearer <token>` (REQ-01).

Nowa rezerwacja (żądanie):

```json
{"room_id": 1, "start": "2027-01-15T10:00:00+01:00", "end": "2027-01-15T11:30:00+01:00"}
```

Rezerwacja (odpowiedź na powyższe żądanie, czas w UTC):

```json
{"id": 10, "room_id": 1, "start": "2027-01-15T09:00:00Z", "end": "2027-01-15T10:30:00Z"}
```

Lista rezerwacji (odpowiedź):

```json
{"items": [{"id": 10, "room_id": 1, "start": "2027-01-15T09:00:00Z", "end": "2027-01-15T10:30:00Z"}], "total": 1}
```

`GET /reservations` przyjmuje `limit` od 1 do 100 (domyślnie 20) i `offset` od 0 do `2**63 - 1` (domyślnie 0). Lista obejmuje rezerwacje minione, trwające i przyszłe. Jest posortowana po `start`, a przy równym `start` po `id`. `total` to liczba wszystkich rezerwacji użytkownika.

## Reguły rezerwacji

- `start` i `end` to tekst ISO 8601 ze strefą czasową, np. `2027-01-15T10:00:00+01:00` albo `2027-01-15T09:00Z`.
- Daty muszą mieć pełne minuty. Niezerowe sekundy lub ułamki sekund dają 422 (REQ-16).
- `end` musi być późniejszy niż `start`. Rezerwacja trwa od 15 minut do 4 godzin, obie granice są dozwolone.
- `start` musi być późniejszy niż bieżący czas.
- Rezerwacje tej samej sali nie mogą na siebie nachodzić. Rezerwacje stykające się (koniec jednej równa się początkowi drugiej) są dozwolone.
- Użytkownik widzi i anuluje wyłącznie swoje rezerwacje. Anulować można tylko rezerwację, która jeszcze się nie rozpoczęła.
- Daty trafiają do bazy w UTC, a odpowiedź zwraca je z sufiksem `Z`, bez ułamków sekund.

Kolejność sprawdzeń przy tworzeniu rezerwacji: REQ-01, walidacja schematu (REQ-04 do REQ-06, REQ-16, REQ-17), REQ-07, REQ-08, REQ-09. Jedyny wyjątek to treść, która nie jest poprawnym JSON. Daje 422 jeszcze przed sprawdzeniem tokenu.

## Komunikaty błędów

| Sytuacja | Kod | Treść |
|---|---|---|
| Brak tokenu lub nieznany token (REQ-01) | 401 | `{"detail": "Not authenticated"}` |
| Sala nie istnieje (REQ-08) | 404 | `{"detail": "Room not found"}` |
| Rezerwacja nie istnieje lub jest cudza (REQ-14) | 404 | `{"detail": "Reservation not found"}` |
| Kolizja (REQ-09, REQ-10) | 409 | `{"detail": "Room is already reserved for this time"}` |
| Rezerwacja już się rozpoczęła (REQ-15) | 409 | `{"detail": "Reservation has already started"}` |
| `end` nie jest późniejszy niż `start` (REQ-05) | 422 | lista, `type`: `end_not_after_start` |
| Czas trwania poza 15 min do 4 h (REQ-06) | 422 | lista, `type`: `invalid_duration` |
| `start` nie jest w przyszłości (REQ-07) | 422 | lista, `type`: `start_in_past` |
| Niepełna minuta (REQ-16) | 422 | lista, `type`: `not_full_minute` |
| Data, której nie da się przeliczyć na UTC (REQ-17) | 422 | lista, `type`: `datetime_out_of_range`, `loc` wskazuje pole |
| Baza zajęta dłużej niż 5 s (REQ-18) | 503 | `{"detail": "Database is busy, retry later"}` |

Przykład błędu 422:

```json
{"detail": [{"type": "start_in_past", "loc": ["body", "start"], "msg": "Start must be in the future"}]}
```

Brak rezerwacji i cudza rezerwacja dają identyczną odpowiedź 404, żeby nie ujawniać istnienia cudzych rezerwacji. Odpowiedź 401 ma nagłówek `WWW-Authenticate: Bearer`, a odpowiedź 503 nagłówek `Retry-After: 1`.

## Współbieżność i blokada bazy

Zwykłe "najpierw SELECT, potem INSERT" ma wyścig. Dwa żądania mogą jednocześnie zobaczyć wolny termin i oba zapisać rezerwację. ADR-001 rozwiązuje to w SQLite: każda transakcja zaczyna się od `BEGIN IMMEDIATE`, więc zapisywać może tylko jedno połączenie naraz. Sprawdzenie kolizji i zapis są w tej samej transakcji, więc drugie żądanie czeka i widzi już zapisaną rezerwację.

Silnik w `src/rezerwacje/db.py`:

```python
engine = create_async_engine(
    settings.database_url,
    connect_args={"timeout": settings.db_lock_timeout},
)
event.listen(engine.sync_engine, "connect", _on_connect)
event.listen(engine.sync_engine, "begin", _on_begin)
```

`_on_connect` ustawia `isolation_level = None` i `PRAGMA foreign_keys=ON`. `_on_begin` wysyła `BEGIN IMMEDIATE`. Gdy oczekiwanie na blokadę przekroczy `DB_LOCK_TIMEOUT`, handler w `main.py` zamienia `OperationalError` z komunikatem "database is locked" na 503. Inne błędy `OperationalError` dają 500.

Ceną są szeregowane transakcje, także te tylko do odczytu. ADR-001 uznaje to za akceptowalne przy tej skali. Przy dużym ruchu wskazuje przejście na PostgreSQL z ograniczeniem `EXCLUDE USING gist`.

## Testy i jakość kodu

Definicja ukończenia z `AGENTS.md`. Wszystkie polecenia muszą kończyć się bez błędów:

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run ty check
```

- Testy używają `pytest-asyncio` z `asyncio_mode = "auto"` i klienta `httpx.AsyncClient` z `ASGITransport`.
- Każdy test ma bazę w pliku w `tmp_path`, a nie w `:memory:`, bo każde połączenie do `:memory:` widzi osobną bazę.
- Czas w testach ustawia `FakeClock` przez `app.dependency_overrides`.
- Testy REQ-10 wysyłają równoległe żądania przez `asyncio.gather` i sprawdzają, że powstała dokładnie jedna rezerwacja.
- Ruff włącza reguły `E`, `F`, `I`, `B`, `UP`, `ANN`, `ASYNC`, `S`. W `tests/**` wyłączone są `S101`, `S105` i `S106`, bo tokeny w testach są sztuczne.
- Type checker to `ty`.

| Plik testu | Zakres |
| --- | --- |
| `tests/test_config.py` | Wartości domyślne `Settings` i odczyt ze środowiska |
| `tests/test_db.py` | UTC w bazie, `BEGIN IMMEDIATE`, limit blokady, klucze obce, `CHECK`, indeksy, `seed` |
| `tests/test_domain.py` | Reguły przedziału, nachodzenia i rozpoczęcia rezerwacji |
| `tests/test_auth.py` | REQ-01 i publiczna dokumentacja API |
| `tests/test_rooms.py` | REQ-02 i REQ-18 |
| `tests/test_reservations.py` | Tworzenie, lista i anulowanie rezerwacji, walidacja danych wejściowych |

W chwili przeglądu końcowego (`podsumowanie.md`) `pytest` dawał 233 passed, a `ruff check`, `ruff format --check` i `ty check` nie zgłaszały uwag.

## Znane rozbieżności i dalsza praca

Przegląd końcowy w `podsumowanie.md` potwierdza, że wszystkie wymagania od REQ-01 do REQ-18 mają implementację i testy. Znalazł też rozbieżności, których w nagraniu już nie poprawiałem:

1. **Pula połączeń a REQ-18.** Silnik używa domyślnej puli. Przy wielu równoległych żądaniach 503 może przyjść później niż po 5 s, a przy dłuższym przeciążeniu `TimeoutError` puli daje 500. Wynika to z analizy kodu, nie z testu obciążeniowego.
2. **Nietypowy zapis liczby w ścieżce i zapytaniu.** Np. `limit=1.0` daje 200, a `DELETE /reservations/1_0` anuluje rezerwację o id 10. W treści żądania ta sama wartość daje 422.
3. **Kolejność REQ-01 i REQ-18.** Przy zablokowanej bazie nieznany token daje 503, a nie 401, bo sprawdzenie tokenu wymaga odczytu bazy.
4. **Walidator dat.** Wyrażenie regularne ma strefę opcjonalną, a datę bez strefy odrzuca dopiero `AwareDatetime`. Klient i tak dostaje 422.
5. **Reguła nachodzenia w dwóch miejscach.** Działa zapytanie SQL w `repository.py`, a `domain.overlaps` sprawdzają tylko testy domeny.
6. **Kształt błędu `start_in_past`.** Nie ma pól `input` i `ctx`, które mają domyślne błędy FastAPI.

Punkty 1, 2, 3 i 6 wymagają decyzji w specyfikacji. Punkty 4 i 5 da się poprawić w samym kodzie. Każda poprawka to kolejny obieg tej samej pętli: zmiana specyfikacji, commit, nowy plan, etapy i przegląd.

Dodatkowe ćwiczenie z nagrania: zmień odpowiedź `GET /rooms` ze zwykłej tablicy na obiekt z kluczem `rooms`, którego wartością jest lista sal. Zacznij od specyfikacji, a nie od kodu.