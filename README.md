# LocaPort

LocaPort is a free, open-source desktop app for testing location changes on an iPhone. Connect over USB or Wi-Fi, choose a point or play a route, and check the result in Maps. The development build opens the map and controls in one desktop window.

This independent fork of GeoPort runs without an account, activation server or subscription. See [credits and changes](NOTICE.md) for the original authors and source.

## Privacy since the GeoPort fork

**No LocaPort release sends device telemetry to GeoPort.** Starting with v1.0.0, we removed the [original connection report](https://github.com/GeoPortApp/geoport-desktop/blob/16f33211afa070c7c07729519cd0b8d8488b384c/src/templates/map.html#L1892-L1915), which included the phone's identifier, name, iOS version and connection details. We also removed GeoPort's remote update checks and broadcast messages. LocaPort reads your computer's region setting locally without an IP geolocation lookup.

| Version | Additional protections |
| --- | --- |
| v1.1.0 | Bundled interface scripts and styles locally, reduced device details in logs and errors, and deferred USB pairing until you take action. Apple developer image signing uses verified HTTPS. |
| v1.1.1 | Added a desktop **Quit LocaPort** control so you can stop the local server and disconnect the phone even after closing the browser tab. |
| v1.1.2 · in development | The embedded window removes the local web server and restricts the renderer's online requests to map, address and route providers. Computer location is opt-in. Opening Fuel prices searches near that pin by default. |

**What still goes online?** Map providers see your IP address and the area you view. Online search, routing and fuel services receive the details needed for those features. Apple may receive device identifiers during developer image setup. In v1.1.0 and later, turn off **Settings → Search the map location automatically** to review each fuel search first. See [network use](#network-use) and the [security and privacy review](docs/security-privacy.md).

## Get started

Choose a [published release](https://github.com/masterzeon/locaport-desktop/releases) for your computer. If a package is unavailable, [run from source](#run-from-source).

| Computer | Download | Start LocaPort |
| --- | --- | --- |
| Mac with Apple silicon | `macos-arm64` DMG | Open the DMG, drag LocaPort to Applications, then open it. |
| Mac with Intel processor | `macos-x64` DMG | Use the Intel DMG and follow the same steps. |
| Windows x64 | `Windows` EXE | Run the executable. |
| Ubuntu x64 | `ubuntu` ZIP | Extract the entire ZIP. Run the executable inside the extracted folder and keep `_internal` beside it. |

On macOS you can also download the `arm64` or `x64` app ZIP for your processor. Extract it with Finder and move the app to Applications. Choose one download per computer. See [what changed](CHANGELOG.md).

**For the smallest Mac installation of the v1.1.2 preview, use the DMG.** It carries a compressed copy of the same app. Finder may show a larger file size than the space used on disk. The ZIP works on filesystems without Mac compression.

The Mac builds are ad hoc signed without Apple notarization. The Windows EXE is unsigned. You may see a security warning. Verify the download against the release's `SHA256SUMS.txt` and review the [installation FAQ](FAQ.md#why-does-my-computer-warn-me-about-the-download) before opening it.

If macOS shows **Data Access Blocked** at launch, leave access to other apps' data off. LocaPort does not need your browser profile or Full Disk Access. See [Mac privacy troubleshooting](FAQ.md#macos-shows-data-access-blocked).

### Desktop controls

The development version bundles the web interface and its rendering engine. Launch LocaPort to open the map directly. The app uses no local HTTP listener. Online maps and searches still require internet access. The current Mac development package requires macOS 14 or later.

- Minimize the main window to keep the session running. Restore it from the Dock, taskbar or tray icon where available.
- Export any saved locations or route before closing. **Exit**, **Quit LocaPort** and closing the main window all end the session and disconnect the phone.
- Help and license documents open inside LocaPort. External links open in your default browser.
- On first launch, choose **Use my location** and allow Location Services to start at this computer's position. Choose **Start with the world map** to skip the lookup. Change this later in **Settings → Use my location on startup**.
- Click the target above **+** for a fresh location. This places a pin without moving your iPhone. See [location troubleshooting](FAQ.md#the-target-button-cannot-find-my-location).

Published versions through v1.1.1 still open a browser tab. Use **Exit** in that tab to stop those versions. Version 1.1.1 also has a separate status window.

On Ubuntu, you can add the extracted app to your Applications menu. Run `./LocaPort --install-launcher` from the folder containing the executable. Repeat this after moving the folder. No administrator access is needed.

## Connect by USB

1. Unlock your iPhone and connect it to a computer you trust using a USB data cable. Tap **Trust** on the iPhone if prompted.
2. On iOS 16 or later, follow the [Developer Mode steps below](#enable-developer-mode-on-iphone) or [Apple’s guide](https://developer.apple.com/documentation/xcode/enabling-developer-mode-on-a-device/). Skip this step if Developer Mode is already on.
3. In LocaPort, click **Refresh**, select the **USB** entry and click **Connect Device**.
4. Wait for **Connected** and the location service ready message. The first connection may need internet access to download a developer image.

### Enable Developer Mode on iPhone

On the iPhone, open **Settings → Privacy & Security** and scroll to **Security**. If **Developer Mode** is visible, go straight to step 2.

1. **If the switch is missing**, start developer pairing. Apple’s [Device Hub instructions](https://developer.apple.com/documentation/xcode/managing-your-simulated-and-physical-devices-in-device-hub/) use a Mac with Xcode. Connect the unlocked iPhone by USB, open **Xcode → Open Developer Tool → Device Hub**, select the iPhone and click **Pair** if offered. Follow the prompts, then check the iPhone settings again.
2. Tap **Developer Mode**, turn it on and read the security warning. If you want to proceed, tap **Restart**.
3. After the restart, swipe up, tap **Enable** in the confirmation alert and enter your passcode **on the iPhone**.
4. Return to LocaPort, click **Refresh**, select the phone and click **Connect Device**.

On Windows or Linux, or if the switch is still missing, see [LocaPort’s USB request and troubleshooting steps](FAQ.md#enable-developer-mode-on-iphone). Apple explains the security implications and how to turn Developer Mode off in its [Developer Mode guide](https://developer.apple.com/documentation/xcode/enabling-developer-mode-on-a-device/).

## Simulate a location

1. In **Point** or the map search bar, enter a place name, ZIP code, postcode, city, address or coordinates such as `40.7128, -74.0060`. Press Enter or click the search icon. For a business, office or landmark, include the city, for example `Starbucks, Seattle, Washington`. If several places match, choose one by address and coordinates. Check the pin before simulating.
2. Click **Simulate Location** and check Maps on the iPhone. Drag the pin and click **Simulate Location** again to move. While simulating, use the arrow keys outside a text field for small movements.
3. To follow a route, open **Route → Draw track**, click at least two points and choose **Finish**. Alternatively use **Import file** to load a GPX, KML or GeoJSON track. Choose a speed and click **Play route**. Pausing holds the simulated position.
4. Click the square **Stop Location** button and confirm that Maps returns to your actual location. Choose **Disconnect**, then **Exit** to close LocaPort.

You can also double-click the map or select the blue crosshair. Clear the point field to return to the world view. Use **Map layers → Show pin, route or world** to fit your selection.

**Save** suggests the matched place name when available. You can edit it before saving. **Saved** holds points in the current session only. Choose **Export GeoJSON** to keep a copy of the saved points and route before reloading or exiting.

If the connection drops during simulation, reconnect and click **Stop Location**.

## Units, appearance and fuel prices

Use the **mph** or **km/h** menu beside the LocaPort name to save your default. **Auto** follows the country under the visible map centre, a selected point or the current route position. A bundled map of country boundaries handles this offline.

| Road setting | Speed | Route and scale |
| --- | --- | --- |
| Auto | Local road units | Local distance units |
| Metric | km/h | km, m |
| US customary or Imperial | mph | mi, ft |

In **Route**, use the dropdown beside **Speed** to override the units for presets or custom speed. With **Custom speed** selected, the dropdown sits beside the number. For example, select **Imperial** and enter `30` for 30 mph. Switching to **Metric** displays 48.28 km/h and preserves the actual speed. Choose **Use default** to follow the header setting again.

Fuel prices default to the currency and pump unit where the search is centred. Open **Settings** to save a different currency, price unit or both in LocaPort. The two menus beside **Fuel type** override those defaults until you close the dialog. Road units stay independent. See [automatic unit selection](FAQ.md#how-does-auto-choose-units) for examples.

Use the appearance control beside Help to choose **Auto (system)**, **Light** or **Dark**. Auto follows the system color preference, including changes while the app is open. It defaults to light if no preference is available.

**OpenStreetMap** is the default map. Choose a different style under **Map layers**. Changing the system or app appearance affects only the controls. The map keeps its own colors at every zoom level. Optional [Stadia Maps styles](https://docs.stadiamaps.com/authentication/) are available if you set a personal `LOCAPORT_STADIA_KEY` before launch. Keep your key private.

Scroll over a place or pinch to zoom from the world view. Double-click to select a point and zoom in. The **+** button keeps the selected pin in view. Map tiles need an internet connection. If a layer fails, LocaPort tries [one alternate provider](FAQ.md#the-map-is-blank).

Open **Fuel prices → Stations** to compare prices around a selected point. Without a point, LocaPort uses the centre of a closely zoomed map. At wider zooms the field starts empty. Search by place name, ZIP code, postcode, city, street address or coordinate pair. Choosing a business here centres the fuel search on that branch and leaves the main pin in place.

1. Check the detected country and choose a fuel grade. If the match is wrong, add the country to the address or enter coordinates. LocaPort combines available station reports automatically.
2. **Radius** starts at **60 miles (96.56 km)**. Enter a different distance and press Enter. Switching between **mi** and **km** converts the same distance. **Reset** restores 60 miles.
3. When the circle reaches another supported country, **Cross-border** appears. **Auto** includes nearby Schengen countries from within Schengen and both sides of the Irish land border. US searches stay domestic by default. Choose **Include** or **This country only** to override it.
4. The cheapest comparable price appears first. Cross-border results include the station’s local price alongside the comparison price. **≈** indicates an exchange-rate estimate. **Filter stations** narrows the list by name or street. **Show station on map** selects the reported coordinates. Simulation still requires a separate click.

The search uses straight-line distance and has no station count limit. Some sources cover only certain areas or retailers. Check the address, currency and report date. **Local CSV** accepts a [station file](src/static/stations.csv) from any country. **Averages** moves the map to an area and leaves your point alone. See [coverage and price sources](FAQ.md#why-do-fuel-price-options-vary-by-country).

## Connect over Wi-Fi

On iOS 16 or later, [enable Developer Mode](#enable-developer-mode-on-iphone) before simulating over Wi-Fi. Seeing a phone in the list only confirms discovery. [Apple’s instructions](https://developer.apple.com/documentation/xcode/enabling-developer-mode-on-a-device/) cover the restart and confirmation.

Keep the computer and phone on the same local network. On macOS, allow local network access for LocaPort or the app launching it. If the phone already appears under **Wi-Fi**, skip Wi-Fi setup.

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

Run from a graphical desktop. The first run downloads the Qt WebEngine runtime. The desktop app has its own preferences, separate from your browser profile. Run only one copy against a phone at a time.

## Network use

**To review a location before a fuel search**, open **Settings** and turn off **Search the map location automatically**. By default, opening Fuel prices searches your pin or the centre of a close-up map. This includes your computer's location when you share it on startup or click the target. Sharing your location alone does not start a fuel search. Map providers see the area you view. LocaPort saves the startup preference and may cache map tiles. It does not save a history of location fixes.

Use LocaPort on a trusted computer. Pairing records and developer images can remain on the computer after Exit. Developer image setup may download files from GitHub and send hardware identifiers to Apple's signing service over HTTPS. See the [security and privacy review](docs/security-privacy.md) for details and remaining risks.

Scripts and styles ship with the app. The selected tile provider receives requests for the area you view. **Follow walking paths online** sends route segments to routing.openstreetmap.de. Routes and bookmarks are parsed in the app. Station CSVs are processed by the local app and kept in memory until you exit. Device setup may download developer images.

**Place search** uses [OpenStreetMap](https://www.openstreetmap.org/copyright) data through Nominatim by default. No API key is required. Submitted text and **View area on map** queries go online. Typing alone sends nothing. The app keeps the most recent lookup in memory for up to a minute. Use public places and avoid private details. The [public service policy](https://operations.osmfoundation.org/policies/nominatim/) prohibits autocomplete and bulk searches and limits the entire application to one request per second. Each running app spaces requests locally. For deployments with multiple users, [configure a dedicated service](FAQ.md#can-i-use-another-place-search-server).

Opening **Fuel prices** checks [Pumperly](https://geiserx.github.io/Pumperly/reference/api/) for reporting countries and uses your selected point when available. Pumperly searches send a rounded geographic box and grade. In the US and Canada, LocaPort reuses the address from your map search when available. Otherwise it sends the point rounded to three decimal places to OpenStreetMap Nominatim to identify the city. Nominatim also receives submitted ZIP codes and place names. [Gasdip](https://gasdip.com/) receives the city, grade and preferred currency for available listings, plus the state for US listings. LocaPort checks nearby borders and distances locally. Additional city listings use [gasprices.fyi](https://gasprices.fyi/sources/), [Sentinelle Auto](https://groupesentinelle.ca/auto/en/method/) and [GasMap Japan](https://gasmap.jp/about). These providers receive the place name or area identifier and may receive the requested grade. LocaPort requests the latest available rates for each station search from [fxRatesAPI](https://fxratesapi.com/) with [Frankfurter](https://frankfurter.dev/) as a fallback. Currency requests include no location data.

[Pilot Flying J](https://pilotcompany.com/fuel-prices), [Régie de l’énergie du Québec via Jauge](https://prixessence.virkespriser.org/methode/), [Highway GS](https://highwaygs.jp/search/), [Club Gas Prices](https://github.com/coatless-data/club-gas-prices), [Project Zero Three](https://projectzerothree.info/) and [UK Fuel Finder via Cheap Fuel Near Me](https://cheapfuelnearme.uk/api/) provide station snapshots. If you configure optional [HERE Fuel Prices access](FAQ.md#can-i-connect-an-additional-price-provider), HERE receives search coordinates, radius and grade. Optional [FuelWatch Ireland](https://data.fuelwatch.ie/) access sends a bounding box and grade when the Republic of Ireland is included. The **Averages** tab uses [OpenVan.camp](https://openvan.camp/) ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). None of the fuel providers receives phone identifiers.

## Development and license

- [Install the commit hooks and run the tests](docs/development.md)
- [Build desktop packages and prepare a release](docs/releases.md)

Modified 2026-12-29 under the [GNU GPLv3](LICENSE). Based on GeoPort by davesc63 and contributors. You may redistribute and modify this software under the license. It comes without warranty.
