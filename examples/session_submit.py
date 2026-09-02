"""Solve the challenge and resubmit the login form on the same session.

The session keeps curl_cffi's browser TLS/JA3 fingerprint the whole way
through, so the authenticated response and cookies land on a session that
still looks like a real browser.

Run:
    pip install turnstile-curl curl_cffi
    export PEAK_API_KEY=pk_your_api_key
    python session_submit.py
"""

import os

from turnstile_curl import TurnstileSession

URL = "https://your-protected-target.example/login"

with TurnstileSession(
    api_key=os.environ.get("PEAK_API_KEY", "pk_your_api_key"),
    impersonate="chrome",
    # proxy="http://user:pass@ip:port",  # optional; used for fetch + solve
) as session:
    # Option A: just get the token and drive the request yourself.
    token = session.solve(URL)
    print("token:", token)

    # Option B: let the session inject the token and resubmit the form.
    resp = session.solve_and_submit(
        URL,
        submit_url="https://your-protected-target.example/verify",
        data={"username": "demo", "password": "demo"},
    )
    print("status:", resp.status_code)
    print("body:", resp.text[:200])
