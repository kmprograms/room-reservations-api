# Decyzje po przeglądzie specyfikacji

Odpowiedź na `odpowiedz1.md`. Numeracja punktów jest taka sama jak w przeglądzie. Poniższe decyzje są wiążące i mają trafić do `spec/` jako wersja 2.

## 1. Niejasności

**1.1 Kształt `GET /rooms` (REQ-02).** Odpowiedź to zwykła tablica JSON bez stronicowania, np. `[{"id": 1, "name": "Sala A", "capacity": 8}]`. Pusta baza daje 200 i `[]`.

**1.2 Lista rezerwacji (REQ-12).**
- Lista obejmuje wszystkie rezerwacje użytkownika: minione, trwające i przyszłe.
- `total` to liczba wszystkich rezerwacji użytkownika, niezależnie od `limit` i `offset`.
- Sortowanie: `start` rosnąco, a przy równym `start` `id` rosnąco.

**1.3 Dokładność czasu.** Przyjmujemy tylko pełne minuty. Niezerowe sekundy lub ułamki sekund dają 422 (nowe REQ-16). Odpowiedź ma zawsze format `2027-01-15T09:00:00Z`. Granice czasu trwania testujemy na 15 min i 4 h (dozwolone) oraz na 14 min i 4 h 1 min (odrzucone).

**1.4 Liczba zamiast daty.** Odrzucamy ją z kodem 422. Pola `start` i `end` działają w trybie ścisłym (`strict=True`). Nowe brzmienie REQ-04: "Jeżeli `start` lub `end` nie jest tekstem w formacie ISO 8601 ze strefą czasową, to system musi odpowiedzieć 422."

**1.5 Poprawne dane w `POST /reservations`.** Wszystkie poniższe przypadki obejmuje nowe REQ-17:
- nieznane pola, np. `user_id`, dają 422 (`extra="forbid"`),
- `room_id` jako tekst `"1"` daje 422 (tryb ścisły, spójny z 1.4),
- `room_id` równe 0 lub ujemne daje 422, bo takie id nie może istnieć.

**1.6 Niepoprawne `id` w `DELETE /reservations/{id}`.** `abc`, 0 i liczby ujemne dają 422 (REQ-17). REQ-14 dotyczy wyłącznie poprawnego id, którego nie ma albo które należy do innego użytkownika.

**1.7 Kolejność sprawdzeń dla GET i DELETE.** REQ-01 jest zawsze pierwsze. Brak tokenu daje 401 także przy złym `limit`, `offset` lub `id`. Kolejność: REQ-01, REQ-17, a potem REQ-12 albo REQ-14 i REQ-15. Ma to potwierdzić test.

**1.8 Sesja i transakcja.** Obowiązuje zasada: jedno żądanie, jedna sesja, jedna transakcja.
- Zależność `get_session` tworzy jedną `AsyncSession` na żądanie. `get_current_user` i endpoint dostają tę samą instancję.
- Odczyt użytkownika i praca serwisu odbywają się w jednej transakcji, która zaczyna się od `BEGIN IMMEDIATE` (ADR-001).
- Serwis zatwierdza transakcję jawnie (`await session.commit()`) przed zwróceniem wyniku. Kod po `yield` w `get_session` tylko zamyka sesję i wycofuje niezatwierdzone zmiany.
- Nie zatwierdzamy transakcji w kodzie po `yield`. Moment jego wykonania względem wysłania odpowiedzi zmieniał się między wersjami FastAPI. Klient mógłby dostać 201 przed zapisem.

Decyzję zapisać w nowym ADR-003.

**1.9 Przekroczenie limitu blokady.** Oczekiwanie dłuższe niż 5 s daje 503 z nagłówkiem `Retry-After: 1` (nowe REQ-18). Handler w `main.py` mapuje `OperationalError` z komunikatem "database is locked" na 503. Limit 5 s trafia do `Settings`, żeby test mógł go skrócić. Decyzję zapisać w ADR-003.

**1.10 Treść `detail`.** Komunikaty są po angielsku, spójnie z komunikatami Pydantic i FastAPI. Przy `end < start` zwracamy tylko błąd REQ-05, bo sprawdzamy go przed REQ-06. Przy REQ-14 brak rezerwacji i cudza rezerwacja dają identyczny kod i tekst.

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
| Baza zajęta dłużej niż 5 s (REQ-18) | 503 | `{"detail": "Database is busy, retry later"}` |

Tabelę zapisać w `PRD.md` jako nową sekcję "Komunikaty błędów".

**1.11 Baza w testach.** `create_app(settings: Settings | None = None)`. Silnik i fabryka sesji powstają w `create_app` i są przechowywane w `app.state`. Testy tworzą aplikację z bazą w `tmp_path`. Lifespan zamyka silnik (`dispose`), a w testach robi to fixture. Bez globalnego silnika w `db.py`.

**1.12 Skrypt w `pyproject.toml`.** Usuwamy sekcję `[project.scripts]` i funkcję `main` z `src/rezerwacje/__init__.py`. Aplikację uruchamia `uvicorn`, a seed `uv run python -m rezerwacje.seed`. Zmiana należy do etapu 0.

**1.13 Reguły S105 i S106 w testach.** Dodajemy S105 i S106 do `per-file-ignores` dla `tests/**`. Tokeny w testach są sztuczne. Zgadzam się na tę zmianę w `AGENTS.md`.

## 2. Sprzeczności

**2.1 Format błędów.** Każdy 422 ma postać listy jak w FastAPI. Handler `ReservationInPast` zwraca jeden element listy, np. `{"type": "start_in_past", "loc": ["body", "start"], "msg": "Start must be in the future"}`. Kody 401, 404, 409 i 503 mają postać `{"detail": "tekst"}`. Testy sprawdzają pole `type`, a nie treść `msg`. Zapisać w `PRD.md` i ADR-003.

**2.2 Uszkodzony JSON bez tokenu.** Przyjmujemy wyjątek: treść, która nie jest poprawnym JSON, daje 422 przed sprawdzeniem REQ-01. Nie dodajemy middleware. Walidacja pól (REQ-04 do REQ-06) działa po uwierzytelnieniu, więc wyjątek dotyczy tylko składni JSON.

**2.3 Dokumentacja API.** `/docs`, `/redoc` i `/openapi.json` zostają publiczne. Nie zwracają danych użytkowników. Wyjątek dopisać w `PRD.md` pod tabelą endpointów.

**2.4 Reguła 15 min i 4 h.**
- `domain.py` zawiera stałe `MIN_DURATION`, `MAX_DURATION` i czystą funkcję sprawdzającą przedział.
- Funkcja zgłasza `InvalidInterval` z kodem błędu `end_not_after_start` lub `invalid_duration`.
- `model_validator` w `schemas.py` wywołuje tę funkcję i zamienia wyjątek na `PydanticCustomError`. FastAPI zwraca wtedy 422 w formacie z 2.1.

Zapisać w `ARCHITEKTURA.md` (opis `domain.py` i sekcja "Zasady").

**2.5 TLS.** TLS zapewnia reverse proxy przed aplikacją. Jego konfiguracja jest poza zakresem projektu. Lokalnie API działa po HTTP wyłącznie na `127.0.0.1`. Zapisać w `ARCHITEKTURA.md`, sekcja "Uruchomienie".

**2.6 Pliki bazy w `.gitignore`.** Dopisać `*.db` i `*.db-journal` w etapie 0.

**2.7 Powiązania z wymaganiami.**
- ADR-002, sekcja "Kontekst": "REQ-12 do REQ-14" zamienić na "REQ-03 oraz REQ-12 do REQ-15".
- `PRD.md`, tabela endpointów: przy `GET /reservations` wpisać "REQ-11, REQ-12".

## 3. Przypadki brzegowe

**3.1 Zakres liczb całkowitych.** `room_id` i `id` w ścieżce od 1 do `2**63 - 1`. `offset` od 0 do `2**63 - 1`. Wartość poza zakresem daje 422 (REQ-17 i REQ-12).

**3.2 Daty skrajne.** Data, której nie da się przeliczyć na UTC, np. `9999-12-31T23:00:00-05:00`, daje 422 (REQ-17). Górnej granicy rezerwacji w przód nie dodajemy.

**3.3 do 3.9.** Każdy wiersz tabeli trzeba dopisać jako scenariusz BDD w `WYMAGANIA.md` i pokryć testem.

| Pkt | Przypadek | Wynik |
|---|---|---|
| 3.3 | Ten sam użytkownik, nachodzące rezerwacje w różnych salach | 201 |
| 3.3 | Nowa rezerwacja nachodzi na rezerwację, która trwa | 409 |
| 3.4 | Nachodzenie częściowe z obu stron i przedział zawarty w innym | 409 |
| 3.4 | Dwa równoczesne DELETE tej samej rezerwacji | jedno 204, drugie 404 |
| 3.5 | `offset` większy lub równy `total`, użytkownik bez rezerwacji | 200, `"items": []`, `total` bez zmian |
| 3.6 | Brak sal w bazie | 200, `[]` |
| 3.7 | DELETE rezerwacji już zakończonej | 409 |
| 3.8 | Nagłówek `Basic ...`, samo `Bearer`, pusty token, nadmiarowe spacje | 401 |
| 3.8 | Schemat `bearer` małymi literami | akceptowany (RFC 9110: nazwa schematu nie zależy od wielkości liter) |
| 3.9 | `start` i `end` w różnych strefach (`+01:00` i `Z`) | przeliczenie na UTC, potem zwykłe reguły |
| 3.9 | Granice czasu trwania | 15 min i 4 h: 201. 14 min i 4 h 1 min: 422 |

**3.10 Tabele.**
- Klucze obce: `reservations.room_id` do `rooms.id` oraz `reservations.user_id` do `users.id`.
- `PRAGMA foreign_keys=ON` w zdarzeniu `connect`, obok ustawień z ADR-001.
- Indeksy: `(room_id, start)` dla sprawdzania kolizji, `(user_id, start)` dla listy rezerwacji.
- `CHECK (end > start)` jako dodatkowe zabezpieczenie na poziomie bazy.

Zapisać w `ARCHITEKTURA.md`, punkt "Tabele".

## Nowe wymagania

| ID | Treść | Punkty |
|---|---|---|
| REQ-16 | Jeżeli `start` lub `end` zawiera niezerowe sekundy lub ułamki sekund, to system musi odpowiedzieć 422. | 1.3 |
| REQ-17 | Jeżeli treść żądania, parametr ścieżki lub parametr zapytania zawiera nieznane pole, wartość złego typu, liczbę spoza zakresu albo datę, której nie da się przeliczyć na UTC, to system musi odpowiedzieć 422. | 1.5, 1.6, 3.1, 3.2 |
| REQ-18 | Jeżeli oczekiwanie na blokadę bazy przekroczy 5 s, to system musi odpowiedzieć 503 z nagłówkiem `Retry-After: 1`. | 1.9 |

Nowa kolejność sprawdzeń przy tworzeniu rezerwacji: REQ-01, walidacja schematu (REQ-04 do REQ-06, REQ-16, REQ-17), REQ-07, REQ-08, REQ-09. Wyjątek: treść, która nie jest poprawnym JSON, daje 422 przed REQ-01 (2.2).

## Następny krok

1. Zezwalam jednorazowo na zmianę plików w `spec/` i `AGENTS.md`, wyłącznie w zakresie powyższych decyzji.
2. Dodaj `spec/adr/ADR-003-sesja-i-format-bledow.md` z decyzjami 1.8, 1.9 i 2.1. ADR-001 pozostaje bez zmian.
3. Dopisz REQ-16 do REQ-18, nową kolejność sprawdzeń i scenariusze BDD z punktów 3.3 do 3.9.
4. Nie pisz kodu i nie twórz commitów. Na końcu wypisz listę zmian w każdym pliku. Commit "Specyfikacja v2" zrobię sam po przeglądzie.

## Oczekiwania wobec planu

Plan przygotujesz po moim commicie specyfikacji v2. Musi spełniać te warunki:

- Każde wymaganie od REQ-01 do REQ-18 ma co najmniej jeden test w którymś etapie.
- ADR-001 (`BEGIN IMMEDIATE`, limit blokady, `TypeDecorator` z UTC) jest wdrożony przed pierwszym endpointem.
- ADR-003 (jedna sesja na żądanie) jest wdrożony razem z `auth.py`.
- Test REQ-10 wysyła równoległe żądania do bazy w pliku w `tmp_path`, a nie do `:memory:`.
- Przypadki z punktów 3.3 do 3.9 są przypisane do etapów.
- Zmiany z punktów 1.12, 1.13 i 2.6 należą do etapu 0.
- Każdy etap kończy się poleceniami z sekcji "Definicja ukończenia" w `AGENTS.md`.
- Plan nie zawiera niczego z sekcji "Poza zakresem" w PRD.
