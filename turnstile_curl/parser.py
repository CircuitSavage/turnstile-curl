"""Extract Cloudflare Turnstile parameters from a fetched HTML/JS page.

curl_cffi forges the TLS/JA3 handshake but runs no JavaScript, so a Turnstile
widget is still present in the returned markup as either an explicit-render
container (``<div class="cf-turnstile" data-sitekey="0x...">``) or a
``turnstile.render(el, {sitekey: "0x..."})`` call. This module reads both.
"""

import re
from dataclasses import dataclass
from typing import Optional

from .errors import SitekeyNotFound

# Cloudflare sitekeys start with "0x" and are ~24 chars; keep the class wide
# enough to match real keys without swallowing surrounding markup.
_SITEKEY_RE = re.compile(r"""["']?(0x[A-Za-z0-9_-]{8,})["']?""")

# data-<name>="value" attribute reader for the explicit-render container.
_DATA_ATTR = r"""data-{name}\s*=\s*["']([^"']*)["']"""

# key: "value" reader for the turnstile.render(...) options object.
_JS_OPT = r"""["']?{name}["']?\s*:\s*["']([^"']*)["']"""

# Turnstile accepts an action of up to 32 characters from this set. Anything
# else the page calls "action" (a URL in an AJAX config, a Stimulus
# data-action) is not a widget action, and sending it fails the solve.
_VALID_ACTION = re.compile(r"^[A-Za-z0-9_-]{1,32}$")

# Peak task names. The API takes "turnstiletask" only with a proxy; a solve
# with no proxy must use the proxyless task or Peak answers HTTP 400
# "Missing required fields: sitekey, url, proxy".
TASK_TURNSTILE = "turnstiletask"
TASK_TURNSTILE_PROXYLESS = "turnstiletaskproxyless"


@dataclass
class TurnstileChallenge:
    """Everything Peak needs to solve one Turnstile widget.

    ``sitekey`` and ``url`` are required by the Peak API. ``cdata``,
    ``action`` and ``pagedata`` are optional and only present on some
    managed / enterprise widgets; pass them through when they exist.
    """

    sitekey: str
    url: str
    cdata: Optional[str] = None
    action: Optional[str] = None
    pagedata: Optional[str] = None

    def to_peak_body(
        self, proxy: Optional[str] = None, app_id: Optional[str] = None
    ) -> dict:
        """Build the JSON body for ``POST https://api.peak.fo/solve``.

        ``app_id`` is optional. When set it is sent as ``appId`` so Peak
        credits that app with revenue share on the solve; it does not change
        the solve itself. When unset the body is unchanged.

        The task follows the proxy: ``turnstiletask`` with one,
        ``turnstiletaskproxyless`` without.
        """
        body = {
            "task_type": TASK_TURNSTILE if proxy else TASK_TURNSTILE_PROXYLESS,
            "sitekey": self.sitekey,
            "url": self.url,
        }
        if self.cdata:
            body["cdata"] = self.cdata
        if self.action and _VALID_ACTION.match(self.action):
            body["action"] = self.action
        if self.pagedata:
            body["pagedata"] = self.pagedata
        if proxy:
            body["proxy"] = proxy
        if app_id:
            body["appId"] = app_id
        return body


def _first(*patterns, html):
    """Return the first capturing-group hit across the given patterns."""
    for pat in patterns:
        m = re.search(pat, html, re.IGNORECASE)
        if m:
            return m.group(1)
    return None


def find_sitekey(html: str) -> Optional[str]:
    """Return the Turnstile sitekey in ``html`` or ``None``.

    Looks for the ``data-sitekey`` attribute first (explicit render), then a
    ``sitekey: "0x..."`` option inside a ``turnstile.render`` call.
    """
    key = _first(_DATA_ATTR.format(name="sitekey"), html=html)
    if key and key.startswith("0x"):
        return key
    m = _SITEKEY_RE.search(html)
    return m.group(1) if m else None


def parse_challenge(html: str, url: str) -> TurnstileChallenge:
    """Parse a Turnstile challenge out of a page.

    Raises :class:`SitekeyNotFound` when no sitekey is present.
    """
    sitekey = find_sitekey(html)
    if not sitekey:
        raise SitekeyNotFound(
            "No Turnstile sitekey found in the page. The widget may be "
            "injected by JavaScript (curl_cffi runs none), or the URL is not "
            "Turnstile-protected. Fetch the widget endpoint directly or pass "
            "the sitekey explicitly."
        )
    cdata = _first(
        _DATA_ATTR.format(name="cdata"),
        _JS_OPT.format(name="cData"),
        _JS_OPT.format(name="cdata"),
        html=html,
    )
    action = _first(
        _DATA_ATTR.format(name="action"),
        _JS_OPT.format(name="action"),
        html=html,
    )
    if action and not _VALID_ACTION.match(action):
        action = None
    pagedata = _first(
        _DATA_ATTR.format(name="pagedata"),
        _JS_OPT.format(name="pagedata"),
        _JS_OPT.format(name="chlPageData"),
        html=html,
    )
    return TurnstileChallenge(
        sitekey=sitekey,
        url=url,
        cdata=cdata,
        action=action,
        pagedata=pagedata,
    )
