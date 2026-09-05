"""turnstile-curl: solve Cloudflare Turnstile for curl_cffi, no browser.

curl_cffi forges a real browser's TLS/JA3 handshake but runs no JavaScript, so
managed / Turnstile-protected pages hand it an interstitial or a 403. This
package bridges that last gap: it reads the sitekey out of the page and solves
the challenge through the Peak API (https://peak.fo), keeping curl_cffi's speed.
"""

from .errors import (
    MissingAPIKey,
    PeakAPIError,
    SitekeyNotFound,
    TurnstileCurlError,
)
from .parser import TurnstileChallenge, find_sitekey, parse_challenge
from .peak import PEAK_SOLVE_URL, PeakClient
from .session import TurnstileSession, solve

__version__ = "0.2.0"

__all__ = [
    "TurnstileSession",
    "solve",
    "PeakClient",
    "TurnstileChallenge",
    "parse_challenge",
    "find_sitekey",
    "PEAK_SOLVE_URL",
    "TurnstileCurlError",
    "SitekeyNotFound",
    "PeakAPIError",
    "MissingAPIKey",
    "__version__",
]
