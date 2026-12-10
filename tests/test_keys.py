from __future__ import annotations

import base64
import json
import os
import time
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from doeakland import keys


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


class EntitlementTests(unittest.TestCase):
    def setUp(self):
        self.private = Ed25519PrivateKey.generate()
        public = self.private.public_key().public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )
        self.env = patch.dict(os.environ, {keys.PUBLIC_KEY_ENV: base64.b64encode(public).decode()})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.machine = patch.object(keys, "installation_id", return_value="machine-test")
        self.machine.start()
        self.addCleanup(self.machine.stop)

    def token(self, **overrides):
        claims = {"product": "doeakland", "iat": int(time.time()) - 5,
                  "exp": int(time.time()) + 3600, "installation_id": "machine-test"}
        claims.update(overrides)
        payload = json.dumps(claims, separators=(",", ":"), sort_keys=True).encode()
        return b64url(payload) + "." + b64url(self.private.sign(payload))

    def test_accepts_valid_token(self):
        self.assertEqual(keys.verify_token(self.token())["product"], "doeakland")

    def test_rejects_other_product(self):
        with self.assertRaises(keys.EntitlementError):
            keys.verify_token(self.token(product="ziplang"))

    def test_rejects_expired_token(self):
        with self.assertRaises(keys.EntitlementError):
            keys.verify_token(self.token(exp=int(time.time()) - 1))

    def test_rejects_other_installation(self):
        with self.assertRaises(keys.EntitlementError):
            keys.verify_token(self.token(installation_id="another-machine"))

    def test_rejects_tampered_signature(self):
        token = self.token()
        payload, signature = token.split(".")
        altered = signature[:-1] + ("A" if signature[-1] != "A" else "B")
        with self.assertRaises(keys.EntitlementError):
            keys.verify_token(payload + "." + altered)


if __name__ == "__main__":
    unittest.main()
