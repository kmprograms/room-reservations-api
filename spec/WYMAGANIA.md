# Wymagania (EARS)

Słowo "musi" oznacza wymaganie obowiązkowe. Każde wymaganie ma identyfikator REQ-xx. Testy zawierają go w nazwie, np. `test_req09_overlapping_reservation_is_rejected`.

Użyte wzorce EARS:

- zawsze: "System musi ..."
- zdarzenie: "Gdy <zdarzenie>, system musi ..."
- niepożądane zachowanie: "Jeżeli <warunek>, to system musi ..."

"Bieżący czas" pochodzi z zależności `Clock` (patrz `ARCHITEKTURA.md`).

## Uwierzytelnianie

- **REQ-01** Jeżeli żądanie nie ma nagłówka `Authorization: Bearer <token>` albo token jest nieznany, to system musi odpowiedzieć 401 z nagłówkiem `WWW-Authenticate: Bearer`.

REQ-01 jest sprawdzane zawsze jako pierwsze. Brak tokenu daje 401 także przy złym `limit`, `offset` lub `id`. Potwierdza to test. Jedyny wyjątek dotyczy treści, która nie jest poprawnym JSON (patrz "Tworzenie rezerwacji").

## Sale

- **REQ-02** Gdy użytkownik wyśle `GET /rooms`, system musi odpowiedzieć 200 z tablicą JSON wszystkich sal posortowaną rosnąco po `id`, bez stronicowania. Gdy w bazie nie ma sal, odpowiedź to `[]`.

## Tworzenie rezerwacji

- **REQ-03** Gdy użytkownik wyśle `POST /reservations` z poprawnymi danymi, system musi zapisać rezerwację przypisaną do tego użytkownika i odpowiedzieć 201 z treścią rezerwacji.
- **REQ-04** Jeżeli `start` lub `end` nie jest tekstem w formacie ISO 8601 ze strefą czasową, to system musi odpowiedzieć 422.
- **REQ-05** Jeżeli `end` nie jest późniejszy niż `start`, to system musi odpowiedzieć 422.
- **REQ-06** Jeżeli rezerwacja trwa krócej niż 15 minut albo dłużej niż 4 godziny, to system musi odpowiedzieć 422.
- **REQ-07** Jeżeli `start` nie jest późniejszy niż bieżący czas, to system musi odpowiedzieć 422.
- **REQ-08** Jeżeli sala o podanym `room_id` nie istnieje, to system musi odpowiedzieć 404.
- **REQ-09** Jeżeli nowa rezerwacja nachodzi na istniejącą rezerwację tej samej sali, to system musi odpowiedzieć 409. Rezerwacje nachodzą na siebie, gdy `istniejąca.start < nowa.end` oraz `nowa.start < istniejąca.end`. Rezerwacje stykające się (koniec jednej równa się początkowi drugiej) są dozwolone.
- **REQ-10** Jeżeli kilka żądań utworzenia nachodzących rezerwacji tej samej sali dotrze w tym samym czasie, to system musi zapisać najwyżej jedną z nich, a pozostałym odpowiedzieć 409.
- **REQ-11** System musi zapisywać daty w UTC i zwracać je w formacie ISO 8601 z sufiksem `Z`, bez ułamków sekund, np. `2027-01-15T09:00:00Z`.
- **REQ-16** Jeżeli `start` lub `end` zawiera niezerowe sekundy lub ułamki sekund, to system musi odpowiedzieć 422.

Kolejność sprawdzeń przy tworzeniu: REQ-01, walidacja schematu (REQ-04 do REQ-06, REQ-16, REQ-17), REQ-07, REQ-08, REQ-09. Wyjątek: treść, która nie jest poprawnym JSON, daje 422 przed REQ-01.

W walidacji schematu REQ-05 jest sprawdzane przed REQ-06. Przy `end < start` system zwraca więc tylko błąd REQ-05.

## Lista rezerwacji

- **REQ-12** Gdy użytkownik wyśle `GET /reservations`, system musi zwrócić wyłącznie jego rezerwacje w formacie `{"items": [...], "total": n}`. Lista obejmuje rezerwacje minione, trwające i przyszłe. Rezerwacje są posortowane rosnąco po `start`, a przy równym `start` rosnąco po `id`. `total` to liczba wszystkich rezerwacji użytkownika, niezależnie od `limit` i `offset`. Parametr `limit` przyjmuje wartości od 1 do 100 (domyślnie 20), a `offset` od 0 do `2**63 - 1` (domyślnie 0). Dla wartości spoza zakresu system musi odpowiedzieć 422.

Kolejność sprawdzeń przy liście: REQ-01, REQ-17, REQ-12.

## Anulowanie rezerwacji

- **REQ-13** Gdy użytkownik wyśle `DELETE /reservations/{id}` dla własnej rezerwacji, która jeszcze się nie rozpoczęła, system musi ją usunąć i odpowiedzieć 204.
- **REQ-14** Jeżeli rezerwacja o poprawnym `id` nie istnieje albo należy do innego użytkownika, to system musi odpowiedzieć 404. Obie sytuacje dają identyczny kod i treść odpowiedzi, żeby nie ujawniać istnienia cudzych rezerwacji. Niepoprawne `id` (`abc`, 0, liczba ujemna) obejmuje REQ-17.
- **REQ-15** Jeżeli rezerwacja już się rozpoczęła (`start` nie jest późniejszy niż bieżący czas), to system musi odpowiedzieć 409.

Kolejność sprawdzeń przy anulowaniu: REQ-01, REQ-17, REQ-14, REQ-15.

## Poprawność danych wejściowych

- **REQ-17** Jeżeli treść żądania, parametr ścieżki lub parametr zapytania zawiera nieznane pole, wartość złego typu, liczbę spoza zakresu albo datę, której nie da się przeliczyć na UTC, to system musi odpowiedzieć 422.

Przykłady i zakresy dla REQ-17:

- Nieznane pole w treści, np. `user_id`, daje 422.
- Nieznane parametry zapytania, np. `GET /reservations?foo=1`, są ignorowane. Zasada o nieznanym polu dotyczy tylko treści żądania.
- Wartość złego typu, np. `room_id` jako tekst `"1"` albo `id` w ścieżce równe `abc`, daje 422.
- `room_id` i `id` w ścieżce przyjmują wartości od 1 do `2**63 - 1`. Wartość 0, liczba ujemna i liczba większa od `2**63 - 1` dają 422.
- `offset` przyjmuje wartości od 0 do `2**63 - 1` (REQ-12).
- Data, której nie da się przeliczyć na UTC, np. `9999-12-31T23:00:00-05:00`, daje 422.
- System nie ogranicza, jak daleko w przód można rezerwować.

## Dostępność bazy

- **REQ-18** Jeżeli oczekiwanie na blokadę bazy przekroczy 5 s, to system musi odpowiedzieć 503 z nagłówkiem `Retry-After: 1`.

## Scenariusze akceptacyjne (BDD)

Scenariusze opisują przykłady działania. Testy piszemy w pytest, bez pytest-bdd.

```gherkin
# language: pl
# Wszystkie godziny dotyczą dnia 2027-01-15 w UTC.
# TOKEN_ALI to poprawny token użytkownika "ala".
Funkcja: Rezerwacja sali

  Założenia:
    Zakładając, że istnieje sala "Sala A" o id 1
    Oraz istnieje sala "Sala B" o id 2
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

  Scenariusz: Ten sam użytkownik może mieć nachodzące rezerwacje w różnych salach (REQ-03, REQ-09)
    Gdy użytkownik "ala" rezerwuje salę 2 od 09:30 do 10:30
    Wtedy odpowiedź ma status 201

  Scenariusz: Rezerwacja nachodząca na trwającą rezerwację jest odrzucona (REQ-09)
    Zakładając, że bieżący czas to 09:30
    Gdy użytkownik "bartek" rezerwuje salę 1 od 09:45 do 10:30
    Wtedy odpowiedź ma status 409

  Szablon scenariusza: Inne układy nachodzenia są odrzucone (REQ-09)
    Gdy użytkownik "bartek" rezerwuje salę 1 od <od> do <do>
    Wtedy odpowiedź ma status 409

    Przykłady:
      | od    | do    | układ względem rezerwacji od 09:00 do 10:00 |
      | 08:30 | 09:30 | nachodzi od początku                        |
      | 09:15 | 09:45 | zawiera się w istniejącej                   |
      | 08:30 | 10:30 | zawiera istniejącą                          |

  Scenariusz: Równoległe żądania z przedziałami nachodzącymi częściowo nie tworzą podwójnej rezerwacji (REQ-10)
    # Każde dwa przedziały z tabeli nachodzą na siebie.
    Gdy 5 żądań jednocześnie rezerwuje salę 1 w przedziałach:
      | od    | do    | układ względem przedziału od 12:00 do 13:00 |
      | 12:00 | 13:00 | przedział bazowy                            |
      | 11:30 | 12:45 | nachodzi od początku                        |
      | 12:15 | 13:30 | nachodzi od końca                           |
      | 12:20 | 12:40 | zawiera się w bazowym                       |
      | 11:00 | 14:00 | zawiera bazowy                              |
    Wtedy dokładnie 1 odpowiedź ma status 201
    Oraz 4 odpowiedzi mają status 409

  Scenariusz: Daty w różnych strefach są przeliczane na UTC (REQ-04, REQ-11)
    Gdy użytkownik "bartek" rezerwuje salę 1 od "2027-01-15T11:00:00+01:00" do "2027-01-15T11:00:00Z"
    Wtedy odpowiedź ma status 201
    Oraz rezerwacja w odpowiedzi trwa od "2027-01-15T10:00:00Z" do "2027-01-15T11:00:00Z"

  Scenariusz: Reguły przedziału działają po przeliczeniu na UTC (REQ-05)
    Gdy użytkownik "bartek" rezerwuje salę 1 od "2027-01-15T12:00:00Z" do "2027-01-15T12:30:00+01:00"
    Wtedy odpowiedź ma status 422
    Oraz błąd ma typ "end_not_after_start"

  Szablon scenariusza: Granice czasu trwania (REQ-06)
    Gdy użytkownik "bartek" rezerwuje salę 1 od 10:00 do <do>
    Wtedy odpowiedź ma status <status>

    Przykłady:
      | do    | czas trwania | status |
      | 10:15 | 15 min       | 201    |
      | 14:00 | 4 h          | 201    |
      | 10:14 | 14 min       | 422    |
      | 14:01 | 4 h 1 min    | 422    |

  Szablon scenariusza: Strona poza zakresem listy jest pusta (REQ-12)
    Gdy użytkownik "ala" pobiera listę rezerwacji z parametrem offset <offset>
    Wtedy odpowiedź ma status 200
    Oraz lista "items" jest pusta
    Oraz "total" wynosi 1

    Przykłady:
      | offset |
      | 1      |
      | 5      |

  Scenariusz: Użytkownik bez rezerwacji dostaje pustą listę (REQ-12)
    Gdy użytkownik "bartek" pobiera listę rezerwacji
    Wtedy odpowiedź ma status 200
    Oraz treść odpowiedzi to {"items": [], "total": 0}

  Scenariusz: Zakończonej rezerwacji nie można anulować (REQ-15)
    Zakładając, że bieżący czas to 10:30
    Gdy użytkownik "ala" anuluje swoją rezerwację od 09:00 do 10:00
    Wtedy odpowiedź ma status 409

  Scenariusz: Dwa równoczesne anulowania tej samej rezerwacji (REQ-13, REQ-14)
    Gdy użytkownik "ala" wysyła jednocześnie 2 żądania anulowania swojej rezerwacji od 09:00 do 10:00
    Wtedy dokładnie 1 odpowiedź ma status 204
    Oraz 1 odpowiedź ma status 404

  Szablon scenariusza: Niepoprawny nagłówek Authorization daje 401 (REQ-01)
    Gdy klient wysyła GET /rooms z nagłówkiem Authorization o wartości <wartość>
    Wtedy odpowiedź ma status 401
    Oraz odpowiedź ma nagłówek "WWW-Authenticate: Bearer"

    Przykłady:
      | wartość               | przypadek                  |
      | "Basic TOKEN_ALI"     | inny schemat               |
      | "Bearer"              | sam schemat bez tokenu     |
      | "Bearer "             | pusty token                |
      | "Bearer  TOKEN_ALI"   | dwie spacje przed tokenem  |

  Scenariusz: Nazwa schematu nie zależy od wielkości liter (REQ-01)
    Gdy klient wysyła GET /rooms z nagłówkiem Authorization o wartości "bearer TOKEN_ALI"
    Wtedy odpowiedź ma status 200
```

```gherkin
# language: pl
Funkcja: Lista sal

  Założenia:
    Zakładając, że w bazie nie ma sal
    Oraz istnieje użytkownik "ala"

  Scenariusz: Brak sal daje pustą tablicę (REQ-02)
    Gdy użytkownik "ala" wysyła GET /rooms
    Wtedy odpowiedź ma status 200
    Oraz treść odpowiedzi to []
```
