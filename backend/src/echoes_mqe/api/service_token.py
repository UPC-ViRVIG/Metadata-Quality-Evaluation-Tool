"""
api/service_token.py
--------------------
Shared secret between the dashboard and the backend.

The backend has no user accounts; in a deployment only the dashboard
should be able to call it. Network rules are the first guard. This is
the second: when the BACKEND_API_TOKEN environment variable is set,
every request must carry the same value in the X-API-Token header, which
the dashboard sends from its own BACKEND_API_TOKEN. Requests without it,
or with another value, are refused with 401.

When the variable is unset or empty nothing is checked, so local
development keeps working unchanged. The CLI does not go through the
API and is not affected.

The value is read on every request, not once at import, so it can be
set by the test suite and by the process environment alike.
"""

import hmac
import os

from fastapi import Header, HTTPException

TOKEN_VARIABLE = "BACKEND_API_TOKEN"
TOKEN_HEADER = "X-API-Token"


def require_api_token(x_api_token: str | None = Header(default=None)) -> None:
    """
    Refuse a request that lacks the configured shared secret.

    Parameters
    ----------
    x_api_token : str | None
        Value of the X-API-Token request header, if any.

    Raises
    ------
    HTTPException
        401 if a secret is configured and the header is missing or does
        not match it.
    """
    expected = os.environ.get(TOKEN_VARIABLE, "")
    if not expected:
        return
    # compare_digest takes the same time however much of the value is
    # right, so the secret cannot be guessed one character at a time.
    if x_api_token is None or not hmac.compare_digest(
        x_api_token.encode("utf-8"), expected.encode("utf-8")
    ):
        raise HTTPException(
            status_code=401,
            detail="Missing or invalid API token.",
        )
