# Wymagania (EARS)

Słowo "musi" oznacza wymaganie obowiązkowe. Każde wymaganie ma identyfikator REQ-xx. Testy zawierają go w nazwie, np. `test_req09_overlapping_reservation_is_rejected`.

Użyte wzorce EARS:

- zawsze: "System musi ..."
- zdarzenie: "Gdy <zdarzenie>, system musi ..."
- niepożądane zachowanie: "Jeżeli <warunek>, to system musi ..."

"Bieżący czas" pochodzi z zależności `Clock` (patrz `ARCHITEKTURA.md`).

## Uwierzytelnianie

- **REQ-01** Jeżeli żądanie nie ma nagłówka `Authorization: Bearer <token>` albo token jest nieznany, to system musi odpowiedzieć 401 z nagłówkiem `WWW-Authenticate: Bearer`.

## Sale

- **REQ-02** Gdy użytkownik wyśle `GET /rooms`, system musi odpowiedzieć 200 z listą wszystkich sal posortowaną rosnąco po `id`.

## Tworzenie rezerwacji

- **REQ-03** Gdy użytkownik wyśle `POST /reservations` z poprawnymi danymi, system musi zapisać rezerwację przypisaną do tego użytkownika i odpowiedzieć 201 z treścią rezerwacji.
- **REQ-04** Jeżeli `start` lub `end` nie zawiera strefy czasowej, to system musi odpowiedzieć 422.
- **REQ-05** Jeżeli `end` nie jest późniejszy niż `start`, to system musi odpowiedzieć 422.
- **REQ-06** Jeżeli rezerwacja trwa krócej niż 15 minut albo dłużej niż 4 godziny, to system musi odpowiedzieć 422.
- **REQ-07** Jeżeli `start` nie jest późniejszy niż bieżący czas, to system musi odpowiedzieć 422.
- **REQ-08** Jeżeli sala o podanym `room_id` nie istnieje, to system musi odpowiedzieć 404.
- **REQ-09** Jeżeli nowa rezerwacja nachodzi na istniejącą rezerwację tej samej sali, to system musi odpowiedzieć 409. Rezerwacje nachodzą na siebie, gdy `istniejąca.start < nowa.end` oraz `nowa.start < istniejąca.end`. Rezerwacje stykające się (koniec jednej równa się początkowi drugiej) są dozwolone.
- **REQ-10** Jeżeli kilka żądań utworzenia nachodzących rezerwacji tej samej sali dotrze w tym samym czasie, to system musi zapisać najwyżej jedną z nich, a pozostałym odpowiedzieć 409.
- **REQ-11** System musi zapisywać daty w UTC i zwracać je w formacie ISO 8601 z sufiksem `Z`.

Kolejność sprawdzeń przy tworzeniu: REQ-01, REQ-04 do REQ-07, REQ-08, REQ-09.

## Lista rezerwacji

- **REQ-12** Gdy użytkownik wyśle `GET /reservations`, system musi zwrócić wyłącznie jego rezerwacje posortowane rosnąco po `start`, w formacie `{"items": [...], "total": n}`. Parametr `limit` przyjmuje wartości od 1 do 100 (domyślnie 20), a `offset` od 0 (domyślnie 0). Dla wartości spoza zakresu system musi odpowiedzieć 422.

## Anulowanie rezerwacji

- **REQ-13** Gdy użytkownik wyśle `DELETE /reservations/{id}` dla własnej rezerwacji, która jeszcze się nie rozpoczęła, system musi ją usunąć i odpowiedzieć 204.
- **REQ-14** Jeżeli rezerwacja nie istnieje albo należy do innego użytkownika, to system musi odpowiedzieć 404. Obie sytuacje dają identyczną odpowiedź, żeby nie ujawniać istnienia cudzych rezerwacji.
- **REQ-15** Jeżeli rezerwacja już się rozpoczęła (`start` nie jest późniejszy niż bieżący czas), to system musi odpowiedzieć 409.

Sprawdzenie z REQ-14 ma pierwszeństwo przed REQ-15.

## Scenariusze akceptacyjne (BDD)

Scenariusze opisują przykłady działania. Testy piszemy w pytest, bez pytest-bdd.

```gherkin
# language: pl
# Wszystkie godziny dotyczą dnia 2027-01-15 w UTC.
Funkcja: Rezerwacja sali

  Założenia:
    Zakładając, że istnieje sala "Sala A" o id 1
    Oraz bieżący czas to 08:00
    Oraz użytkownik "ala" ma rezerwację sali 1 od 09:00 do 10:00

  Scenariusz: Rezerwacja stykająca się z istniejącą jest przyjęta (REQ-09)
    Gdy użytkownik "bartek" rezerwuje salę 1 od 10:00 do 11:00
    Wtedy odpowiedź ma status 201

  Scenariusz: Rezerwacja nachodząca na istniejącą jest odrzucona (REQ-09)
    Gdy użytkownik "bartek" rezerwuje salę 1 od 09:30 do 10:30
    Wtedy odpowiedź ma status 409

  Scenariusz: Równoległe żądania nie tworzą podwójnej rezerwacji (REQ-10)
    Gdy 10 żądań jednocześnie rezerwuje salę 1 od 12:00 do 13:00
    Wtedy dokładnie 1 odpowiedź ma status 201
    Oraz 9 odpowiedzi ma status 409

  Scenariusz: Cudza rezerwacja jest niewidoczna (REQ-14)
    Gdy użytkownik "bartek" anuluje rezerwację użytkownika "ala"
    Wtedy odpowiedź ma status 404
```
