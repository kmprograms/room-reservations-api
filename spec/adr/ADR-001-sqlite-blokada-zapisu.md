# ADR-001: SQLite z blokadą zapisu przy tworzeniu rezerwacji

- Status: przyjęta
- Data: 2026-12-06

## Kontekst

Aplikacja jest mała i działa jako jeden proces. Musi jednak spełnić REQ-10: równoległe żądania nie mogą utworzyć nachodzących rezerwacji. Zwykłe sprawdzenie "najpierw SELECT, potem INSERT" ma wyścig. Dwa żądania mogą jednocześnie zobaczyć wolny termin i oba zapisać rezerwację.

## Decyzja

- Baza: SQLite w pliku, sterownik aiosqlite, SQLAlchemy 2.0 w trybie async.
- Każda transakcja zaczyna się od `BEGIN IMMEDIATE`. SQLite pozwala wtedy zapisywać tylko jednemu połączeniu naraz. Sprawdzenie kolizji i INSERT wykonują się w tej samej transakcji, więc drugie żądanie czeka i widzi już zapisaną rezerwację.
- Wymaga to wyłączenia obsługi transakcji przez sterownik (`isolation_level = None` w zdarzeniu `connect`) i wysłania `BEGIN IMMEDIATE` w zdarzeniu `begin` silnika. Wzór: dokumentacja SQLAlchemy, dialekt aiosqlite, sekcja "Serializable isolation / Savepoints / Transactional DDL (asyncio version)".
- Limit oczekiwania na blokadę: 5 sekund (`connect_args={"timeout": 5}`).
- SQLite nie przechowuje strefy czasowej. Kolumny dat zapisują czas UTC, a własny typ kolumny (`TypeDecorator`) dodaje `tzinfo=UTC` przy odczycie.

## Konsekwencje

- Plus: brak dodatkowej infrastruktury, bez Dockera i serwera bazy.
- Plus: REQ-10 spełnia baza, a nie blokada w pamięci procesu.
- Minus: transakcje są szeregowane, także te tylko do odczytu. Przy tej skali to akceptowalne. Przy dużym ruchu trzeba przejść na PostgreSQL z ograniczeniem wykluczającym (`EXCLUDE USING gist`).
- Minus: testy muszą używać bazy w pliku tymczasowym (`tmp_path`), a nie `:memory:`, bo każde połączenie do `:memory:` widzi osobną bazę.
