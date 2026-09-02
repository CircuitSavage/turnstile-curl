"""Exceptions raised by turnstile-curl."""


class TurnstileCurlError(Exception):
    """Base class for every error this package raises."""


class SitekeyNotFound(TurnstileCurlError):
    """The page HTML did not contain a Turnstile sitekey.

    Usually means the URL was not actually protected by Turnstile, or the
    widget is injected by JavaScript that curl_cffi never runs. In the second
    case, fetch the endpoint that returns the widget markup directly, or pass
    the sitekey to ``solve()`` yourself.
    """


class PeakAPIError(TurnstileCurlError):
    """Peak returned ``success: false`` or an unexpected payload."""

    def __init__(self, message, *, status_code=None, payload=None):
        super().__init__(message)
        self.status_code = status_code
        self.payload = payload


class MissingAPIKey(TurnstileCurlError):
    """No Peak API key was passed and ``PEAK_API_KEY`` is not set."""
