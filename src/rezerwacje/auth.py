"""Uwierzytelnianie statycznym tokenem Bearer (ADR-002)."""

import hashlib
from typing import Annotated, Final

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from rezerwacje import repository
from rezerwacje.db import get_session
from rezerwacje.models import User

_BEARER_SCHEME: Final = HTTPBearer(auto_error=False)
"""Odczyt tokenu z nagłówka `Authorization`. Daje przycisk "Authorize" w `/docs`.

`auto_error=False`, bo domyślne zachowanie `HTTPBearer` nie gwarantuje kodu
401 we wszystkich wersjach FastAPI (ADR-002). Odpowiedź 401 tworzy
`get_current_user`.
"""


def hash_token(token: str) -> str:
    """Zwraca skrót SHA-256 tokenu jako 64 znaki szesnastkowe.

    Baza przechowuje wyłącznie skrót. Użytkownik jest wyszukiwany po skrócie,
    więc wyciek bazy nie ujawnia tokenów (ADR-002).
    """
    return hashlib.sha256(token.encode()).hexdigest()


def _not_authenticated() -> HTTPException:
    """Tworzy odpowiedź 401 wspólną dla braku i nieznanego tokenu (REQ-01)."""
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )


def _is_canonical_header(
    request: Request,
    credentials: HTTPAuthorizationCredentials,
) -> bool:
    """Sprawdza, czy nagłówek ma postać `<schemat> <token>` z jedną spacją.

    `HTTPBearer` usuwa białe znaki wokół tokenu, więc sam przyjąłby nagłówek
    `Bearer  TOKEN` z dwiema spacjami. Specyfikacja wymaga dla niego 401
    (REQ-01). Wielkość liter w nazwie schematu nie ma znaczenia.
    """
    expected = f"{credentials.scheme} {credentials.credentials}"
    return request.headers.get("Authorization") == expected


async def get_current_user(
    request: Request,
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(_BEARER_SCHEME),
    ],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> User:
    """Zależność FastAPI: zwraca użytkownika na podstawie tokenu Bearer.

    Brak nagłówka, inny schemat, pusty token, nadmiarowe spacje i nieznany
    token dają tę samą odpowiedź 401 z nagłówkiem `WWW-Authenticate: Bearer`
    (REQ-01). Odczyt używa sesji żądania z `get_session`, więc odbywa się
    w tej samej transakcji co praca serwisu (ADR-003).
    """
    if credentials is None or not _is_canonical_header(request, credentials):
        raise _not_authenticated()
    user = await repository.get_user_by_token_hash(
        session,
        hash_token(credentials.credentials),
    )
    if user is None:
        raise _not_authenticated()
    return user
