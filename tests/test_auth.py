import hashlib

import httpx
import pytest


def assert_not_authenticated(response: httpx.Response) -> None:
    """Sprawdza kod, nagłówek i treść odpowiedzi 401 (REQ-01, ADR-002)."""
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert response.json() == {"detail": "Not authenticated"}


async def test_req01_missing_authorization_returns_401(
    client: httpx.AsyncClient,
) -> None:
    assert_not_authenticated(await client.get("/rooms"))


@pytest.mark.parametrize(
    "token",
    [
        pytest.param("NIEZNANY_TOKEN", id="random"),
        # Skrót z bazy nie działa jako token, bo serwer liczy skrót z tokenu.
        pytest.param(hashlib.sha256(b"TOKEN_ALI").hexdigest(), id="stored-hash"),
    ],
)
async def test_req01_unknown_token_returns_401(
    client: httpx.AsyncClient,
    token: str,
) -> None:
    response = await client.get("/rooms", headers={"Authorization": f"Bearer {token}"})

    assert_not_authenticated(response)


@pytest.mark.parametrize(
    "authorization",
    [
        pytest.param("Basic TOKEN_ALI", id="other-scheme"),
        pytest.param("Bearer", id="scheme-without-token"),
        pytest.param("Bearer ", id="empty-token"),
        pytest.param("Bearer  TOKEN_ALI", id="two-spaces-before-token"),
    ],
)
async def test_req01_invalid_authorization_header_returns_401(
    client: httpx.AsyncClient,
    authorization: str,
) -> None:
    response = await client.get("/rooms", headers={"Authorization": authorization})

    assert_not_authenticated(response)


@pytest.mark.parametrize(
    "authorization",
    ["bearer TOKEN_ALI", "BEARER TOKEN_ALI", "Bearer TOKEN_ALI"],
)
async def test_req01_scheme_is_case_insensitive(
    client: httpx.AsyncClient,
    authorization: str,
) -> None:
    response = await client.get("/rooms", headers={"Authorization": authorization})

    assert response.status_code == 200


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
async def test_api_docs_are_public(client: httpx.AsyncClient, path: str) -> None:
    response = await client.get(path)

    assert response.status_code == 200


async def test_openapi_declares_bearer_security_for_rooms(
    client: httpx.AsyncClient,
) -> None:
    openapi = (await client.get("/openapi.json")).json()

    # Schemat bezpieczeństwa daje przycisk "Authorize" w Swagger UI (ADR-002).
    assert openapi["components"]["securitySchemes"] == {
        "HTTPBearer": {"type": "http", "scheme": "bearer"}
    }
    assert openapi["paths"]["/rooms"]["get"]["security"] == [{"HTTPBearer": []}]
