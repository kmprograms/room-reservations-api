# PRD: API rezerwacji sal

## Cel

Małe API HTTP, które pozwala pracownikom rezerwować sale konferencyjne bez podwójnych rezerwacji.

## Użytkownicy

Pracownik firmy z tokenem dostępu. Każdy użytkownik widzi i anuluje wyłącznie swoje rezerwacje.

## Zakres

- Lista sal.
- Utworzenie rezerwacji sali na wybrany przedział czasu.
- Lista własnych rezerwacji ze stronicowaniem.
- Anulowanie własnej rezerwacji, która jeszcze się nie rozpoczęła.

## Poza zakresem

- Rejestracja, logowanie i zarządzanie kontami. Użytkowników i tokeny tworzy skrypt `seed`.
- Zarządzanie salami przez API. Sale tworzy skrypt `seed`.
- Edycja rezerwacji. Zmiana terminu to anulowanie i nowa rezerwacja.
- Migracje bazy (Alembic). Schemat powstaje przy starcie aplikacji.
- Frontend, powiadomienia, rezerwacje cykliczne.

## Endpointy

| Metoda | Ścieżka | Opis | Wymagania |
|---|---|---|---|
| GET | `/rooms` | Lista sal | REQ-02 |
| POST | `/reservations` | Nowa rezerwacja | REQ-03 do REQ-11, REQ-16 |
| GET | `/reservations` | Moje rezerwacje | REQ-11, REQ-12 |
| DELETE | `/reservations/{id}` | Anulowanie rezerwacji | REQ-13 do REQ-15 |

Wszystkie endpointy wymagają uwierzytelnienia (REQ-01). REQ-17 dotyczy endpointów, które przyjmują treść, parametr ścieżki lub parametr zapytania. REQ-18 dotyczy wszystkich endpointów.

Wyjątek od REQ-01: dokumentacja API (`/docs`, `/redoc`, `/openapi.json`) jest publiczna. Nie zwraca danych użytkowników.

## Model danych (JSON)

Sala:

```json
{"id": 1, "name": "Sala A", "capacity": 8}
```

Lista sal (odpowiedź, zwykła tablica bez stronicowania, pusta baza daje `[]`):

```json
[{"id": 1, "name": "Sala A", "capacity": 8}]
```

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

## Komunikaty błędów

Kody 401, 404, 409 i 503 mają postać `{"detail": "tekst"}`. Każdy kod 422 ma postać listy, jak domyślny błąd walidacji FastAPI, np.:

```json
{"detail": [{"type": "start_in_past", "loc": ["body", "start"], "msg": "Start must be in the future"}]}
```

Komunikaty są po angielsku, spójnie z komunikatami Pydantic i FastAPI. Testy sprawdzają pole `type`, a nie treść `msg`. Przy `end < start` system zwraca tylko błąd REQ-05. Przy REQ-14 brak rezerwacji i cudza rezerwacja dają identyczny kod i tekst. Szczegóły formatu opisuje ADR-003.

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

## Kryteria sukcesu

- Każde wymaganie z `WYMAGANIA.md` ma co najmniej jeden test i wszystkie testy przechodzą.
- Równoległe żądania nie tworzą podwójnej rezerwacji (REQ-10).
- `ruff` i `ty` nie zgłaszają błędów.
