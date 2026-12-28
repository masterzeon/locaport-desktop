# Loca-Port

Loca-Port is a free, open-source desktop app for testing location changes on an iPhone. Connect over USB or Wi-Fi, choose a point or play a route, and check the result in Maps. The controls open in your browser on the same computer.

This independent fork of GeoPort runs without an account, activation server or subscription. See [credits and changes](NOTICE.md) for the original authors and source.

## Get started

Choose a [published release](https://github.com/masterzeon/locaport-desktop/releases) for your computer. If a package is unavailable, [run from source](#run-from-source).

| Computer | Download | Start Loca-Port |
| --- | --- | --- |
| Mac with Apple silicon | `arm` DMG | Open the DMG, drag Loca-Port to Applications, then open it. |
| Mac with Intel processor | `x86` DMG | Use the Intel DMG and follow the same steps. |
| Windows x64 | `Windows` EXE | Run the executable. |
| Ubuntu x64 | `ubuntu` ZIP | Extract the entire ZIP. From the extraction directory run `./Loca-Port/Loca-Port`. |

On macOS you can also download the `arm64` or `x64` app ZIP for your processor. Extract it with Finder and move the app to Applications. Choose one download per computer. See [what changed](CHANGELOG.md).

The Mac builds are ad hoc signed without Apple notarization. The Windows EXE is unsigned. You may see a security warning. Verify the download against the release's `SHA256SUMS.txt` and review the [installation FAQ](FAQ.md#why-does-my-computer-warn-me-about-the-download) before opening it.

Loca-Port opens [127.0.0.1:54321](http://127.0.0.1:54321) in your browser. Keep the app running while you use the page.

## Connect by USB

1. Unlock your iPhone and connect it with a USB data cable. Accept **Trust This Computer** if prompted.
2. On iOS 16 or newer, enable **Settings → Privacy & Security → Developer Mode**. Follow any restart and confirmation prompts.
3. In Loca-Port, select **Refresh**, choose the **USB** entry and click **Connect Device**.
4. Wait for **Connected** and the message that the location service is ready. The first connection may need internet access to download a developer image.

## Simulate a location

1. Double-click the map, enter coordinates such as `40.7128, -74.0060`, or enter a place name and click **Search**.
2. Click **Simulate Location**. Open Maps on your iPhone and check your current location. Try a second point to confirm that the phone follows the change.
3. To try a route, use **Draw Track** or load a GPX track, choose **Select Speed**, then **GPX Playback**.
4. Click **Stop Location** and confirm that Maps returns to your actual location. Choose **Disconnect**, then **Exit** to close the local server.

Closing the browser tab alone leaves the app running. If the connection drops during simulation, reconnect and click **Stop Location**.

## Connect over Wi-Fi

Keep the computer and phone on the same local network. On macOS, allow local network access for Loca-Port or the app launching it. If the phone already appears under **Wi-Fi**, skip setup.

1. Disconnect any active location session. Plug the unlocked iPhone into a trusted computer and select **Refresh → USB**.
2. Before clicking **Connect Device**, click **Set up Wi-Fi** and confirm. This enables wireless connections on the phone and requests developer pairing on iOS 17 and newer.
3. Unplug the cable, wait a few seconds, click **Refresh** and select **Wi-Fi**. Click **Connect Device** and look for **Wi-Fi** in the ready message.
4. [Simulate a location](#simulate-a-location) with the cable disconnected.

See [troubleshooting](FAQ.md) for missing devices, Local Network permissions, manual pairing addresses and disabled controls.

## Run from source

Install [uv](https://docs.astral.sh/uv/), then run these commands in a terminal. If you already downloaded and extracted the source ZIP, open its folder in a terminal and run only the last command.

```sh
git clone https://github.com/masterzeon/locaport-desktop.git
cd locaport-desktop
uv run --python 3.12 --with-requirements requirements.txt python src/main.py
```

Use `--no-browser` after `src/main.py` to open the page yourself or `--port 54322` to use a different port. Run only one copy against a phone at a time.

## Network use

The server listens on this computer's loopback interface. The browser loads scripts, styles and map tiles from external providers. Place searches and routing may send queries or coordinates to those services. Fuel Mode requests prices when used. Device setup may download developer images.

## Development and license

- [Install the commit hooks and run the tests](docs/development.md)
- [Build desktop packages and prepare a release](docs/releases.md)

Modified 2026-12-27 under the [GNU GPLv3](LICENSE). Based on GeoPort by davesc63 and contributors. You may redistribute and modify this software under the license. It comes without warranty.
