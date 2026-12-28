"""Exercise both developer image clients without a phone or a network."""

import hashlib
import plistlib
import ssl
import unittest
from unittest.mock import Mock, patch

import requests
from pymobiledevice3.restore.tss import TSSRequest
from pymobiledevice3.services import cryptexd, mobile_image_mounter

from src import apple_signing as signing


class SigningTests(unittest.IsolatedAsyncioTestCase):
    def test_apple_root_matches_published_sha256(self):
        der = ssl.PEM_cert_to_DER_cert(signing.APPLE_ROOT.read_text())
        self.assertEqual(
            hashlib.sha256(der).hexdigest(),
            "b0b1730ecbc7ff4505142c49f1295e6eda6bcaed7e2c68c5be91b5a11001f024",
        )
        ssl.create_default_context(cafile=str(signing.APPLE_ROOT))

    async def test_both_personalization_clients_use_verified_transport(self):
        response = Mock(status_code=200)
        response.iter_content.return_value = [
            b"STATUS=0&MESSAGE=SUCCESS&REQUEST_STRING=",
            plistlib.dumps({"ApImg4Ticket": b"test"}),
        ]
        with patch("requests.post", return_value=response) as post:
            with signing.verified_signing():
                for module in (cryptexd, mobile_image_mounter):
                    ticket = await module.TSSRequest().send_receive()
                    self.assertEqual(ticket["ApImg4Ticket"], b"test")
            self.assertEqual(2, post.call_count)
            for call in post.call_args_list:
                self.assertEqual(
                    ("https://gs.apple.com/TSS/controller?action=2",),
                    call.args,
                )
                self.assertFalse(call.kwargs["allow_redirects"])
                self.assertEqual(
                    str(signing.APPLE_ROOT), call.kwargs["verify"]
                )
                self.assertIn("@UUID", plistlib.loads(call.kwargs["data"]))
        self.assertIs(cryptexd.TSSRequest, TSSRequest)
        self.assertIs(mobile_image_mounter.TSSRequest, TSSRequest)

    async def test_no_plaintext_fallback_on_error(self):
        with patch(
            "requests.post", side_effect=requests.exceptions.SSLError()
        ) as post:
            with self.assertRaises(requests.exceptions.SSLError):
                with signing.verified_signing():
                    await cryptexd.TSSRequest().send_receive()
            post.assert_called_once()
        self.assertIs(cryptexd.TSSRequest, TSSRequest)
        self.assertIs(mobile_image_mounter.TSSRequest, TSSRequest)
