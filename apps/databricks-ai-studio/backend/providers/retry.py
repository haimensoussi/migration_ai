"""Reprises bornées des appels externes (V0.3) : backoff exponentiel plafonné, sans SDK.

Rejouées : quota (429), délai dépassé, erreur serveur 5xx et hôte injoignable (``transient=True``).
Jamais rejouées : droits (401/403), requête invalide (4xx), configuration. ``Retry-After`` est respecté (plafonné).
"""
from __future__ import annotations

import time
from typing import Callable, TypeVar

from backend.providers.errors import LLMRateLimited, LLMTimeout

T = TypeVar("T")
MAX_DELAY_S = 20.0


def is_transient(e: BaseException) -> bool:
    return isinstance(e, (LLMRateLimited, LLMTimeout)) or bool(getattr(e, "transient", False))


def with_retry(fn: Callable[[], T], *, attempts: int = 3, base_delay: float = 0.5,
               sleep: Callable[[float], None] = time.sleep, on_retry: Callable[[int, BaseException], None] | None = None,
               retry_if: Callable[[BaseException], bool] = is_transient) -> T:
    attempts = max(1, int(attempts))
    for i in range(1, attempts + 1):
        try:
            return fn()
        except Exception as e:
            if i >= attempts or not retry_if(e):
                raise
            if on_retry:
                on_retry(i, e)
            delay = getattr(e, "retry_after", None)
            sleep(min(MAX_DELAY_S, float(delay) if delay else base_delay * (2 ** (i - 1))))
    raise AssertionError("inaccessible")
