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
| POST | `/reservations` | Nowa rezerwacja | REQ-03 do REQ-11 |
| GET | `/reservations` | Moje rezerwacje | REQ-12 |
| DELETE | `/reservations/{id}` | Anulowanie rezerwacji | REQ-13 do REQ-15 |

Wszystkie endpointy wymagają uwierzytelnienia (REQ-01).

## Model danych (JSON)

Sala:

```json
{"id": 1, "name": "Sala A", "capacity": 8}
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

Błędy mają domyślny format FastAPI: `{"detail": "..."}`.

## Kryteria sukcesu

- Każde wymaganie z `WYMAGANIA.md` ma co najmniej jeden test i wszystkie testy przechodzą.
- Równoległe żądania nie tworzą podwójnej rezerwacji (REQ-10).
- `ruff` i `ty` nie zgłaszają błędów.
