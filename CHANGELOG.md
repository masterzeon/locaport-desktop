# LocaPort changes

## v1.1.2

- Find businesses, offices and landmarks by name in Point, map search and Fuel prices. Choose between matches by address and coordinates. Save suggests the place name.
- Open the map and controls in LocaPort's own window. The app bundles Qt WebEngine and runs without a local web server. Closing the main window ends the device session.
- Start on OpenStreetMap. Light and dark appearance settings affect only the controls. A personal Stadia Maps key enables additional map styles.
- Choose whether to start at this computer's location or on the world map. Click the target above zoom to get a fresh location. Opening Fuel prices automatically searches near that pin unless you turn off automatic searches in Settings.
- Restrict the embedded renderer's network requests to map, address and walking route services. Reject missing or stale session tokens for connected device controls.
- Fix a false “device session changed” error that disconnected USB and Wi-Fi controls on the first simulation in the embedded window.
- Skip the embedded renderer's search for a video plug-in in other browsers' data folders to prevent an unnecessary macOS privacy alert.
- Match the macOS DMG and app ZIP filename prefixes for each processor.
- Reduce installed size by omitting unused packaging dependencies. Mac disk images keep the app compressed on supported volumes.

## v1.1.1

- Reopen the browser or quit the server from a desktop status window. On supported desktops, click the LocaPort pin in the menu bar or system tray to show the window.
- Use the same pin as the application icon on macOS, Windows and Linux. The Linux package includes an optional Applications menu launcher.
- Verify that packaged builds use the exact commit that passed validation. Release rebuilds check the tag against main and avoid the shared pip cache.

## v1.1.0

- Read GPX and KML files locally without creating a browser document from imported markup. Saved names and notes display as plain text.
- Updated the map controls, added automatic light and dark themes and made distance and speed units configurable.
- Added Developer Mode instructions to Help and the USB and Wi-Fi connection prompts, including steps for a missing switch.
- Secured Apple developer image signing requests and limited device error details. USB discovery waits for an explicit action before requesting pairing. Commands from a replaced browser session are rejected.
- Added an option to review map locations before automatic fuel searches. Limited provider downloads and improved station matching performance for large searches.
- Added local fuel currency and pump units, saved defaults and temporary overrides. Foreign stations show both the comparison price and their local price.
- Added automatic Schengen and Irish land border searches and a country override near other supported borders. Expanded international city listings and added optional FuelWatch Ireland access.
- Map and station searches share a ZIP code or postcode prompt. Stations detects the country automatically and starts from your pin, a close map view or a blank field.
- Added US, Canadian and Japanese city listings and on-demand exchange rates with source times. Stale and undated prices are identified.
- Map startup is independent of fuel controls. Tile failures trigger an OpenStreetMap fallback.
- Fuel searches combine station sources and matching local reports. The radius defaults to 60 miles, accepts miles or kilometres and resets with one click. The cheapest price for the chosen grade appears first.
- Added prices from Pilot Flying J, Québec’s Régie de l’énergie and Japan’s Highway GS. Coverage varies by location and fuel grade.

## v1.0.0

- **USB and Wi-Fi connections.** Choose a paired phone and transport. Set up wireless access over USB and reconnect with the cable unplugged.
- **Location simulation.** The controls wait for the phone’s location service. See when it is ready, enter coordinates or select a point on the map, and stop simulation from the same page.
- **Developer support.** The connection flow uses the phone’s iOS version to select its developer image setup, including the iOS 27 path.
- **Independent desktop builds.** Run without an account, activation server, subscription or forced updates. Source and build instructions are included under GPLv3.
