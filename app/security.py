"""
Bearer token authentication for protected endpoints.

The token is injected by systemd via EnvironmentFile=/etc/eternal-vanguard.env.
It is read at module import time; if missing, requests will fail with 500
rather than silently allowing anything through.
"""
import os
import secrets
from fastapi import Header, HTTPException, status

INGEST_TOKEN = os.environ.get("INGEST_TOKEN")


def require_ingest_token(authorization: str = Header(...)) -> None:
    """
    FastAPI dependency. Expects `Authorization: Bearer <token>` to match
    INGEST_TOKEN exactly. Constant-time comparison via secrets.compare_digest.
    """
    if INGEST_TOKEN is None:
        # Server-side misconfiguration -- don't leak this to the caller.
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Ingestion not configured.",
        )
    expected = f"Bearer {INGEST_TOKEN}"
    if not secrets.compare_digest(authorization, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )


GAMEBOT_TOKEN = os.environ.get("GAMEBOT_TOKEN")


def require_gamebot_token(authorization: str = Header(...)) -> None:
    """FastAPI dependency for the gamebot ingestion endpoint.

    Expects `Authorization: Bearer <token>` to match GAMEBOT_TOKEN exactly.
    Constant-time comparison. 500 if the token is not configured, so a
    misconfiguration fails closed rather than silently accepting.

    This token grants exactly one capability: dropping a gamebot case.
    It cannot read the site, accept a case, or touch the M/P.
    """
    if GAMEBOT_TOKEN is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Gamebot ingestion not configured.",
        )
    expected = f"Bearer {GAMEBOT_TOKEN}"
    if not secrets.compare_digest(authorization, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
