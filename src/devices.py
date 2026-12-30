"""LocaPort device sessions. GPL-3.0, modified 2026-12-28. See NOTICE.md."""

import asyncio
import errno
import logging
import secrets
import sys
import threading
from contextlib import AsyncExitStack, aclosing, suppress

import requests
from pymobiledevice3.bonjour import is_multicast_blocked, probe_multicast
from pymobiledevice3.exceptions import (
    AlreadyMountedError,
    DeveloperModeIsNotEnabledError,
    PyMobileDevice3Exception,
    RemotePairingCompletedError,
)
from pymobiledevice3.lockdown import (
    create_using_mobdev2,
    create_using_usbmux,
    get_mobdev2_lockdowns,
)
from pymobiledevice3.remote.rsd_tunnel import PreferredRsdTunnel
from pymobiledevice3.remote.tunnel_service import (
    CoreDeviceTunnelProxy,
    RemotePairingLockdownService,
    get_remote_pairing_tunnel_services,
)
from pymobiledevice3.remote.userspace_tunnel import (
    REMOTEPAIRING_DEFAULT_PORT,
    TunnelProvider,
    UserspaceRsdTunnel,
)
from pymobiledevice3.services.amfi import AmfiService
from pymobiledevice3.services.cryptexd import CryptexdService
from pymobiledevice3.services.dvt.instruments.dvt_provider import DvtProvider
from pymobiledevice3.services.dvt.instruments.location_simulation import (
    LocationSimulation,
)
from pymobiledevice3.services.mobile_image_mounter import auto_mount
from pymobiledevice3.usbmux import list_devices

if __package__:
    from .apple_signing import verified_signing
else:
    from apple_signing import verified_signing

log = logging.getLogger("LocaPort")
TRANSPORT_ERRORS = (PyMobileDevice3Exception, OSError, EOFError)
WIFI_HELP = (
    "Unlock the phone, check that both devices are on the same LAN, "
    "or run Set up Wi-Fi over USB."
)


class SessionError(RuntimeError):
    """Only explicitly user-safe messages may cross the browser boundary."""


class SessionChanged(SessionError):
    pass


class DeviceSession:
    """Serialize device operations on the tunnel's event loop."""

    def __init__(self):
        self.host = None
        self.identifier = None
        self._wifi_addresses = {}
        self._last_setup = None
        self._loop = None
        self._thread = None
        self._start_lock = threading.Lock()
        self._commands = asyncio.Lock()
        self._stack = AsyncExitStack()
        self._simulator = None
        self._simulating = False
        self._session = None

    def call(
        self, operation, *args, timeout=30, session=None, check_session=False
    ):
        # Flask uses multiple threads. Per-request asyncio.run would
        # cancel the tunnel's background tasks as soon as Connect returned.
        with self._start_lock:
            if self._loop is None:
                self._loop = asyncio.new_event_loop()
                self._thread = threading.Thread(
                    target=self._loop.run_forever, daemon=True
                )
                self._thread.start()

        async def execute():
            async with self._commands:
                # A new connection may have replaced this tab's phone while
                # the command was waiting for the tunnel. Check under lock.
                if (
                    check_session or session is not None
                ) and session != self._session:
                    raise SessionChanged(
                        "The device session changed. Refresh and reconnect."
                    )
                async with asyncio.timeout(timeout):
                    return await operation(*args)

        future = asyncio.run_coroutine_threadsafe(execute(), self._loop)
        try:
            return future.result(timeout=timeout + 5)
        except TimeoutError:
            future.cancel()
            raise SessionError(
                "Device timed out. Unlock the phone and check the connection."
            ) from None

    def shutdown(self):
        if self._loop is None:
            return
        try:
            self.call(self.disconnect, timeout=10)
        except Exception as exc:
            log.warning("Session cleanup failed (%s)", type(exc).__name__)
        finally:
            self._loop.call_soon_threadsafe(self._loop.stop)
            self._thread.join(timeout=5)
            if not self._thread.is_alive():
                self._loop.close()
                self._loop = None

    async def _open(self, serial, transport, *, discovery=False):
        if transport == "Manual" and self.host:
            return await create_using_mobdev2(
                hostname=self.host, udid=serial or self.identifier
            )
        if transport == "Bonjour" and serial:
            return await create_using_mobdev2(
                hostname=self._wifi_addresses.get(serial), udid=serial
            )
        if not serial or transport not in ("USB", "Network"):
            raise SessionError("Select a connected device and try again.")
        phone = await create_using_usbmux(
            serial=serial,
            connection_type=transport,
            autopair=transport == "USB" and not discovery,
            pair_timeout=20,
        )
        if transport == "Network" and not phone.paired:
            await phone.close()
            raise SessionError(
                "Unlock the phone and try again. If needed, connect via "
                "USB and confirm Trust This Computer."
            )
        return phone

    async def setup_wifi(self, serial):
        """Enable wireless access only after explicit confirmation."""
        if self._simulator is not None:
            raise SessionError(
                "Disconnect the location session before setting up Wi-Fi."
            )
        async with await self._open(serial, "USB") as phone:
            if not phone.paired or phone.udid != serial:
                raise SessionError(
                    "Unlock the USB device and trust this computer first."
                )
            if not await phone.get_enable_wifi_connections():
                await phone.set_enable_wifi_connections(True)
                if not await phone.get_enable_wifi_connections():
                    raise SessionError(
                        "Wi-Fi setup failed. Check Wi-Fi sync in Finder."
                    )
            self._last_setup = serial
            # iOS 17+ can advertise developer services separately.
            # Use the trusted USB session to pair those services.
            if int(phone.product_version.split(".")[0]) >= 17:
                try:
                    service = await RemotePairingLockdownService.create(phone)
                    try:
                        with suppress(RemotePairingCompletedError):
                            await service.connect(autopair=True)
                    finally:
                        await service.close()
                except TRANSPORT_ERRORS as exc:
                    log.info(
                        "Remote pairing unavailable (%s)", type(exc).__name__
                    )
                    return {
                        "wifi": True,
                        "warning": (
                            "Wi-Fi sync is on, but developer pairing was "
                            "unavailable. Try Wi-Fi, or enable Developer "
                            "Mode and repeat setup over USB."
                        ),
                    }
        return {"wifi": True}

    async def discover(self):
        devices = {}
        self._wifi_addresses.clear()
        errors = []
        saw_device = False

        def add(phone, transport, serial=None):
            # Before USB trust is granted, only the mux may know the ID.
            serial = phone.udid or (serial if transport == "USB" else None)
            if not serial:
                return
            info = {
                "DeviceName": phone.short_info.get("DeviceName") or "iPhone",
                "ProductVersion": phone.product_version,
                "Identifier": serial,
                "ConnectionType": transport,
            }
            label = {"USB": "USB", "Manual": "Manual Wi-Fi"}.get(
                transport, "Wi-Fi"
            )
            entries = devices.setdefault(serial, {})
            if (
                label not in entries
                or transport == "Network"
                or entries[label][0]["ConnectionType"] == "Remote"
            ):
                entries[label] = [info]

        async def probe(serial, transport):
            nonlocal saw_device
            saw_device = True
            try:
                async with asyncio.timeout(22 if transport == "USB" else 5):
                    async with await self._open(
                        serial, transport, discovery=True
                    ) as phone:
                        add(phone, transport, serial)
            except (SessionError, *TRANSPORT_ERRORS) as exc:
                errors.append(type(exc).__name__)

        async def browse_wifi():
            async with aclosing(
                get_mobdev2_lockdowns(only_paired=True, timeout=2)
            ) as clients:
                async for address, phone in clients:
                    async with phone:
                        self._wifi_addresses[phone.udid] = address
                        add(phone, "Bonjour")

        async def browse_remote():
            services = await get_remote_pairing_tunnel_services(
                bonjour_timeout=2, first_address_only=True
            )
            async with AsyncExitStack() as stack:
                for service in services:
                    stack.push_async_callback(service.close)
                for service in services:
                    serial = service.remote_identifier
                    if not serial:
                        continue
                    peer = (service.handshake_info or {}).get(
                        "peerDeviceInfo", {}
                    )
                    info = {
                        "Identifier": serial,
                        "ConnectionType": "Remote",
                        "DeviceName": peer.get("name")
                        or peer.get("model")
                        or "Paired device",
                        "ProductVersion": peer.get("osVersion"),
                    }
                    devices.setdefault(serial, {}).setdefault("Wi-Fi", [info])

        async def browse_mux():
            candidates = await list_devices()
            await asyncio.gather(
                *(probe(dev.serial, dev.connection_type) for dev in candidates)
            )

        async def bounded(browse, seconds):
            try:
                async with asyncio.timeout(seconds):
                    await browse()
            except TRANSPORT_ERRORS as exc:
                errors.append(type(exc).__name__)

        # Keep other transports visible when a device sleeps.
        scans = [
            bounded(browse_mux, 24),
            bounded(browse_wifi, 6),
            bounded(browse_remote, 6),
        ]
        if self.host:
            scans.append(probe(self.identifier, "Manual"))
        await asyncio.gather(*scans)
        # macOS can supply a system pairing record by UDID even when the record
        # directory cannot be enumerated by a regular user.
        known = self.identifier or self._last_setup
        if known and not self.host and "Wi-Fi" not in devices.get(known, {}):
            await probe(known, "Bonjour")
        if not devices and not saw_device:
            # A sleeping phone, a VPN or an unreachable interface can all
            # produce an empty scan. Only report explicit access denials.
            with suppress(OSError):
                sent, failures = await probe_multicast()
                if is_multicast_blocked(sent, failures) and all(
                    isinstance(error, PermissionError)
                    or getattr(error, "errno", None)
                    in (errno.EACCES, errno.EPERM)
                    for error in failures
                ):
                    hint = (
                        "Check Local Network access for the app running "
                        "LocaPort in System Settings → Privacy & Security."
                        if sys.platform == "darwin"
                        else "Check multicast and LAN access, then refresh."
                    )
                    raise SessionError("Wi-Fi access was denied. " + hint)
        if errors:
            log.info("Device discovery encountered %s", ", ".join(errors))
        return devices

    async def enable_developer_mode(self, serial):
        async with await self._open(serial, "USB") as phone:
            self._check_identity(phone, serial)
            await AmfiService(phone).enable_developer_mode()

    @staticmethod
    def _check_identity(phone, serial):
        if not phone.udid or phone.udid.casefold() != serial.casefold():
            raise SessionError(
                "Device changed. Refresh and select your phone again."
            )

    async def _wireless_tunnel(self, stack, serial, transport, phone=None):
        if not serial:
            raise SessionError("Select a paired Wi-Fi device first.")
        if phone is not None and tuple(
            map(int, phone.product_version.split(".")[:2])
        ) >= (17, 4):
            # Letting the tunnel rediscover a serial would prefer USB when both
            # are present. Start the proxy on the exact wireless client we own.
            async def open_proxy():
                return TunnelProvider(
                    await CoreDeviceTunnelProxy.create(phone)
                )

            try:
                async with asyncio.timeout(20):
                    return await stack.enter_async_context(
                        UserspaceRsdTunnel(provider_factory=open_proxy)
                    )
            except TRANSPORT_ERRORS as exc:
                log.info(
                    "Wi-Fi proxy unavailable (%s), trying RemotePairing",
                    type(exc).__name__,
                )

        # iOS 17.0-17.3 has no CoreDeviceProxy. RemotePairing also works
        # independently of Wi-Fi sync when only the developer service appears.
        options = {}
        if transport == "Manual" and self.host:
            options["remotepairing_address"] = (
                self.host,
                REMOTEPAIRING_DEFAULT_PORT,
            )
        try:
            async with asyncio.timeout(20):
                return await stack.enter_async_context(
                    UserspaceRsdTunnel(
                        serial=serial, remotepairing=True, **options
                    )
                )
        except TRANSPORT_ERRORS as exc:
            log.info("Wireless tunnel failed (%s)", type(exc).__name__)
            raise SessionError(
                "Could not open the wireless developer tunnel. " + WIFI_HELP
            ) from None

    async def connect(self, serial, transport):
        await self.disconnect()
        async with AsyncExitStack() as stack:
            if transport == "Remote":
                phone = await self._wireless_tunnel(stack, serial, transport)
            else:
                phone = await stack.enter_async_context(
                    await self._open(serial, transport)
                )
            self._check_identity(phone, serial)
            version = phone.product_version
            major = int(version.split(".")[0])
            if major >= 16 and not await phone.get_developer_mode_status():
                raise DeveloperModeIsNotEnabledError()
            provider = phone
            if major >= 17 and transport == "USB":
                provider = await stack.enter_async_context(
                    PreferredRsdTunnel(serial=phone.udid)
                )
            elif major >= 17 and transport != "Remote":
                provider = await self._wireless_tunnel(
                    stack, phone.udid, transport, phone
                )
            self._check_identity(provider, serial)

            # Use the actual OS version. Newer DDI images are installed
            # through cryptexd. An already-mounted image is a valid session.
            try:
                with verified_signing(), suppress(AlreadyMountedError):
                    if major >= 27:
                        await CryptexdService(provider).auto_install_ddi()
                    else:
                        await auto_mount(provider)
            except requests.RequestException:
                raise SessionError(
                    "Developer image setup failed. Check your internet "
                    "connection and certificate settings, then retry."
                ) from None

            dvt = await stack.enter_async_context(DvtProvider(provider))
            simulator = await stack.enter_async_context(
                LocationSimulation(dvt)
            )
            self._stack = stack.pop_all()
            self._simulator = simulator
            # Qt WebEngine lowercases custom scheme response headers.
            # Lowercase hex preserves all 24 random bytes on the round trip.
            self._session = secrets.token_hex(24)
            return {
                "session": self._session,
                "connected": True,
                "ios_version": version,
                "transport": transport,
            }

    async def simulate(self, latitude, longitude):
        if self._simulator is None:
            raise SessionError(
                "Connect a device before simulating a location."
            )
        try:
            self._simulating = True
            await self._simulator.set(latitude, longitude)
        except BaseException:
            # A lost connection must not remain available for later commands.
            with suppress(Exception):
                await self.disconnect()
            raise

    async def clear(self):
        if self._simulator is None:
            raise SessionError(
                "No active device. Reconnect to clear the location."
            )
        await self._simulator.clear()
        self._simulating = False

    async def disconnect(self):
        try:
            if self._simulating:
                await self.clear()
        finally:
            self._session = None
            self._simulator = None
            self._simulating = False
            await self._stack.aclose()
