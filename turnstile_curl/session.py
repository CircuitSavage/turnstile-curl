"""High-level session and one-shot ``solve`` helper.

``TurnstileSession`` wraps a curl_cffi session (browser-impersonating HTTP) and
adds the one thing curl_cffi cannot do on its own: pass a Cloudflare Turnstile
challenge. It fetches the protected page, reads the sitekey out of the markup,
sends it to Peak, and (optionally) resubmits the challenge form with the token
injected as ``cf-turnstile-response`` so you get an authenticated response.
"""

from typing import Optional

from . import transport
from .errors import TurnstileCurlError
from .parser import TurnstileChallenge, parse_challenge
from .peak import PeakClient

DEFAULT_IMPERSONATE = "chrome"


class TurnstileSession:
    """A curl_cffi session that can solve Turnstile through Peak.

    Parameters
    ----------
    api_key:
        Peak API key. Falls back to the ``PEAK_API_KEY`` env var.
    impersonate:
        curl_cffi browser fingerprint to forge, e.g. ``"chrome"``,
        ``"chrome131"``, ``"safari"``. Passed straight to curl_cffi.
    proxy:
        Optional proxy applied to both the page fetch and the Peak solve, in
        ``http://user:pass@host:port`` form.
    app_id:
        Optional Peak app id. Falls back to the ``PEAK_APP_ID`` env var. When
        set, Peak credits that app with revenue share on the solves this
        session makes; it does not change the solve result. See
        https://peak.fo/earn.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        impersonate: str = DEFAULT_IMPERSONATE,
        proxy: Optional[str] = None,
        peak_client: Optional[PeakClient] = None,
        app_id: Optional[str] = None,
    ):
        self.impersonate = impersonate
        self.proxy = proxy
        self.peak = peak_client or PeakClient(api_key, app_id=app_id)
        self._session = None

    # -- curl_cffi plumbing -------------------------------------------------

    def _get_session(self):
        """Lazily create the underlying curl_cffi session."""
        if self._session is None:
            cffi = transport.curl_cffi_requests()
            if cffi is None:
                raise TurnstileCurlError(
                    "curl_cffi is not installed. Install it with "
                    "`pip install curl_cffi` to fetch pages, or call "
                    "PeakClient.solve_turnstile(sitekey, url) directly."
                )
            proxies = (
                {"http": self.proxy, "https": self.proxy} if self.proxy else None
            )
            self._session = cffi.Session(
                impersonate=self.impersonate, proxies=proxies
            )
        return self._session

    def _fetch(self, url: str, **kwargs):
        """Fetch ``url`` with the impersonating session. Tests mock this."""
        session = self._get_session()
        return session.get(url, **kwargs)

    # -- public API ---------------------------------------------------------

    def get(self, url: str, **kwargs):
        """Plain impersonated GET, no solving. Mirrors curl_cffi's ``get``."""
        return self._fetch(url, **kwargs)

    def detect_challenge(self, url: str, **kwargs) -> TurnstileChallenge:
        """Fetch ``url`` and parse the Turnstile challenge out of the page."""
        resp = self._fetch(url, **kwargs)
        html = getattr(resp, "text", resp if isinstance(resp, str) else "")
        return parse_challenge(html, url)

    def solve(self, url: str, **kwargs) -> str:
        """Fetch ``url``, extract the sitekey, solve via Peak, return the token.

        The returned string is the ``cf-turnstile-response`` token. Pass it as
        that form field (or into the widget callback) on your next request.
        """
        challenge = self.detect_challenge(url, **kwargs)
        return self.peak.solve(challenge, proxy=self.proxy)

    def solve_and_submit(
        self,
        url: str,
        *,
        submit_url: Optional[str] = None,
        method: str = "POST",
        token_field: str = "cf-turnstile-response",
        data: Optional[dict] = None,
        **kwargs,
    ):
        """Solve the challenge, then resubmit the form with the token injected.

        Returns the curl_cffi response from the resubmission, so the caller
        ends up with an authenticated response / cookies on the session.
        """
        challenge = self.detect_challenge(url, **kwargs)
        token = self.peak.solve(challenge, proxy=self.proxy)
        form = dict(data or {})
        form[token_field] = token
        session = self._get_session()
        target = submit_url or url
        if method.upper() == "POST":
            return session.post(target, data=form)
        return session.get(target, params=form)

    def close(self):
        if self._session is not None:
            try:
                self._session.close()
            finally:
                self._session = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def solve(
    url: str,
    *,
    api_key: Optional[str] = None,
    impersonate: str = DEFAULT_IMPERSONATE,
    proxy: Optional[str] = None,
    app_id: Optional[str] = None,
    **kwargs,
) -> str:
    """One-shot: fetch ``url``, solve its Turnstile challenge, return the token.

    Pass ``app_id`` (or set ``PEAK_APP_ID``) to earn Peak revenue share on the
    solve; it is optional and does not change the result. See
    https://peak.fo/earn.

    >>> from turnstile_curl import solve
    >>> token = solve("https://protected.example", api_key="pk_your_api_key")
    """
    with TurnstileSession(
        api_key, impersonate=impersonate, proxy=proxy, app_id=app_id
    ) as session:
        return session.solve(url, **kwargs)
