# ADR-003: Jedna sesja na żądanie, limit blokady i format błędów

- Status: przyjęta
- Data: 2026-12-08

## Kontekst

- `get_current_user` czyta bazę. Jeśli używa innej sesji niż serwis i nie zakończy swojej transakcji, serwis czeka na blokadę `BEGIN IMMEDIATE` (ADR-001) założoną w tym samym żądaniu. Po upływie limitu kończy się to błędem "database is locked".
- Przekroczenie limitu oczekiwania na blokadę (ADR-001) daje bez dodatkowej obsługi kod 500.
- Domyślny błąd walidacji FastAPI ma postać `{"detail": [{...}]}`. Handler `ReservationInPast` zwracałby `{"detail": "tekst"}`. Ten sam kod 422 miałby wtedy dwa różne kształty treści.

## Decyzja

### Jedno żądanie, jedna sesja, jedna transakcja

- Zależność `get_session` tworzy jedną `AsyncSession` na żądanie. `get_current_user` i endpoint dostają tę samą instancję.
- Odczyt użytkownika i praca serwisu odbywają się w jednej transakcji, która zaczyna się od `BEGIN IMMEDIATE` (ADR-001).
- Serwis zatwierdza transakcję jawnie (`await session.commit()`) przed zwróceniem wyniku.
- Kod po `yield` w `get_session` tylko zamyka sesję i wycofuje niezatwierdzone zmiany.
- Nie zatwierdzamy transakcji w kodzie po `yield`. Moment jego wykonania względem wysłania odpowiedzi zmieniał się między wersjami FastAPI. Klient mógłby dostać 201 przed zapisem.

### Przekroczenie limitu blokady (REQ-18)

- Oczekiwanie na blokadę dłuższe niż 5 s daje 503 z nagłówkiem `Retry-After: 1` i treścią `{"detail": "Database is busy, retry later"}`.
- Handler w `main.py` mapuje `OperationalError` z komunikatem "database is locked" na 503.
- Limit 5 s z ADR-001 pochodzi z `Settings`, żeby test mógł go skrócić.

### Format błędów

- Każdy kod 422 ma postać listy jak w FastAPI.
- Handler `ReservationInPast` zwraca jeden element listy, np. `{"type": "start_in_past", "loc": ["body", "start"], "msg": "Start must be in the future"}`.
- Kody 401, 404, 409 i 503 mają postać `{"detail": "tekst"}`.
- Testy sprawdzają pole `type`, a nie treść `msg`.
- Pełną tabelę komunikatów zawiera `PRD.md`, sekcja "Komunikaty błędów".

## Konsekwencje

- Plus: żądanie nie blokuje samego siebie. Uwierzytelnienie i serwis widzą ten sam stan bazy.
- Plus: klient dostaje 201 dopiero po zapisie rezerwacji.
- Plus: przeciążenie bazy daje kod 503, który klient może ponowić, zamiast 500.
- Plus: każdy kod 422 ma ten sam kształt, więc klient parsuje błędy walidacji jednym sposobem.
- Minus: blokada zapisu obejmuje całe żądanie, także uwierzytelnienie. Przy tej skali to akceptowalne (ADR-001).
- Minus: serwis, który nie wywoła `commit()`, traci zmiany bez błędu. Testy każdego zapisu muszą sprawdzać stan bazy.
- Minus: rozpoznanie blokady po treści komunikatu zależy od tekstu błędu SQLite. Test REQ-18 to wykrywa.
