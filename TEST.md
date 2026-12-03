# Tests

The suite uses only the Python standard library (`unittest` + `unittest.mock`).
Both network seams are mocked, so **neither curl_cffi nor a live Peak API key is
required** to run it:

- The page fetch (`TurnstileSession._fetch`) is mocked to return sample HTML
  containing `data-sitekey="0x4AAAAAAADnPIDROrmt1Wwj"`.
- Peak's `POST https://api.peak.fo/solve` (`transport.post_json`) is mocked to
  return `{"success": true, "data": {"token": "XXXX.TEST"}}`.

## What is asserted

- The sitekey is extracted from both the `data-sitekey` container and a
  `turnstile.render({ sitekey: "0x..." })` call, plus optional
  `cData` / `action` / `pagedata`.
- Peak is called with the correct body
  (`task_type: "turnstiletaskproxyless"` with no proxy, `"turnstiletask"` with one; right `sitekey`, right `url`) and headers
  (`X-API-Key`, `Content-Type: application/json`) at `https://api.peak.fo/solve`.
- The returned token is `XXXX.TEST`.
- A `success: false` response raises `PeakAPIError`; a page with no sitekey
  raises `SitekeyNotFound`.

## Run

Python 3.12 is `python` on this machine.

```
cd turnstile-curl
python -m unittest discover -s tests -v
```

## Observed output (PASS)

```
test_body_matches_peak_contract (test_turnstile_curl.PeakBodyTests.test_body_matches_peak_contract) ... ok
test_proxy_included_when_given (test_turnstile_curl.PeakBodyTests.test_proxy_included_when_given) ... ok
test_failure_response_raises (test_turnstile_curl.PeakClientTests.test_failure_response_raises) ... ok
test_solve_calls_peak_with_right_body_and_returns_token (test_turnstile_curl.PeakClientTests.test_solve_calls_peak_with_right_body_and_returns_token) ... ok
test_detect_challenge_returns_parsed_fields (test_turnstile_curl.SessionTests.test_detect_challenge_returns_parsed_fields) ... ok
test_one_shot_solve_helper (test_turnstile_curl.SessionTests.test_one_shot_solve_helper) ... ok
test_solve_fetches_extracts_and_solves (test_turnstile_curl.SessionTests.test_solve_fetches_extracts_and_solves) ... ok
test_find_sitekey_from_data_attribute (test_turnstile_curl.SitekeyExtractionTests.test_find_sitekey_from_data_attribute) ... ok
test_find_sitekey_from_render_call (test_turnstile_curl.SitekeyExtractionTests.test_find_sitekey_from_render_call) ... ok
test_missing_sitekey_raises (test_turnstile_curl.SitekeyExtractionTests.test_missing_sitekey_raises) ... ok
test_parse_challenge_pulls_optional_fields (test_turnstile_curl.SitekeyExtractionTests.test_parse_challenge_pulls_optional_fields) ... ok
test_parse_challenge_reads_js_options (test_turnstile_curl.SitekeyExtractionTests.test_parse_challenge_reads_js_options) ... ok

----------------------------------------------------------------------
Ran 12 tests in 0.004s

OK
```

## Also verified without curl_cffi installed

The same 12 tests pass when the `curl_cffi` import is forced to fail (imports in
this package are lazy), confirming the library and its tests do not require it:

```
python -c "import builtins; _r=builtins.__import__; \
builtins.__import__=lambda n,*a,**k:(_ for _ in ()).throw(ImportError()) if n.startswith('curl_cffi') else _r(n,*a,**k); \
import unittest,sys; \
sys.exit(0 if unittest.TextTestRunner().run(unittest.TestLoader().discover('tests')).wasSuccessful() else 1)"
# -> Ran 12 tests ... OK
```
