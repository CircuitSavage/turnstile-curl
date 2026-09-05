"""Fetch a Turnstile-protected page and get a solved token.

Run:
    pip install turnstile-curl curl_cffi
    export PEAK_API_KEY=pk_your_api_key   # Windows: set PEAK_API_KEY=pk_your_api_key
    python basic_solve.py https://your-protected-target.example/login
"""

import os
import sys

from turnstile_curl import solve

url = sys.argv[1] if len(sys.argv) > 1 else "https://your-protected-target.example/login"

# Reads PEAK_API_KEY from the environment. Free key at https://peak.fo
#.
# Optional: set PEAK_APP_ID (or pass app_id=) to earn revenue share on solves.
# See https://peak.fo/earn. It does not change the solve result.
token = solve(url, api_key=os.environ.get("PEAK_API_KEY", "pk_your_api_key"))

print("cf-turnstile-response token:")
print(token)
# Send this as the `cf-turnstile-response` form field on your next request.
