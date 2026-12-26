import hashlib
import hmac
import json
import time
import unittest
from urllib.parse import urlencode

from app.config import Config
from app.api.miniapp import (
    _issue_session,
    _read_session,
    _verify_telegram_init_data,
)


class MiniAppAuthTests(unittest.TestCase):
    def setUp(self):
        Config.TELEGRAM_BOT_TOKEN = "test-telegram-token"
        Config.MINIAPP_SESSION_SECRET = "a-test-session-secret-that-is-at-least-32-characters"

    def _signed_init_data(self, auth_date=None):
        fields = {
            "auth_date": str(auth_date or int(time.time())),
            "query_id": "test-query",
            "user": json.dumps({"id": 123456, "username": "test_user"}, separators=(",", ":")),
        }
        check_string = "\n".join(f"{key}={value}" for key, value in sorted(fields.items()))
        secret = hmac.new(
            b"WebAppData", Config.TELEGRAM_BOT_TOKEN.encode(), hashlib.sha256
        ).digest()
        fields["hash"] = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
        return urlencode(fields)

    def test_valid_init_data_resolves_telegram_user(self):
        result = _verify_telegram_init_data(self._signed_init_data())
        self.assertEqual(result["telegram_id"], 123456)
        self.assertEqual(result["username"], "test_user")

    def test_tampered_init_data_is_rejected(self):
        signed = self._signed_init_data().replace("test_user", "other_user")
        with self.assertRaises(Exception):
            _verify_telegram_init_data(signed)

    def test_stale_init_data_is_rejected(self):
        stale = int(time.time()) - 1200
        with self.assertRaises(Exception):
            _verify_telegram_init_data(self._signed_init_data(stale))

    def test_session_token_round_trip(self):
        token = _issue_session(123456)
        self.assertEqual(_read_session(token), 123456)

    def test_modified_session_token_is_rejected(self):
        token = _issue_session(123456)
        with self.assertRaises(Exception):
            _read_session(token + "x")


if __name__ == "__main__":
    unittest.main()
