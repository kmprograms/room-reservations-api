# Instrukcje dla agenta

## Źródło prawdy

- Specyfikacja jest w katalogu `spec/`: `PRD.md`, `WYMAGANIA.md`, `ARCHITEKTURA.md`, `adr/`.
- Implementuj dokładnie to, co opisuje specyfikacja. Nie dodawaj niczego z sekcji "Poza zakresem" w PRD.
- Jeśli specyfikacja jest niejasna albo sprzeczna, zatrzymaj się i zapytaj. Nie zgaduj.

## Sposób pracy

1. Pierwszym zadaniem jest plan: etapy z odwołaniami do REQ-xx i ADR-xxx. Kod piszesz dopiero po akceptacji planu.
2. Wykonuj tylko etap, o który prosi użytkownik. Po zakończeniu etapu zatrzymaj się i krótko podsumuj zmiany.
3. Po każdym etapie uruchom polecenia z sekcji "Definicja ukończenia".
4. Każde wymaganie REQ-xx ma co najmniej jeden test. Nazwa testu zawiera identyfikator małymi literami, np. `test_req09_overlapping_reservation_is_rejected`.
5. Nie zmieniaj plików w `spec/`. Jeśli widzisz w specyfikacji problem, opisz go i czekaj na decyzję.
6. Nie twórz commitów git. Robi je użytkownik po przeglądzie zmian.
7. Na końcu ostatniego etapu pokaż tabelę: wymaganie, plik testu, nazwa testu.

## Narzędzia

- Projekt utworzono poleceniem `uv init --package --name rezerwacje`. Kod pakietu jest w `src/rezerwacje/`.
- Python 3.14, wyłącznie uv: `uv init`, `uv add`, `uv add --dev`, `uv run`. Bez pip i requirements.txt.
- Zależności: `fastapi`, `uvicorn[standard]`, `sqlalchemy[asyncio]`, `aiosqlite`, `pydantic-settings`.
- Zależności deweloperskie: `pytest`, `pytest-asyncio`, `httpx`, `ruff`, `ty`.
- Type checker: ty (`uv run ty check`). Nie używaj mypy.
- Linter i formatowanie: ruff, reguły `E, F, I, B, UP, ANN, ASYNC, S`. W katalogu `tests/` wyłącz `S101`, `S105` i `S106` (`per-file-ignores` dla `tests/**`). Tokeny w testach są sztuczne.
- Testy: pytest z `asyncio_mode = "auto"`, klient `httpx.AsyncClient` z `ASGITransport`.

## Definicja ukończenia

Wszystkie polecenia kończą się bez błędów:

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run ty check
```
