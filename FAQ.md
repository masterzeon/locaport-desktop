# LocaPort troubleshooting

[Developer Mode setup](#enable-developer-mode-on-iphone) · [USB discovery](#the-phone-is-missing-over-usb) · [Wi-Fi discovery](#why-is-the-wi-fi-entry-missing)

## Why does my computer warn me about the download?

The macOS packages have local ad hoc signatures. Apple has not notarized them. The Windows executable has no verified publisher signature. Download only from [LocaPort releases](https://github.com/masterzeon/locaport-desktop/releases) and check the file against SHA256SUMS.txt for that release.

Run one of these commands in the download directory, substituting your filename. Compare the entire SHA-256 value with the matching line in the release manifest.

- macOS — `shasum -a 256 LocaPort-arm-v1.1.0.dmg`
- Windows PowerShell — `Get-FileHash .\LocaPort-Windows-v1.1.0.exe -Algorithm SHA256`
- Ubuntu — `sha256sum LocaPort-ubuntu-v1.1.0.zip`

If the values differ, stop and discard the download. A matching checksum helps check file integrity. It does not establish who published the file. If your computer blocks the app, review the warning and your device policy. You can also review and run the source. Do not disable system protections.

## I closed the tab. How do I reopen LocaPort or stop it?

Closing a browser tab leaves the local server running. In builds with desktop controls, select LocaPort in the Dock or taskbar. You can also click the blue pin in the menu bar or system tray if it appears. Choose **Open in Browser** to open a fresh page. Unsaved routes and bookmarks belong to the old tab.

Choose **Quit LocaPort** or close the status window to disconnect and stop the server. Minimize the window to keep it running. Without desktop controls, open [127.0.0.1:54321](http://127.0.0.1:54321) or your custom port and choose **Exit**. If you started it in a terminal, Ctrl+C also stops the server.

## The page does not open

Start LocaPort first. Open [http://127.0.0.1:54321](http://127.0.0.1:54321) on the same computer. If you started it with a different port, use that port instead. Only one copy can listen on a port. Click Exit in the old copy or stop its terminal process, then relaunch.

## Why is the map blank or missing labels?

The map loads tiles from the selected provider. If all tiles fail or none arrive within ten seconds, LocaPort tries OpenStreetMap. If the map stays blank, use **Map layers** in the top right to choose another provider and check your connection. **Auto** uses Stadia's OSM Bright or Alidade Dark, which show labels on the world map. Some other providers show fewer details at low zoom. Zoom in or switch back to **Auto** to see more detail. You can enter numeric coordinates in **Point** even if tiles are offline.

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

Map providers see the requested map area and your IP address. Address and postcode searches go to OpenStreetMap Nominatim. Use public places and avoid entering confidential addresses. Online walking routes send the endpoints of each leg. Opening Fuel prices normally searches your map pin or the centre of a close-up view. To prefill the field without sending a location, turn off **Search the map location automatically** in Settings and save. You can still search explicitly. Fetching the list of markets and exchange rates does not require coordinates.

Bookmarks and imported routes stay in the tab until you export them. Viewing those locations can still request map tiles. Local CSV data goes to the local app for validation. Reloading clears the tab's working data. Preferences persist in this browser. Use Exit to end the local service and close the tab when finished. Other programs on this computer can access the local API.

## The app says Connected but Simulate Location is gray

Wait for the location service ready message. In **Point**, type a street address and press Enter or click the search icon. Include a city and country if the result is ambiguous. Check the matched address above the map. The button becomes available after the address resolves to a point.

Without internet access, double-click the map or enter coordinates such as `40.7128, -74.0060`. Latitude must be between -90 and 90 and longitude between -180 and 180.

## How does Auto choose units?

Select **mph** or **km/h** in the header to change road speed and distance units. The browser saves it locally. Select **Auto** to follow the map again.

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

Open **Local CSV** and download the template. Imported rows also appear in **Stations** when their country, grade and search radius match. They stay in this tab until reload. Use a UTF-8 comma-separated file up to 4 MB with one row per station and fuel grade. Include the two-letter country code, station name, decimal latitude and longitude, grade, price in major currency units, three-letter currency code and unit. The accepted units are `L`, `US gal`, `imp gal`, `kg` and `m³`. Address, region and date (YYYY-MM-DD) are optional. For example, a fictional report would look like this.

```csv
country,station,lat,lon,grade,price,currency,unit,address,region,date
NZ,Example Station,-36.85,174.76,91,2.69,NZD,L,Example Road,Auckland,2026-12-01
```

The local app skips invalid rows. It does not forward your CSV to a fuel provider. Reload the page to clear imported reports. Showing a station on the map loads tiles for that area.

## How do I stop simulation or switch connections?

Click the square **Stop Location** button and verify the change in Maps. Disconnect closes the session and lets you select a different device or transport. If the connection drops, reconnect and click Stop Location. Exit shuts down the local server. Closing a tab alone leaves it running.

## What should I include in a bug report?

Include the LocaPort footer version, desktop OS, iOS version, USB or Wi-Fi, steps to reproduce and the error message. Remove device identifiers, pairing records, private locations and other personal details before posting.
