"""Retry utilities for external API calls with exponential backoff."""

import logging
from functools import wraps
from typing import Any, Callable, Optional

import httpx
from tenacity import (
    AsyncRetrying,
    before_sleep_log,
    retry_if_exception,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

logger = logging.getLogger(__name__)

# Common retryable exceptions - covers HTTP, network, timeout, and API errors
RETRYABLE_EXCEPTIONS = (
    ConnectionError,
    TimeoutError,
    OSError,
    httpx.TimeoutException,
    httpx.HTTPStatusError,
    httpx.ConnectError,
    httpx.RemoteProtocolError,
)


def is_transient_error(exc: BaseException) -> bool:
    """Retry network failures and 5xx/429 responses; skip permanent 4xx errors.

    One HTTP error class (httpx's HTTPStatusError, huggingface_hub's
    HfHubHTTPError) covers every status code, so exception *type* alone can't
    tell a moved feed or bad model (404/400) — which won't succeed no matter
    how many times we retry — apart from a genuinely transient 429/5xx.
    """
    response = getattr(exc, "response", None)
    status = getattr(response, "status_code", None)
    if status is not None:
        return status >= 500 or status == 429
    return isinstance(exc, RETRYABLE_EXCEPTIONS)


def async_retry(
    max_attempts: int = 3,
    min_wait: float = 1.0,
    max_wait: float = 30.0,
    retryable_exceptions: tuple = RETRYABLE_EXCEPTIONS,
    should_retry: Optional[Callable[[BaseException], bool]] = None,
) -> Callable:
    """Decorator for async functions with exponential backoff retry.

    Args:
        max_attempts: Maximum number of retry attempts.
        min_wait: Minimum wait time between retries (seconds).
        max_wait: Maximum wait time between retries (seconds).
        retryable_exceptions: Tuple of exception types to retry on. Ignored
            if `should_retry` is given.
        should_retry: Optional predicate for cases where exception *type*
            alone can't distinguish transient failures from permanent ones
            (e.g. a single HTTP error class used for both 5xx and 4xx).
    """

    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        @wraps(func)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            retry_condition = (
                retry_if_exception(should_retry)
                if should_retry is not None
                else retry_if_exception_type(retryable_exceptions)
            )
            async for attempt in AsyncRetrying(
                stop=stop_after_attempt(max_attempts),
                wait=wait_exponential(multiplier=min_wait, max=max_wait),
                retry=retry_condition,
                before_sleep=before_sleep_log(logger, logging.WARNING),
                reraise=True,
            ):
                with attempt:
                    return await func(*args, **kwargs)
            return None  # Should never reach here

        return wrapper

    return decorator
