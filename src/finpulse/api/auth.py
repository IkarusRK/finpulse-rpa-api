from __future__ import annotations

import hashlib
import hmac
import time
from typing import Annotated

from fastapi import Header, HTTPException, Request, status


class ApiKeyAuthenticator:
    def __init__(self, valid_keys: set[str], cache_ttl_seconds: float = 60.0) -> None:
        self._valid_hashes: set[str] = {self._hash_key(k) for k in valid_keys if k.strip()}
        self._cache_ttl = cache_ttl_seconds
        self._cache: dict[str, tuple[bool, float]] = {}

    @staticmethod
    def _hash_key(raw_key: str) -> str:
        return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()

    def verify(self, raw_key: str | None) -> bool:
        if not raw_key:
            return False
        key_hash = self._hash_key(raw_key)
        now = time.monotonic()

        cached = self._cache.get(key_hash)
        if cached is not None:
            is_valid, expires_at = cached
            if now < expires_at:
                return is_valid
            self._cache.pop(key_hash, None)

        # comparacao em tempo constante pra evitar timing attack
        is_valid = any(hmac.compare_digest(key_hash, candidate) for candidate in self._valid_hashes)
        self._cache[key_hash] = (is_valid, now + self._cache_ttl)
        return is_valid

    @property
    def cache_size(self) -> int:
        return len(self._cache)


def require_api_key(
    request: Request,
    x_api_key: Annotated[str | None, Header(alias="X-API-Key")] = None,
) -> str:
    authenticator: ApiKeyAuthenticator = request.app.state.authenticator
    if not authenticator.verify(x_api_key):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API Key ausente ou invalida. Envie o header X-API-Key.",
        )
    assert x_api_key is not None
    return x_api_key
