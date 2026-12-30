# LocaPort troubleshooting

[Developer Mode setup](#enable-developer-mode-on-iphone) · [USB discovery](#the-phone-is-missing-over-usb) · [Wi-Fi discovery](#why-is-the-wi-fi-entry-missing)

## Why does my computer warn me about the download?

The macOS packages have local ad hoc signatures. Apple has not notarized them. The Windows executable has no verified publisher signature. Download only from [LocaPort releases](https://github.com/masterzeon/locaport-desktop/releases) and check the file against SHA256SUMS.txt for that release.

Run one of these commands in the download directory, substituting your filename. Compare the entire SHA-256 value with the matching line in the release manifest.

- macOS Apple Silicon — `shasum -a 256 LocaPort-macos-arm64-v1.1.2.app.zip`
- macOS Intel — `shasum -a 256 LocaPort-macos-x64-v1.1.2.app.zip`
- Windows PowerShell — `Get-FileHash .\LocaPort-Windows-v1.1.2.exe -Algorithm SHA256`
- Ubuntu — `sha256sum LocaPort-ubuntu-v1.1.2.zip`

If the values differ, stop and discard the download. A matching checksum helps check file integrity. It does not establish who published the file. If your computer blocks the app, review the warning and your device policy. You can also review and run the source. Do not disable system protections.

## macOS shows Data Access Blocked

If the alert says LocaPort tried to access data from other apps, leave that access off. You can keep using the map and device controls. An earlier desktop preview let Qt WebEngine [look for a video plug-in](https://doc.qt.io/qt-6/qtwebengine-features.html#html5-drm) in Chrome's data folder at startup. LocaPort does not need that plug-in, your browser profile or Full Disk Access.

1. Quit the old preview. If you downloaded a DMG, drag the updated LocaPort app into **Applications**, eject the disk image and open the updated copy.
2. To review an earlier choice, open **System Settings → Privacy & Security → Files & Folders** and expand **LocaPort** if listed. Leave access to other apps' data disabled. [Apple's guide to Files & Folders](https://support.apple.com/guide/mac-help/mchld5a35146/mac) explains these settings.
3. If the alert returns, note the app version and what you clicked just before it appeared. If it happened while importing a file, use the file picker to choose a copy you saved yourself. For a missing phone, check [Local Network and Wi-Fi discovery](#why-is-the-wi-fi-entry-missing) separately.

## How do I reopen LocaPort or stop it?

Minimize the map window to keep the app running. Restore it from your Dock or taskbar. On supported desktops, use the pin in the system tray or menu bar. Close the main window, select **Exit** on the map or choose **Quit LocaPort** to disconnect and quit. Export saved locations and routes first.

## The window does not open

Open LocaPort on a graphical desktop. Use the build for your processor. On macOS the embedded version requires macOS 14 or newer. On Ubuntu, extract the entire ZIP and keep its contents together. Check that the desktop has Qt's X11 dependencies and supports the Chromium sandbox. Leave sandbox protection enabled.

The embedded version has no local website or configurable web port. If you installed v1.1.1 or earlier, use the browser page that opens at launch. In v1.1.1 the status window can reopen the page.

## The target button cannot find my location

The target above **+** asks the operating system once for this computer's location. The blue crosshair selects the centre of the map. Neither control starts an iPhone simulation. Finish drawing or pause route playback before using the target.

On a Mac, open **System Settings → Privacy & Security → Location Services**. Turn on Location Services, allow **LocaPort** and check that Wi-Fi is on. If the app is missing from the list, open the installed app and click the target to request access. See [Apple's Location Services guide](https://support.apple.com/guide/mac-help/allow-apps-to-see-the-location-of-your-mac-mh35873/mac). Full Disk Access and access to other apps' data are unnecessary.

Click the target again to retry. If you previously denied access, also turn on **Settings → Use my location on startup** in LocaPort and save. You can leave this off and use the target whenever you want. The app never guesses your position from your IP address. Without a working system location provider, enter an address or coordinates, or double-click the map.

The app saves your choice. Map providers see the viewed area. Opening **Fuel prices** automatically searches near the shared location by default. To review the coordinates first, turn off **Settings → Search the map location automatically** and save.

## The map is blank

LocaPort starts with OpenStreetMap. If every tile fails or none load within ten seconds, the app tries World streets (Esri) once. For other layers the fallback is OpenStreetMap. If both fail, check your connection and use **Map layers** at the top right to try another provider or retry the original layer. You can enter numeric coordinates in **Point** even when tiles are offline.

The appearance menu changes the controls only. Each map uses the provider's original colors. OpenStreetMap needs no API key. For additional [Stadia Maps](https://docs.stadiamaps.com/authentication/) styles, set a personal `LOCAPORT_STADIA_KEY` before launch. If a Stadia tile shows an authorization error, verify your key or choose OpenStreetMap.

## The phone is missing over USB

An empty scan can mean the phone is asleep. Unlock it and keep the page visible. LocaPort retries an empty scan up to three times, waiting five seconds between scans. You can also use **Refresh**.

Unlock the phone, use a USB data cable, accept Trust This Computer and click Refresh. Make sure the operating system detects the phone. Windows needs Apple device support and Linux needs a working usbmuxd service with device access.

Once the phone appears, iOS 16 and later also require [Developer Mode](#enable-developer-mode-on-iphone) for location simulation.

## Enable Developer Mode on iPhone

Apple explains that the switch can stay hidden until developer pairing begins. Even if you have tapped **Trust This Computer**, you may still need to start pairing in Xcode. See [Apple’s Developer Mode guide](https://developer.apple.com/documentation/xcode/enabling-developer-mode-on-a-device/).

### If Developer Mode is missing

On a Mac, follow [Apple’s Device Hub pairing instructions](https://developer.apple.com/documentation/xcode/managing-your-simulated-and-physical-devices-in-device-hub/).

1. Connect your unlocked iPhone to your Mac with a USB data cable. Tap **Trust** if you recognize the computer.
2. In Xcode, choose **Xcode → Open Developer Tool → Device Hub**. Older versions of Xcode use **Window → Devices and Simulators**.
3. Select the iPhone in the sidebar. Click **Pair** if it appears and follow the instructions. Check **Settings → Privacy & Security** on the iPhone again.

**LocaPort’s USB option on Mac, Windows and Linux.** Select the USB entry and click **Connect Device**. If the Developer Mode dialog appears, **Request over USB** asks the phone to enable the mode and may restart it. A device passcode can prevent this request. Keep your passcode enabled and use the on-device steps below. If the switch is still missing, you may need access to a Mac with Xcode for Apple’s pairing procedure.

### Turn it on and confirm after restart

1. On the iPhone, open **Settings → Privacy & Security**. Under **Security**, tap **Developer Mode** and switch it on.
2. Read the warning. Developer Mode reduces device security. If you accept that trade-off, tap **Restart**.
3. When the iPhone restarts, swipe up, tap **Enable** in the confirmation alert and enter the passcode on the iPhone. Never type your device passcode into LocaPort.
4. In LocaPort, click **Refresh**, select USB or paired Wi-Fi and click **Connect Device**.

To turn Developer Mode off later, switch it off in the same settings and restart the iPhone. LocaPort will need it again for simulation on iOS 16 or later.

## Why is the Wi-Fi entry missing?

Keep the phone awake and connected to the same local network as the computer. Guest networks, client isolation and some VPNs can prevent discovery.

If the unlocked phone still does not appear over Wi-Fi, check System Settings → Privacy & Security → Local Network on macOS. Enable the app running the server. For the installed app, look for LocaPort. When running from source, check the launching app, such as Visual Studio Code. Restart that app after changing access.

If needed, disconnect the location session, plug in the phone, trust the computer, select USB and click Set up Wi-Fi. Wait for confirmation, unplug the phone, wait a few seconds and click Refresh. If developer pairing failed, [enable Developer Mode](#enable-developer-mode-on-iphone) using [Apple’s guide](https://developer.apple.com/documentation/xcode/enabling-developer-mode-on-a-device/) and repeat setup. iOS 17.0–17.3 requires developer pairing for the wireless tunnel.

If Bonjour discovery is unavailable but the phone is reachable, append `--wifihost 192.0.2.1` to the source startup command, replacing the example with the phone's address. Select Manual Wi-Fi. For an existing system pairing you can also supply `--udid` followed by the device identifier. A manual address still requires local network access and a trusted pairing.

## Connecting takes a long time

“Opening the location service” means LocaPort is preparing the developer connection. First use may download and install a developer image. Keep the phone unlocked and check your internet connection. The connection attempt has a two-minute timeout. If it fails, read the status under Connect Device and try USB to isolate wireless issues.

## What information leaves my computer?

The app looks for phones over USB and the local network. Connecting may download a developer image from GitHub. For a personalized image, the device library sends hardware information including a unique chip identifier to Apple over verified HTTPS. If signing fails, check your clock and access to gs.apple.com. Do not disable certificate checks. Pairing records can persist after Exit.

Map providers see the requested map area and your IP address. Place names, addresses and postcode searches go to OpenStreetMap Nominatim by default. Use public places and avoid entering confidential addresses. Online walking routes send the endpoints of each leg. Opening Fuel prices normally searches your map pin or the centre of a close-up view. To prefill the field without sending a location, turn off **Search the map location automatically** in Settings and save. You can still search explicitly. Fetching the list of markets and exchange rates does not require coordinates.

Bookmarks, imported routes and station CSVs stay in memory for this session. Viewing those locations can still request map tiles. Export any work you want to keep before exiting. LocaPort saves preferences and may cache map imagery in your local app profile.

## Can I search for a business or office by name?

Use the map search bar, **Point** or **Fuel prices → Stations**. Enter a name and city such as `British Museum, London`, then press Enter or click Search. When several places match, compare the addresses and coordinates. Click a result or use Tab and Enter. Escape cancels the choice. A single match opens directly. Choosing a place never starts simulation.

Search returns up to eight matches from [OpenStreetMap](https://www.openstreetmap.org/copyright). A chain can have more branches than the list shows. Add a street, postcode or country to narrow the results. Some businesses and individual offices are missing, and a pin can mark the centre of a building. Check the map and drag the pin if needed. You can always enter latitude and longitude directly.

## Can I use another place search server?

LocaPort defaults to OpenStreetMap Nominatim. Its [public service policy](https://operations.osmfoundation.org/policies/nominatim/) limits usage to one request per second across the application, prohibits autocomplete and bulk queries, and asks you to keep private information out of searches. Separate installations cannot coordinate that limit.

For a shared deployment, set `LOCAPORT_NOMINATIM_HOST` before launching LocaPort to the DNS name of a trusted Nominatim-compatible server, for example `search.example.org`. Use a hostname only. The server must support HTTPS, allow the app to read responses via CORS and serve `/search` and `/reverse`. It receives submitted queries and any rounded fuel location lookups. An empty or invalid host disables online geocoding. Unset the variable and restart to restore the public service.

## The app says Connected but Simulate Location is gray

Wait for the location service ready message. In **Point**, type a place name or street address and press Enter or click the search icon. Include a city and country if the result is ambiguous. Check the matched address above the map. The button becomes available after the address resolves to a point.

Without internet access, double-click the map or enter coordinates such as `40.7128, -74.0060`. Latitude must be between -90 and 90 and longitude between -180 and 180.

## How does Auto choose units?

Select **mph** or **km/h** in the header to change road speed and distance units. LocaPort saves it locally. Select **Auto** to follow the map again.

Use **Settings** in the header or fuel dialog to save a fuel currency and price unit. Both start on local. Choose another currency or price unit beside **Fuel type** for this search session. **Default** follows your saved setting, while **Local** uses the country of the search even if you saved an override. A speed override lasts until a page reload. The fuel menus reset when you close the dialog.

LocaPort uses [Country Coder](https://github.com/rapideditor/country-coder#roadSpeedUnit) to look up road units locally. Moving the map uses the centre of the visible area. Selecting a point uses its location. A fitted route starts with the first point's units and playback follows the moving point. Over open water the app keeps the previous units. Boundaries are approximate, so you may want to override Auto near a border.

The bundled road data uses mph in the US, the UK, Antigua and Barbuda, the Bahamas, Belize, Dominica, Grenada, the Marshall Islands, Micronesia, Palau, Saint Kitts and Nevis, Saint Lucia and Saint Vincent and the Grenadines. Territories have their own settings. For example, Guam uses mph and Bermuda uses km/h. Most other countries, including Australia, Canada and Ireland, use km/h.

Speed, distance and fuel units can differ. The [UK uses mph](https://www.gov.uk/speed-limits) and reports petrol per litre. [Puerto Rico](https://www.tourdepr.com/post/driving-in-puerto-rico-what-visitors-need-to-know-before-getting-behind-the-wheel) uses mph with kilometre markers. A search from Detroit compares in USD per US gallon. A search from Windsor compares in Canadian cents per litre. For a country without a known pump convention the source supplies the defaults. **US customary** and **Imperial** use different gallon sizes. For fuel sold by mass or gas volume both convert kilograms to pounds and cubic metres to cubic feet.

## Why do fuel price options vary by country?

**Stations** opens at your selected point. With no point it uses the visible map centre at zoom level 10 or closer. Otherwise you get an empty search. Try `40505`, `M5V 3L9`, `Madrid, Spain` or `35.68, 139.70`. The app detects the country from the geocoded result or offline coordinates. Some postal codes occur in multiple countries. Include a city and country to clarify. Searching leaves the main map unchanged until you click **Show station on map**. **Averages** and **Local CSV** retain their country menus.

The default radius is 60 miles (96.56064 km). Choose **mi** or **km**, enter your preferred radius and press Enter. The setting lasts until you reset it or reload the page. The maximum radius is 500 km (about 311 mi) to keep online searches manageable.

LocaPort combines available sources automatically and removes matching duplicates across feeds. Comparable prices for the chosen grade appear cheapest first, with the nearest station winning a tie. Straight-line distance may be much shorter than the drive. There is no app limit on the number of stations.

### When does a search cross a border?

If the search radius reaches another supported country, **Cross-border** shows the automatic choice. Choose **Include** to check all nearby markets or **This country only** to stay domestic. Entering a new location resets the choice to **Auto**.

- **Auto** includes nearby [Schengen countries](https://www.consilium.europa.eu/en/policies/schengen-area/) when searching from within Schengen, including Switzerland, Liechtenstein, Norway and Iceland. It also includes Northern Ireland from the Republic of Ireland and vice versa under the [Common Travel Area](https://www.gov.uk/government/publications/common-travel-area/common-travel-area-accessible). It does not automatically include Great Britain from Ireland.
- Other crossings, including the US borders with Canada and Mexico, require **Include**. Boundaries are approximate. The search measures distance in a straight line, without checking roads, ferries, [temporary border controls](https://home-affairs.ec.europa.eu/policies/schengen/schengen-area/temporary-reintroduction-border-control_en) or travel requirements.
- Each foreign result shows the comparison price, the local price and a country code. The local grade is shown when it differs. US regular, premium and diesel are matched to the corresponding Mexican feed categories. Check the pump label before choosing a fuel.
- **≈** marks an approximate conversion. Each station search requests [fxRatesAPI](https://fxratesapi.com/) quotes at one-minute resolution. The provider sets the actual update time. Quotes can be delayed or unchanged when markets close. [Frankfurter](https://frankfurter.dev/) supplies dated reference rates if the primary request fails. Check the source and timestamp below the price. Your payment provider may use a different rate. If a rate is unavailable, the reported currency stays visible and prices are ranked separately by currency. Incompatible measures such as kilograms and litres are always ranked separately.

### Which sources are checked?

Coverage depends on what each source publishes. Areas with no reports for the chosen grade can show an empty list. A report more than seven days old is marked **Older report**. **Date unknown** means the provider did not supply an observation date. The ranking includes these reports. Check prices at the pump.

- [Pumperly](https://geiserx.github.io/Pumperly/data/coverage/) provides geographic station data in reporting markets. LocaPort splits an area into smaller searches if the service reports truncated results. Coverage is partial in some countries.
- [Gasdip](https://gasdip.com/) contributes one available city listing per included country and grade, including [Irish listings](https://gasdip.com/country/ireland/dublin). City searches can miss stations, especially outside town, and some records lack dates. Recent matching listings remain available locally for ten minutes. Where a source reports only octane, look for **95 RON** or **98 RON** separately from blend-specific grades.
- The Republic of Ireland can also use [FuelWatch Ireland](https://data.fuelwatch.ie/) with a configured account.
- [Sentinelle Auto](https://groupesentinelle.ca/auto/en/method/) lists regular, premium and diesel in parts of the US and Canada. LocaPort checks the published grade, matches the brand and street address to a unique nearby directory entry, and converts Canadian cents per litre. Its source timestamps do not establish the age of an individual price.
- [gasprices.fyi](https://gasprices.fyi/sources/) supplies additional posted US prices when a listing and coordinates can be matched on the same city page.
- [Pilot Flying J](https://pilotcompany.com/fuel-prices) adds US and Canadian prices where the store ID, city and region match the station directory. US **E15** has its own grade. Only explicitly reported auto diesel prices are included from this source.
- In **Québec**, [Régie essence Québec](https://regieessencequebec.ca/) adds regular, premium and diesel prices at reporting stations. LocaPort prefers [Jauge’s current reports](https://prixessence.virkespriser.org/methode/) and fills gaps with [official daily observations](https://www.donneesquebec.ca/recherche/dataset/reqc-prix) from 7 a.m.
- In the **UK**, [Fuel Finder](https://cheapfuelnearme.uk/api/) supplies individual forecourt prices. LocaPort excludes records that use an approximate district centre in place of a station location.
- **Australia** combines Western Australian prices from Pumperly with [Project Zero Three](https://projectzerothree.info/) rankings and additional station reports. Coverage outside Western Australia is limited.
- In **Japan**, [GasMap](https://gasmap.jp/about) provides local reports from the nearest matching municipality. Some reports are weeks old. Only stations with published coordinates or a unique address match are included. [Highway GS](https://highwaygs.jp/search/) adds expressway prices for regular, premium and diesel. Only service areas with a uniquely matched pump and direction of travel are included. Local streets have very limited coverage. [NAVITIME](https://api-sdk.navitime.co.jp/api/specs/api_guide/gas_station.html) offers a wider station API under a separate data agreement. LocaPort does not use that service.
- [Club Gas Prices](https://github.com/coatless-data/club-gas-prices) supplements several countries. A listed price can have retailer-specific eligibility conditions.
- **Averages** shows OpenVan.camp country, regional and metro data. LocaPort never substitutes an area average for a station price.

### Can I connect an additional price provider?

The default search works without an account. If you already have [HERE Fuel Prices access](https://docs.here.com/fuel-prices/docs/get-started), you can set the local environment variable `LOCAPORT_HERE_FUEL_API_KEY` before starting LocaPort. Keep credentials out of source control. This is optional and may incur service charges. With it enabled, searches for supported grades, including searches triggered when the fuel window opens at a selected point or a close map view, send the centre coordinates, radius and grade to HERE. Each results page is a separate request. Coverage and availability depend on the provider and your account. Unset the variable and restart to disable it.

For additional prices in the Republic of Ireland, set `LOCAPORT_FUELWATCH_API_KEY` with an existing [FuelWatch Ireland](https://data.fuelwatch.ie/) subscription. Searches that include Ireland send the geographic bounds and grade to this provider. Requests may use your quota. Both optional keys stay on the local server.

### How can I use station prices from another country?

Open **Local CSV** and download the template. Imported rows also appear in **Stations** when their country, grade and search radius match. They stay in memory until you exit. Use a UTF-8 comma-separated file up to 4 MB with one row per station and fuel grade. Include the two-letter country code, station name, decimal latitude and longitude, grade, price in major currency units, three-letter currency code and unit. The accepted units are `L`, `US gal`, `imp gal`, `kg` and `m³`. Address, region and date (YYYY-MM-DD) are optional. For example, a fictional report would look like this.

```csv
country,station,lat,lon,grade,price,currency,unit,address,region,date
NZ,Example Station,-36.85,174.76,91,2.69,NZD,L,Example Road,Auckland,2026-12-01
```

The local app skips invalid rows. It does not forward your CSV to a fuel provider. Restart LocaPort to clear imported reports. Showing a station on the map loads tiles for that area.

## How do I stop simulation or switch connections?

Click the square **Stop Location** button and verify the change in Maps. Disconnect closes the session and lets you select a different device or transport. If the connection drops, reconnect and click Stop Location. Exit also disconnects and closes the window.

## What should I include in a bug report?

Include the LocaPort footer version, desktop OS, iOS version, USB or Wi-Fi, steps to reproduce and the error message. Remove device identifiers, pairing records, private locations and other personal details before posting.
