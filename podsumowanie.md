# Porównanie kodu ze specyfikacją

Data przeglądu: 2026-12-09. Stan kodu: commit `94567b7` "Etap 6: lista i anulowanie".

Wszystkie wymagania REQ-01 do REQ-18 są zaimplementowane i każde ma test. Każdy scenariusz BDD z `WYMAGANIA.md` też ma test. Kod nie zawiera niczego z sekcji "Poza zakresem". Znalazłem 6 rozbieżności, głównie w przypadkach brzegowych, oraz 8 miejsc, w których kod robi coś, czego specyfikacja nie opisuje. Niczego w projekcie nie zmieniłem. Skrypty pomocnicze zapisałem tylko w katalogu tymczasowym.

Polecenia z "Definicji ukończenia" kończą się bez błędów. `pytest` daje 233 passed, a `ruff check`, `ruff format --check` i `ty check` nie zgłaszają uwag. Uruchomiłem je bez cache, żeby nie tworzyć plików w projekcie.

## 1. Rozbieżności ze specyfikacją

**1.1 Pula połączeń omija REQ-18 (REQ-18, ADR-003). Waga: średnia.**
[db.py:32-35](src/rezerwacje/db.py#L32-L35) tworzy silnik z domyślną pulą. Sprawdziłem jej ustawienia: `AsyncAdaptedQueuePool`, 5 połączeń plus 10 nadmiarowych, oczekiwanie na połączenie do 30 s. Każde żądanie trzyma połączenie także wtedy, gdy czeka na `BEGIN IMMEDIATE`.
- Od 16. równoległego żądania czas oczekiwania to kolejka puli plus do 5 s blokady. Odpowiedź 503 przychodzi więc później niż po 5 s.
- Przy dłuższym przeciążeniu pula zgłasza `sqlalchemy.exc.TimeoutError`. Ten wyjątek nie ma handlera, więc klient dostaje 500.

ADR-003 zakłada: "przeciążenie bazy daje kod 503 [...] zamiast 500". Ilości połączeń sprawdziłem. Odpowiedzi 500 nie odtworzyłem testem obciążeniowym, wynika z analizy kodu.

**1.2 Nietypowy zapis liczby w ścieżce i zapytaniu przechodzi walidację (REQ-17). Waga: średnia.**
Sprawdziłem to na działającej aplikacji:
- `limit=1.0`, `limit=+5`, `limit=05` i `limit= 5` dają 200.
- `DELETE /reservations/1_0` anuluje rezerwację o id 10, a `/reservations/1.0` rezerwację o id 1.
- `1.5` daje 422, a `room_id: 1.0` w treści też daje 422, bo pole działa w trybie ścisłym.

Ta sama wartość jest więc odrzucana w treści i przyjmowana w ścieżce. REQ-17 mówi: "wartość złego typu [...] daje 422". Dotyczy to [api/reservations.py:60-61](src/rezerwacje/api/reservations.py#L60-L61) i [api/reservations.py:87](src/rezerwacje/api/reservations.py#L87).

**1.3 Kolejność REQ-01 i REQ-18.**
Specyfikacja mówi: "REQ-01 jest sprawdzane zawsze jako pierwsze". Przy zablokowanej bazie żądanie z nieznanym tokenem dostaje jednak 503, a nie 401. Sprawdzenie tokenu wymaga odczytu bazy ([auth.py:72-77](src/rezerwacje/auth.py#L72-L77)). Brak nagłówka daje 401 bez odczytu bazy. Tego nie da się poprawić w kodzie bez decyzji, która odpowiedź ma pierwszeństwo.

**1.4 Walidator dat przepuszcza tekst bez strefy (ARCHITEKTURA, "Zasady", REQ-04).**
Według specyfikacji `BeforeValidator` przyjmuje tylko tekst kończący się `Z` lub `±HH:MM`. Wyrażenie regularne w [schemas.py:34-38](src/rezerwacje/schemas.py#L34-L38) ma strefę opcjonalną. Datę bez strefy odrzuca dopiero `AwareDatetime` z typem `timezone_aware`. Klient dostaje 422, więc REQ-04 jest spełnione. Mechanizm różni się od opisu, a komentarz w kodzie pokazuje, że to celowy wybór.

**1.5 Reguła nachodzenia jest w dwóch miejscach (ARCHITEKTURA, poziom 3 i opis `domain.py`, REQ-09).**
Aplikacja nie wywołuje `domain.overlaps` ([domain.py:69-81](src/rezerwacje/domain.py#L69-L81)). Regułę stosuje zapytanie SQL w [repository.py:44-52](src/rezerwacje/repository.py#L44-L52). Test `test_req09_overlap_rules` sprawdza więc funkcję, która nie bierze udziału w obsłudze żądania. Testy API pokrywają REQ-09, więc wymaganie jest spełnione. Ryzyko polega na tym, że dwie wersje reguły mogą się rozjechać.

**1.6 Błąd `start_in_past` ma inny kształt niż reszta błędów 422 (ADR-003, "Format błędów").**
ADR-003 wymaga, żeby każdy kod 422 miał ten sam kształt. Element `start_in_past` ([main.py:62-73](src/rezerwacje/main.py#L62-L73)) ma pola `type`, `loc` i `msg`. Domyślne błędy FastAPI mają dodatkowo `input` i często `ctx`, co sprawdziłem. Kod odpowiada przykładowi z PRD, więc to raczej niejasność specyfikacji. Test [test_reservations.py:444](tests/test_reservations.py#L444) utrwala obecny kształt.

## 2. Kod robi coś, czego specyfikacja nie opisuje

1. **Zmienna `DB_LOCK_TIMEOUT`** ([config.py:16](src/rezerwacje/config.py#L16)). Specyfikacja wymienia tylko `DATABASE_URL`. Wartość nie jest walidowana. Przy 0 lub wartości ujemnej każde czekanie na blokadę kończy się natychmiast odpowiedzią 503, a REQ-18 mówi o 5 s.
2. **Zapis dat w `UTCDateTime`** ([models.py:30-35](src/rezerwacje/models.py#L30-L35)). Przy zapisie typ przelicza datę na UTC i zgłasza `ValueError` dla daty bez strefy. ADR-001 opisuje tylko dodanie `tzinfo=UTC` przy odczycie. To zabezpieczenie zgodne z intencją specyfikacji.
3. **Własne sprawdzenie nagłówka `Authorization`** ([auth.py:41-52](src/rezerwacje/auth.py#L41-L52)). ADR-002 opisuje tylko `HTTPBearer`. Kod dodatkowo porównuje surowy nagłówek z wzorcem `"<schemat> <token>"`. Bez tego "Bearer  TOKEN" z dwiema spacjami zostałby przyjęty, bo FastAPI 0.165.2 obcina spacje (sprawdziłem). Kod spełnia więc scenariusz BDD.
4. **Atomowy `seed`** ([seed.py:35-49](src/rezerwacje/seed.py#L35-L49)). Usunięcie tabel, utworzenie schematu i zapis danych odbywają się w jednej transakcji. Specyfikacja tego nie opisuje, ale to zaleta.
5. **Inne błędy `OperationalError` dają 500** ([main.py:84-85](src/rezerwacje/main.py#L84-L85)). Specyfikacja opisuje tylko 503. Test `test_req18_other_operational_error_returns_500` utrwala to zachowanie.
6. **Ponowne użycie id** ([models.py:87](src/rezerwacje/models.py#L87)). Klucz nie ma `AUTOINCREMENT`, więc SQLite nadaje ponownie id usuniętej rezerwacji, jeśli było najwyższe. REQ-14 nie jest złamane, bo cudza rezerwacja dalej daje 404. Ten sam numer może jednak oznaczać później inną rezerwację.
7. **Szczegóły błędów 422, których specyfikacja nie definiuje:**
   - Typy błędów dla REQ-04: `datetime_type`, `datetime_parsing` (własne komunikaty pod nazwami z Pydantic), `timezone_aware` i `datetime_from_date_parsing`. Testy utrwalają te typy.
   - Błędy REQ-05 i REQ-06 mają `loc` równe `["body"]`, bez wskazania pola.
   - REQ-16 jest sprawdzane przed poprawnością daty, więc `2027-02-30T10:00:30Z` daje `not_full_minute`.
8. **Dodatki w dokumentacji OpenAPI.** Tytuł jest po polsku, "API rezerwacji sal", a komunikaty po angielsku ([main.py:112](src/rezerwacje/main.py#L112)). Kod dodaje też `summary`, `tags`, przykład żądania i `WithJsonSchema` ([schemas.py:106-112](src/rezerwacje/schemas.py#L106-L112), [schemas.py:133-144](src/rezerwacje/schemas.py#L133-L144)). Te dodatki nie zmieniają działania API.

## Następny krok

Zgodnie z AGENTS.md punkty 1.1, 1.2, 1.3 i 1.6 czekają na decyzję, bo dotyczą treści specyfikacji. Punkty 1.4, 1.5 i 2.1 da się poprawić w kodzie bez zmiany specyfikacji.
