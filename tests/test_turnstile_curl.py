"""Tests for turnstile-curl.

These run WITHOUT curl_cffi installed: the page fetch and the Peak HTTP call
are both mocked. Run with:

    python -m unittest discover -s tests -v
"""

import os
import unittest
from unittest import mock

from turnstile_curl import (
    PeakClient,
    TurnstileChallenge,
    TurnstileSession,
    find_sitekey,
    parse_challenge,
    solve,
)
from turnstile_curl.errors import PeakAPIError, SitekeyNotFound

# Sample page as curl_cffi would return it: real TLS handshake, no JS run, so
# the widget markup is present with the sitekey in a data attribute.
SAMPLE_HTML = """
<!doctype html>
<html><head><title>Login</title></head>
<body>
  <form action="/verify" method="POST">
    <input name="user" value="">
    <div class="cf-turnstile"
         data-sitekey="0x4AAAAAAADnPIDROrmt1Wwj"
         data-action="login"
         data-cdata="session-blob-123"></div>
    <button type="submit">Sign in</button>
  </form>
</body></html>
"""

# A second shape: the widget is created by an explicit turnstile.render() call.
SAMPLE_JS_HTML = """
<script>
  turnstile.render('#box', {
    sitekey: "0x4AAAAAAABkMYinukE8nzY",
    action: "signup",
    chlPageData: "PAGE_DATA_BLOB"
  });
</script>
"""

PEAK_SUCCESS = {"success": True, "data": {"token": "XXXX.TEST"}}


class FakeResponse:
    """Stand-in for a curl_cffi response object."""

    def __init__(self, text, status_code=403):
        self.text = text
        self.status_code = status_code


class SitekeyExtractionTests(unittest.TestCase):
    def test_find_sitekey_from_data_attribute(self):
        self.assertEqual(
            find_sitekey(SAMPLE_HTML), "0x4AAAAAAADnPIDROrmt1Wwj"
        )

    def test_find_sitekey_from_render_call(self):
        self.assertEqual(
            find_sitekey(SAMPLE_JS_HTML), "0x4AAAAAAABkMYinukE8nzY"
        )

    def test_parse_challenge_pulls_optional_fields(self):
        ch = parse_challenge(SAMPLE_HTML, "https://target.example/login")
        self.assertEqual(ch.sitekey, "0x4AAAAAAADnPIDROrmt1Wwj")
        self.assertEqual(ch.url, "https://target.example/login")
        self.assertEqual(ch.action, "login")
        self.assertEqual(ch.cdata, "session-blob-123")

    def test_parse_challenge_reads_js_options(self):
        ch = parse_challenge(SAMPLE_JS_HTML, "https://target.example/signup")
        self.assertEqual(ch.sitekey, "0x4AAAAAAABkMYinukE8nzY")
        self.assertEqual(ch.action, "signup")
        self.assertEqual(ch.pagedata, "PAGE_DATA_BLOB")

    def test_missing_sitekey_raises(self):
        with self.assertRaises(SitekeyNotFound):
            parse_challenge("<html>no widget here</html>", "https://x.example")


class PeakBodyTests(unittest.TestCase):
    def test_body_matches_peak_contract(self):
        ch = TurnstileChallenge(
            sitekey="0x4AAAAAAADnPIDROrmt1Wwj",
            url="https://target.example/login",
            action="login",
            cdata="session-blob-123",
        )
        body = ch.to_peak_body()
        self.assertEqual(body["task_type"], "turnstiletaskproxyless")
        self.assertEqual(body["sitekey"], "0x4AAAAAAADnPIDROrmt1Wwj")
        self.assertEqual(body["url"], "https://target.example/login")
        self.assertEqual(body["action"], "login")
        self.assertEqual(body["cdata"], "session-blob-123")
        self.assertNotIn("proxy", body)

    def test_proxy_included_when_given(self):
        ch = TurnstileChallenge(sitekey="0x1", url="https://x.example")
        body = ch.to_peak_body(proxy="http://u:p@1.2.3.4:8000")
        self.assertEqual(body["proxy"], "http://u:p@1.2.3.4:8000")
        self.assertEqual(body["task_type"], "turnstiletask")

    def test_no_proxy_uses_proxyless_task(self):
        """Peak rejects turnstiletask without a proxy (HTTP 400)."""
        ch = TurnstileChallenge(sitekey="0x1", url="https://x.example")
        body = ch.to_peak_body()
        self.assertEqual(body["task_type"], "turnstiletaskproxyless")
        self.assertNotIn("proxy", body)

    def test_url_shaped_action_is_dropped(self):
        """A JS `action: "/path"` is an AJAX target, not a widget action."""
        html = (
            '<form action="/login?x=1" method="POST">'
            '<div class="cf-turnstile" data-sitekey="0x4AAAAAAADnPIDROrmt1Wwj">'
            "</div></form>"
            '<script>post({action: "/api/submit?step=2"})</script>'
        )
        ch = parse_challenge(html, "https://x.example")
        self.assertIsNone(ch.action)
        self.assertNotIn("action", ch.to_peak_body())

    def test_stimulus_data_action_is_dropped(self):
        html = (
            '<button data-action="click->form#submit">Go</button>'
            '<div class="cf-turnstile" data-sitekey="0x4AAAAAAADnPIDROrmt1Wwj"></div>'
        )
        self.assertIsNone(parse_challenge(html, "https://x.example").action)

    def test_explicit_bad_action_is_not_sent(self):
        ch = TurnstileChallenge(
            sitekey="0x1", url="https://x.example", action="/not/an/action"
        )
        self.assertNotIn("action", ch.to_peak_body())

    def test_app_id_included_when_given(self):
        ch = TurnstileChallenge(sitekey="0x1", url="https://x.example")
        body = ch.to_peak_body(app_id="app_abc123")
        self.assertEqual(body["appId"], "app_abc123")

    def test_app_id_absent_when_unset(self):
        ch = TurnstileChallenge(sitekey="0x1", url="https://x.example")
        self.assertNotIn("appId", ch.to_peak_body())


class PeakClientTests(unittest.TestCase):
    def test_solve_calls_peak_with_right_body_and_returns_token(self):
        ch = parse_challenge(SAMPLE_HTML, "https://target.example/login")
        client = PeakClient(api_key="pk_test_key")

        with mock.patch("turnstile_curl.peak.transport.post_json") as post:
            post.return_value = (200, PEAK_SUCCESS)
            token = client.solve(ch)

        self.assertEqual(token, "XXXX.TEST")
        post.assert_called_once()
        args, kwargs = post.call_args
        endpoint, body, headers = args[0], args[1], args[2]
        self.assertEqual(endpoint, "https://api.peak.fo/solve")
        self.assertEqual(body["task_type"], "turnstiletaskproxyless")
        self.assertEqual(body["sitekey"], "0x4AAAAAAADnPIDROrmt1Wwj")
        self.assertEqual(body["url"], "https://target.example/login")
        self.assertEqual(headers["X-API-Key"], "pk_test_key")
        self.assertEqual(headers["Content-Type"], "application/json")

    def test_app_id_param_reaches_payload(self):
        ch = parse_challenge(SAMPLE_HTML, "https://target.example/login")
        client = PeakClient(api_key="pk_test_key", app_id="app_abc123")
        with mock.patch("turnstile_curl.peak.transport.post_json") as post:
            post.return_value = (200, PEAK_SUCCESS)
            client.solve(ch)
        body = post.call_args.args[1]
        self.assertEqual(body["appId"], "app_abc123")

    def test_app_id_absent_from_payload_when_unset(self):
        ch = parse_challenge(SAMPLE_HTML, "https://target.example/login")
        with mock.patch.dict("os.environ", {}, clear=False):
            os.environ.pop("PEAK_APP_ID", None)
            client = PeakClient(api_key="pk_test_key")
            with mock.patch("turnstile_curl.peak.transport.post_json") as post:
                post.return_value = (200, PEAK_SUCCESS)
                client.solve(ch)
        body = post.call_args.args[1]
        self.assertNotIn("appId", body)

    def test_app_id_falls_back_to_env(self):
        ch = parse_challenge(SAMPLE_HTML, "https://target.example/login")
        with mock.patch.dict(
            "os.environ", {"PEAK_APP_ID": "app_from_env"}, clear=False
        ):
            client = PeakClient(api_key="pk_test_key")
            with mock.patch("turnstile_curl.peak.transport.post_json") as post:
                post.return_value = (200, PEAK_SUCCESS)
                client.solve(ch)
        body = post.call_args.args[1]
        self.assertEqual(body["appId"], "app_from_env")

    def test_failure_response_raises(self):
        client = PeakClient(api_key="pk_test_key")
        ch = TurnstileChallenge(sitekey="0x1", url="https://x.example")
        with mock.patch("turnstile_curl.peak.transport.post_json") as post:
            post.return_value = (200, {"success": False, "error": "bad sitekey"})
            with self.assertRaises(PeakAPIError) as cm:
                client.solve(ch)
        self.assertIn("bad sitekey", str(cm.exception))


class SessionTests(unittest.TestCase):
    """End to end with both network seams mocked (no curl_cffi needed)."""

    def test_solve_fetches_extracts_and_solves(self):
        session = TurnstileSession(api_key="pk_test_key")

        with mock.patch.object(
            session, "_fetch", return_value=FakeResponse(SAMPLE_HTML)
        ) as fetch, mock.patch(
            "turnstile_curl.peak.transport.post_json",
            return_value=(200, PEAK_SUCCESS),
        ) as post:
            token = session.solve("https://target.example/login")

        self.assertEqual(token, "XXXX.TEST")
        fetch.assert_called_once_with("https://target.example/login")
        body = post.call_args.args[1]
        self.assertEqual(body["sitekey"], "0x4AAAAAAADnPIDROrmt1Wwj")

    def test_detect_challenge_returns_parsed_fields(self):
        session = TurnstileSession(api_key="pk_test_key")
        with mock.patch.object(
            session, "_fetch", return_value=FakeResponse(SAMPLE_HTML)
        ):
            ch = session.detect_challenge("https://target.example/login")
        self.assertEqual(ch.sitekey, "0x4AAAAAAADnPIDROrmt1Wwj")
        self.assertEqual(ch.action, "login")

    def test_one_shot_solve_helper(self):
        with mock.patch.object(
            TurnstileSession,
            "_fetch",
            return_value=FakeResponse(SAMPLE_HTML),
        ), mock.patch(
            "turnstile_curl.peak.transport.post_json",
            return_value=(200, PEAK_SUCCESS),
        ):
            token = solve(
                "https://target.example/login", api_key="pk_test_key"
            )
        self.assertEqual(token, "XXXX.TEST")


if __name__ == "__main__":
    unittest.main(verbosity=2)
