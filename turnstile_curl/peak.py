"""Client for the Peak solving API (https://peak.fo)."""

import os
from typing import Optional

from . import transport
from .errors import MissingAPIKey, PeakAPIError
from .parser import TurnstileChallenge

PEAK_SOLVE_URL = "https://api.peak.fo/solve"


def resolve_api_key(api_key: Optional[str] = None) -> str:
    """Return an explicit key, else ``PEAK_API_KEY`` from the environment."""
    key = api_key or os.environ.get("PEAK_API_KEY")
    if not key:
        raise MissingAPIKey(
            "No Peak API key. Pass api_key=... or set the PEAK_API_KEY "
            "environment variable. Get a free key at "
            "https://peak.fo."
        )
    return key


class PeakClient:
    """Thin wrapper over ``POST https://api.peak.fo/solve``."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        endpoint: str = PEAK_SOLVE_URL,
        timeout: int = 120,
    ):
        self.api_key = resolve_api_key(api_key)
        self.endpoint = endpoint
        self.timeout = timeout

    def solve(
        self, challenge: TurnstileChallenge, *, proxy: Optional[str] = None
    ) -> str:
        """Solve one Turnstile challenge and return the token string.

        Raises :class:`PeakAPIError` on a failure response.
        """
        headers = {
            "X-API-Key": self.api_key,
            "Content-Type": "application/json",
        }
        body = challenge.to_peak_body(proxy=proxy)
        status, data = transport.post_json(
            self.endpoint, body, headers, timeout=self.timeout
        )
        return self._extract_token(status, data)

    def solve_turnstile(
        self,
        sitekey: str,
        url: str,
        *,
        proxy: Optional[str] = None,
        cdata: Optional[str] = None,
        action: Optional[str] = None,
        pagedata: Optional[str] = None,
    ) -> str:
        """Solve from raw parameters when you already have the sitekey."""
        challenge = TurnstileChallenge(
            sitekey=sitekey,
            url=url,
            cdata=cdata,
            action=action,
            pagedata=pagedata,
        )
        return self.solve(challenge, proxy=proxy)

    @staticmethod
    def _extract_token(status: int, data: dict) -> str:
        if not isinstance(data, dict):
            raise PeakAPIError(
                "Unexpected response from Peak", status_code=status, payload=data
            )
        if data.get("success"):
            token = (data.get("data") or {}).get("token")
            if token:
                return token
            raise PeakAPIError(
                "Peak reported success but returned no token",
                status_code=status,
                payload=data,
            )
        raise PeakAPIError(
            data.get("error") or "Peak returned an unsuccessful response",
            status_code=status,
            payload=data,
        )
