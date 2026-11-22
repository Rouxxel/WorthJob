"""
#############################################################################
### Limiter element file
###
### @file limiter.py
### @author Sebastian Russo
### @date 2025
#############################################################################

This module contains the element to limit the number of requests per minute to
the endpoints in the server, plus key functions:

* ``get_remote_address`` (default): limits per client IP. Behind a proxy,
  uvicorn only trusts ``X-Forwarded-For`` from ``forwarded_allow_ips``
  (127.0.0.1 by default), so clients cannot spoof their IP.
* ``user_or_ip_key``: limits authenticated routes per user (plan issue T5),
  falling back to the IP for anonymous or invalid tokens.
"""

# Third party libraries
from fastapi import Request
from slowapi import Limiter
from slowapi.util import get_remote_address

# Shared rate limiter instance
limiter = Limiter(key_func=get_remote_address)


def user_or_ip_key(request: Request) -> str:
    """
    Rate-limit key: ``user:<id>`` for a valid Bearer token, otherwise ``ip:<address>``.

    Parameters:
        request (Request): Incoming request.

    Returns:
        str: The limiter bucket key.
    """
    # Imported lazily to keep this module free of settings at import time
    from src.utils.errors import AppError  # pylint: disable=import-outside-toplevel
    from src.utils.security import decode_access_token  # pylint: disable=import-outside-toplevel

    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() == "bearer" and token:
        try:
            return f"user:{decode_access_token(token.strip())['sub']}"
        except AppError:
            pass
    return f"ip:{get_remote_address(request)}"
