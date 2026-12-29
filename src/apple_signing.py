"""Require verified HTTPS for developer image personalization."""

import asyncio
import plistlib
from contextlib import closing, contextmanager
from pathlib import Path

import requests
from pymobiledevice3.restore.tss import TSSRequest, TSSResponse
from pymobiledevice3.services import cryptexd, mobile_image_mounter

SIGNING_URL = "https://gs.apple.com/TSS/controller?action=2"
APPLE_ROOT = Path(__file__).with_name("apple-root.pem")


def _send(payload):
    # Apple uses its own root for this service. Do not change global trust,
    # let Requests add .netrc credentials or forward the body on a redirect.
    with closing(
        requests.post(
            SIGNING_URL,
            data=payload,
            headers={
                "Content-Type": 'text/xml; charset="utf-8"',
                "Cache-Control": "no-cache",
                "User-Agent": "InetURL/1.0",
                "Expect": "100-continue",
            },
            verify=str(APPLE_ROOT),
            auth=lambda request: request,
            allow_redirects=False,
            timeout=(5, 25),
            stream=True,
        )
    ) as response:
        if response.status_code != 200:
            raise ValueError("Signing service unavailable")
        data = bytearray()
        for chunk in response.iter_content(65536):
            if len(data) + len(chunk) > 4 * 1024 * 1024:
                raise ValueError("Oversized signing response")
            data.extend(chunk)
    status, delimiter, body = bytes(data).partition(b"REQUEST_STRING=")
    if not delimiter or b"MESSAGE=SUCCESS" not in status.split(b"&"):
        raise ValueError("Signing request refused")
    return TSSResponse(plistlib.loads(body))


class VerifiedRequest(TSSRequest):
    """Retain the library's request construction and ticket handling."""

    async def send_receive(self):
        return await asyncio.to_thread(_send, plistlib.dumps(self._request))


@contextmanager
def verified_signing():
    # 11.84.0 has no transport parameter. These services import TSSRequest
    # by name. Limit the substitution to the serialized mount operation.
    services = (cryptexd, mobile_image_mounter)
    if any(service.TSSRequest is not TSSRequest for service in services):
        raise RuntimeError("Unexpected developer image client")
    try:
        for service in services:
            service.TSSRequest = VerifiedRequest
        yield
    finally:
        for service in services:
            service.TSSRequest = TSSRequest
