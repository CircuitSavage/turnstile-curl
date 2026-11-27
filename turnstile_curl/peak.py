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


def resolve_app_id(app_id: Optional[str] = None) -> Optional[str]:
    """Return an explicit app id, else ``PEAK_APP_ID`` from the environment.

    Optional. When set, it is sent with each solve so Peak credits that app
    with revenue share; it never changes the solve result. Returns ``None``
    when neither is provided. See https://peak.fo/earn.
    """
    return app_id or os.environ.get("PEAK_APP_ID")


class PeakClient:
    """Thin wrapper over ``POST https://api.peak.fo/solve``."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        endpoint: str = PEAK_SOLVE_URL,
        timeout: int = 120,
        app_id: Optional[str] = None,
    ):
        self.api_key = resolve_api_key(api_key)
        self.endpoint = endpoint
        self.timeout = timeout
        # Optional revenue-share app id, falls back to PEAK_APP_ID. When None
        # the solve payload is unchanged. See https://peak.fo/earn.
        self.app_id = resolve_app_id(app_id)

    def solve(
        self, challenge: TurnstileChallenge, *, proxy: Optional[str] = None
    ) -> str:
        """Solve one Turnstile challenge and return the token string.

        Raises :class:`PeakAPIError` on a failure response.
        """
        headers = {
            "X-API-Key": self.api_key,
            "Content-Type": "application/json",
            # curl_cffi forges a full browser header set on its own and
            # ignores this value; the stdlib-urllib fallback (used when
            # curl_cffi is not installed) needs it; without it, Cloudflare
            # in front of api.peak.fo 403s the exact "Python-urllib/x.y"
            # default signature.
            "User-Agent": "turnstile-curl/0.2.2 (+https://github.com/CircuitSavage/turnstile-curl)",
        }
        body = challenge.to_peak_body(proxy=proxy, app_id=self.app_id)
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
