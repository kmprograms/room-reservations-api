"""Uwierzytelnianie statycznym tokenem Bearer (ADR-002)."""

import hashlib


def hash_token(token: str) -> str:
    """Zwraca skrót SHA-256 tokenu jako 64 znaki szesnastkowe.

    Baza przechowuje wyłącznie skrót. Użytkownik jest wyszukiwany po skrócie,
    więc wyciek bazy nie ujawnia tokenów (ADR-002).
    """
    return hashlib.sha256(token.encode()).hexdigest()
