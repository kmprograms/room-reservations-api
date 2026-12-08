# Przegląd specyfikacji: niejasności, sprzeczności, przypadki brzegowe

Przeczytałem `AGENTS.md`, `spec/PRD.md`, `spec/WYMAGANIA.md`, `spec/ARCHITEKTURA.md` i oba pliki ADR. Sprawdziłem też obecny stan repozytorium.

## 1. Niejasności, które zmuszają do zgadywania

1. **WYMAGANIA.md REQ-02, PRD.md:** nie wiadomo, w jakim kształcie `GET /rooms` zwraca dane. REQ-12 podaje kopertę `{"items", "total"}` tylko dla rezerwacji. Dla sal jest samo słowo "lista". Nie wiadomo, czy to zwykła tablica JSON.
2. **WYMAGANIA.md REQ-12:** brakuje trzech informacji:
   - czy lista obejmuje rezerwacje zakończone i trwające, czy tylko przyszłe,
   - czy `total` liczy wszystkie rezerwacje użytkownika bez względu na `limit` i `offset`,
   - po czym sortować przy równym `start`. Rezerwacje w dwóch salach mogą mieć tę samą godzinę. Bez drugiego klucza, na przykład `id`, kolejność między stronami jest przypadkowa.
3. **WYMAGANIA.md REQ-04, REQ-11, ADR-001:** nie określono dokładności czasu. Przykład w PRD ma pełne minuty. Nie wiadomo, czy sekundy i mikrosekundy przyjmować, obcinać, czy odrzucać. Pydantic zwróci na przykład `09:00:00.123456Z`.
4. **WYMAGANIA.md REQ-04:** `AwareDatetime` w domyślnym trybie przyjmuje liczbę, na przykład `1800000000`, jako czas uniksowy w UTC. Taka wartość przejdzie bez 422, choć nie ma strefy zapisanej w ISO 8601. Trzeba zdecydować, czy ją odrzucać.
5. **WYMAGANIA.md REQ-03, REQ-08:** nie zdefiniowano "poprawnych danych". Otwarte są trzy sprawy:
   - czy dodatkowe pola, na przykład `user_id`, pomijać, czy odpowiadać 422,
   - czy `room_id` w postaci tekstu `"1"` przyjąć,
   - czy `room_id` równe 0 lub ujemne ma dać 422, czy 404.
6. **WYMAGANIA.md REQ-14:** dla `DELETE /reservations/abc` FastAPI zwróci 422. Nie wiadomo, czy to wystarczy, czy oczekiwane jest 404. To samo dotyczy `id` równego 0 lub ujemnego.
7. **WYMAGANIA.md REQ-12, REQ-13 do REQ-15:** kolejność sprawdzeń opisano tylko dla tworzenia rezerwacji. Dla GET i DELETE nie wiadomo, czy 401 wygrywa z 422 przy złym `limit` lub `id`.
8. **ADR-001, ADR-002, ARCHITEKTURA.md:** nie określono, ile sesji bazy przypada na jedno żądanie. `get_current_user` czyta bazę. Jeśli ma inną sesję niż serwis i nie zakończy jej transakcji, serwis czeka na blokadę `BEGIN IMMEDIATE` z tego samego żądania. Po 5 s kończy się to błędem "database is locked". Specyfikacja nie wymaga zasady: jedno żądanie, jedna sesja, jedna transakcja.
9. **ADR-001 (limit 5 s), REQ-10:** nie wiadomo, jaki kod zwrócić, gdy oczekiwanie na blokadę przekroczy 5 s. Teraz będzie to 500.
10. **PRD.md (format błędów), REQ-14, REQ-05, REQ-06:** dla żadnego błędu nie podano treści `detail`. Przy REQ-14 ma to znaczenie, bo obie odpowiedzi muszą być identyczne. Dla `end < start` spełnione są jednocześnie REQ-05 i REQ-06. Nie wiadomo, który komunikat zwrócić.
11. **ARCHITEKTURA.md (main.py, config.py, conftest.py):** nie wiadomo, jak testy podmieniają bazę. `app = create_app()` tworzy silnik z `DATABASE_URL` już przy imporcie. Trzeba zdecydować, czy `create_app()` przyjmuje ustawienia, czy testy nadpisują zależność sesji.
12. **AGENTS.md, pyproject.toml (brak ID):** `uv init --package` zostawił `def main()` w `__init__.py` i skrypt `rezerwacje = "rezerwacje:main"`. Architektura planuje moduł `rezerwacje/main.py`. Import tego modułu nadpisuje funkcję `main` w pakiecie. Nie wiadomo, czy skrypt usunąć, zostawić, czy skierować na `seed`.
13. **AGENTS.md (reguły ruff), REQ-01:** w `tests/` wyłączono tylko S101. Reguły S105 i S106 zgłoszą stały tekst przypisany do nazwy zawierającej "token". Nie wiadomo, czy wolno użyć `# noqa` albo `per-file-ignores`, czy tokeny w testach mają powstawać przez `secrets`.

## 2. Sprzeczności między plikami

1. **PRD.md (format błędów) a ARCHITEKTURA.md (Zasady), REQ-04 do REQ-07, REQ-12:** PRD podaje format `{"detail": "..."}`. Domyślny błąd walidacji FastAPI ma postać `{"detail": [{...}]}`, czyli listę obiektów. Dotyczy to REQ-04 do REQ-06 i REQ-12. REQ-07 przechodzi przez handler `ReservationInPast` i zwróci tekst. Ten sam kod 422 ma więc dwa różne kształty treści.
2. **WYMAGANIA.md (kolejność: najpierw REQ-01) a ADR-002 (uwierzytelnianie jako zależność):** FastAPI parsuje JSON treści, zanim wywoła zależności. `POST /reservations` bez tokenu i z błędnym JSON dostanie 422 `json_invalid` zamiast 401. Zgodność z REQ-01 wymaga middleware albo przyjęcia tego wyjątku.
3. **PRD.md ("Wszystkie endpointy wymagają uwierzytelnienia", REQ-01) a ARCHITEKTURA.md i ADR-002 (Swagger UI):** `/docs`, `/redoc` i `/openapi.json` są publiczne. Wyjątek od REQ-01 nie jest nigdzie zapisany.
4. **ARCHITEKTURA.md, REQ-05, REQ-06:** według struktury katalogów `domain.py` zawiera "walidację przedziału". Według Zasad REQ-05 i REQ-06 sprawdza `model_validator` w schemacie. Lista wyjątków domenowych nie ma wyjątku dla złego przedziału. Nie wiadomo więc, gdzie jest reguła 15 min i 4 h ani jak domena miałaby zwrócić 422.
5. **ARCHITEKTURA.md (C4: "HTTPS") a sekcja "Uruchomienie", ADR-002:** uvicorn działa bez TLS pod adresem `http://127.0.0.1:8000`, więc token Bearer idzie otwartym tekstem. Nie wiadomo, kto zapewnia TLS.
6. **ARCHITEKTURA.md ("Pliki *.db są w .gitignore") a obecny `.gitignore`:** wpisu `*.db` nie ma. Zdanie w specyfikacji jest dziś nieprawdziwe.
7. **ADR-002 i PRD.md (powiązania z wymaganiami):** ADR-002 podaje, że użytkownika potrzebują "REQ-12 do REQ-14". Potrzebują go też REQ-03 i REQ-15. Tabela endpointów w PRD przypisuje REQ-11 tylko do POST, a wymaganie dotyczy też `GET /reservations`.

## 3. Brakujące przypadki brzegowe

1. **REQ-03, REQ-08, REQ-12, REQ-14:** SQLite przyjmuje liczby całkowite najwyżej do `2**63 - 1`. Większe wartości w `room_id`, `id` w ścieżce lub `offset` dają `OverflowError` i odpowiedź 500. `offset` nie ma górnej granicy.
2. **REQ-04, REQ-07, REQ-11:** brakuje obsługi dat skrajnych. `9999-12-31T23:00:00-05:00` po zamianie na UTC wychodzi poza zakres `datetime` i daje 500. Nie ma też górnej granicy, jak daleko w przód można rezerwować.
3. **REQ-09:** nie zapisano, czy jeden użytkownik może mieć nachodzące na siebie rezerwacje w różnych salach. Z tekstu wynika, że tak. Brakuje też przypadku rezerwacji, która już trwa i blokuje nową. Ze wzoru wynika 409.
4. **REQ-10:** scenariusz BDD sprawdza tylko identyczne przedziały. Brakuje przedziałów, które nachodzą na siebie częściowo. Nie opisano dwóch równoczesnych DELETE tej samej rezerwacji. Oczekiwany wynik to 204 i 404.
5. **REQ-12:** nie opisano wyniku dla `offset` większego niż `total` ani dla użytkownika bez rezerwacji. Prawdopodobnie 200 i `{"items": [], "total": 0}`.
6. **REQ-02:** nie opisano wyniku, gdy w bazie nie ma sal.
7. **REQ-15:** brakuje jawnego przypadku rezerwacji już zakończonej. Ze wzoru wynika 409, a nie 404.
8. **REQ-01:** nie opisano nagłówków `Basic ...`, samego `Bearer` bez tokenu ani zbędnych spacji. `HTTPBearer` przyjmuje małe litery w `bearer`, a tego też nie zapisano.
9. **REQ-04 do REQ-06:** scenariuszom BDD brakuje przypadków `start` i `end` w różnych strefach (`+01:00` i `Z`). Brakuje też granic: dokładnie 15 min i 4 h (dozwolone) oraz 14 min 59 s i 4 h 0 min 1 s (odrzucone).
10. **ARCHITEKTURA.md (tabele), REQ-08, REQ-09:** nie określono kluczy obcych ani indeksów. SQLite bez `PRAGMA foreign_keys=ON` nie sprawdza kluczy obcych. Zapytanie o kolizje potrzebuje indeksu na `(room_id, start)`.

## Priorytet

Najważniejsze przed planem są punkty 1.2, 1.8, 2.1, 2.2 i 2.3. Bez nich nie da się napisać jednoznacznych testów.
