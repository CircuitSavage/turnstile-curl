"""HTTP transport helpers.

Everything that talks to the network goes through here so tests can mock a
single seam. curl_cffi is imported lazily: it is the recommended transport
(it forges a real browser TLS/JA3 fingerprint), but the Peak call also works
over stdlib ``urllib`` so the package and its tests run without it installed.
"""

import json
import urllib.error
import urllib.request
from typing import Optional


def curl_cffi_requests():
    """Return the ``curl_cffi.requests`` module, or ``None`` if not installed."""
    try:
        from curl_cffi import requests as cffi_requests
    except ImportError:
        return None
    return cffi_requests


def post_json(
    url: str,
    payload: dict,
    headers: dict,
    *,
    timeout: int = 30,
    proxy: Optional[str] = None,
) -> "tuple[int, dict]":
    """POST ``payload`` as JSON and return ``(status_code, parsed_json)``.

    Uses curl_cffi when available, otherwise stdlib urllib. This is the
    function tests patch to mock Peak's ``/solve`` response.
    """
    cffi = curl_cffi_requests()
    if cffi is not None:
        proxies = {"http": proxy, "https": proxy} if proxy else None
        resp = cffi.post(
            url, json=payload, headers=headers, timeout=timeout, proxies=proxies
        )
        try:
            data = resp.json()
        except Exception:
            data = {}
        return resp.status_code, data

    # stdlib fallback
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    if proxy:
        handler = urllib.request.ProxyHandler({"http": proxy, "https": proxy})
        opener = urllib.request.build_opener(handler)
    else:
        opener = urllib.request.build_opener()
    try:
        with opener.open(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            status = resp.status
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        status = exc.code
    try:
        data = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        data = {}
    return status, data
