# Loca-Port troubleshooting

## Why does my computer warn me about the download?

The macOS packages have local ad hoc signatures. Apple has not notarized them. The Windows executable has no verified publisher signature. Download only from https://github.com/masterzeon/locaport-desktop/releases and check the file against SHA256SUMS.txt for that release.

Run one of these commands in the download directory, substituting your filename. Compare the entire SHA-256 value with the matching line in the release manifest.

- macOS — `shasum -a 256 Loca-Port-arm-v1.0.0.dmg`
- Windows PowerShell — `Get-FileHash .\Loca-Port-Windows-v1.0.0.exe -Algorithm SHA256`
- Ubuntu — `sha256sum Loca-Port-ubuntu-v1.0.0.zip`

If the values differ, stop and discard the download. A matching checksum helps check file integrity. It does not establish who published the file. If your computer blocks the app, review the warning and your device policy. You can also review and run the source. Do not disable system protections.

## The page does not open

Start Loca-Port first. Open http://127.0.0.1:54321 on the same computer. If you started it with a different port, use that port instead. Only one copy can listen on a port. Click Exit in the old copy or stop its terminal process, then relaunch.

The web interface uses external scripts, styles and map tiles. A blank map can mean a blocked download. If the controls are available, try entering numeric coordinates directly.

## The phone is missing over USB

Unlock the phone, use a USB data cable, accept Trust This Computer and click Refresh. Make sure the operating system detects the phone. Windows needs Apple device support and Linux needs a working usbmuxd service with device access.

On iOS 16 and newer, check Settings → Privacy & Security → Developer Mode. Follow the phone's restart and confirmation prompts.

## Why is the Wi-Fi entry missing?

Keep the phone awake and connected to the same local network as the computer. Guest networks, client isolation and some VPNs can prevent discovery.

On macOS, open System Settings → Privacy & Security → Local Network. Enable the app running the server. For the installed app, look for Loca-Port. When running from source, check the launching app, such as Visual Studio Code. Restart that app after changing access.

If needed, disconnect the location session, plug in the phone, trust the computer, select USB and click Set up Wi-Fi. Wait for confirmation, unplug the phone, wait a few seconds and click Refresh. If developer pairing failed, enable Developer Mode and repeat setup. iOS 17.0–17.3 requires developer pairing for the wireless tunnel.

If Bonjour discovery is unavailable but the phone is reachable, append `--wifihost 192.0.2.1` to the source startup command, replacing the example with the phone's address. Select Manual Wi-Fi. For an existing system pairing you can also supply `--udid` followed by the device identifier. A manual address still requires local network access and a trusted pairing.

## Connecting takes a long time

“Opening the location service” means Loca-Port is preparing the developer connection. First use may download and install a developer image. Keep the phone unlocked and check your internet connection. The connection attempt has a two-minute timeout. If it fails, read the status under Connect Device and try USB to isolate wireless issues.

## The app says Connected but Simulate Location is gray

Wait for the location service ready message. Double-click the map or enter a latitude and longitude such as `40.7128, -74.0060`. Latitude must be between -90 and 90 and longitude between -180 and 180. For a place name, click Search first. A valid pair enables Simulate Location when the device is ready.

## How do I stop simulation or switch connections?

Click Stop Location and verify the change in Maps. Disconnect closes the session and lets you select a different device or transport. If the connection drops, reconnect and click Stop Location. Exit shuts down the local server. Closing a tab alone leaves it running.

## What should I include in a bug report?

Include the Loca-Port footer version, desktop OS, iOS version, USB or Wi-Fi, steps to reproduce and the error message. Remove device identifiers, pairing records, private locations and other personal details before posting.
