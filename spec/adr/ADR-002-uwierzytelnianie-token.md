# ADR-002: Uwierzytelnianie statycznym tokenem Bearer

- Status: przyjęta
- Data: 2026-12-06

## Kontekst

REQ-03 oraz REQ-12 do REQ-15 wymagają wiedzy, kto wysyła żądanie. Logowanie i zarządzanie kontami są poza zakresem (PRD). Pełny OAuth2 z JWT wydłużyłby projekt bez wpływu na główne wymagania.

## Decyzja

- Każdy użytkownik ma losowy token (`secrets.token_urlsafe(32)`). Tworzy go skrypt `seed` i wypisuje raz na konsolę.
- Baza przechowuje wyłącznie skrót SHA-256 tokenu (kolumna `token_hash`, unikalna). Użytkownik jest wyszukiwany po skrócie.
- Zależność `get_current_user` używa `HTTPBearer(auto_error=False)` i sama zwraca 401 z nagłówkiem `WWW-Authenticate: Bearer`. Domyślne zachowanie `HTTPBearer` nie gwarantuje kodu 401 we wszystkich wersjach FastAPI.
- Brak tokenu i nieznany token dają tę samą odpowiedź (REQ-01).
- Dzięki `HTTPBearer` Swagger UI (`/docs`) ma przycisk "Authorize".

## Konsekwencje

- Plus: mało kodu. Wyciek bazy nie ujawnia tokenów.
- Minus: tokeny nie wygasają. Zmiana tokenu wymaga ponownego uruchomienia `seed`, który czyści dane.
- Minus: przy rozbudowie trzeba przejść na OAuth2 z zewnętrznym dostawcą tożsamości.
