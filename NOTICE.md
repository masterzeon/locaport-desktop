# LocaPort credits and modification notice

LocaPort is an independent fork of GeoPort, originally written by davesc63
and contributors. The fork starts at commit 16f3321, two commits after
GeoPort v5.4.0. Both have the same src directory and root LICENSE file.
https://github.com/GeoPortApp/geoport-desktop/tree/16f33211afa070c7c07729519cd0b8d8488b384c/src

GeoPort v5.4.0 was the last published tag with this exact GPLv3 file.
https://github.com/GeoPortApp/geoport-desktop/tree/v5.4.0/src
https://github.com/GeoPortApp/geoport-desktop/blob/v5.4.0/LICENSE

The LocaPort contributors modified this work on 2026-12-27. Changes include
the project name and documentation, removal of remote update messages,
telemetry and promotional links, new device session and map controls,
paired Wi-Fi discovery, setup and wireless developer tunnels, automated
tests, pre-commit checks and independent desktop packaging for GitHub Releases.

The iOS device work draws on these GPLv3 community contributions to GeoPort.

- codesssss, PR #194, iOS 27 USB, developer images and location service setup
  https://github.com/GeoPortApp/geoport-desktop/pull/194
- Muranecodes, PR #196, persistent sessions and serialized location updates
  https://github.com/GeoPortApp/geoport-desktop/pull/196

LocaPort uses pymobiledevice3 by the pymobiledevice3 contributors.
Map data and tile provider attributions appear on the map.

On 2026-12-28 the LocaPort contributors added the desktop status window
and compiled application icons from the existing LocaPort web mark.
The v1.1.1 desktop controls used Python's Tkinter and Tcl/Tk. The Tcl and
Tk notices remain in src/static/vendor/tcltk/.

On 2026-12-28 the LocaPort contributors moved the same workspace into a
Qt WebEngine window and replaced the local web server with in-process
request handling. This build uses Qt for Python (PySide6 and Shiboken),
Qt 6 and Qt WebEngine from The Qt Company and contributors. Qt WebEngine
contains Chromium and other third-party code under their own licenses.
Qt for Python source and licensing information
https://code.qt.io/cgit/pyside/pyside-setup.git/
https://doc.qt.io/qtforpython-6/licenses.html
Qt source, licensing and third-party notices
https://code.qt.io/cgit/qt/
https://doc.qt.io/qt-6/licenses-used-in-qt.html
https://doc.qt.io/qt-6/qtwebengine-licensing.html

On 2026-12-29 the LocaPort contributors added optional one-time computer
location via Qt Positioning, restricted the embedded renderer's network
access and strengthened device session checks.

On 2026-12-28 the LocaPort contributors added verified HTTPS for developer
image personalization. The Apple Inc. Root certificate (Apple Root CA)
is provided by Apple Inc. for verifying the Apple signing service.
https://www.apple.com/certificateauthority/
https://www.apple.com/appleca/AppleIncRootCertificate.cer

The local web workspace, browser protections and tests were updated on
2026-12-27. The app includes Leaflet 1.9.4 by Volodymyr Agafonkin,
CloudMade and contributors under the BSD 2-Clause License. Its full notice
ships in src/static/vendor/leaflet/LICENSE and is linked from About.

On 2026-12-28 the LocaPort contributors updated address search, device
discovery, appearance settings and international fuel prices. The app
filters and reformats fuel data from https://openvan.camp/ under CC BY 4.0
(https://creativecommons.org/licenses/by/4.0/). Australian station data
comes from https://projectzerothree.info/.

On 2026-12-29 the LocaPort contributors added a place chooser to map,
point and fuel searches. Search results use © OpenStreetMap contributors
data under the Open Database License (https://www.openstreetmap.org/copyright)
through Nominatim (https://operations.osmfoundation.org/policies/nominatim/).

Automatic road units, saved defaults and individual unit menus were added on
2026-12-28. Offline region lookup uses @rapideditor/country-coder 6.0.0
by the country-coder contributors. Its ISC license and the bundled
licenses for which-polygon, rbush, quickselect and lineclip are included
in src/static/vendor/country-coder/.

On 2026-12-28 the LocaPort contributors changed GPX and KML import to use
saxes 6.0.0 (ISC) and xmlchars 2.2.0 (MIT) by Louis-Dominique Dubeau and
contributors. The browser bundle and both license notices are included
in src/static/vendor/saxes/.

On 2026-12-28 the LocaPort contributors added the world overview,
international station search and local station CSV import. The app
filters and reformats on-demand reports from Pumperly
(https://geiserx.github.io/Pumperly/data/coverage/), Club Gas Prices
(https://github.com/coatless-data/club-gas-prices) and international city
listings from Gasdip (https://gasdip.com/). Prices are retrieved on demand.

On 2026-12-28 the LocaPort contributors added a 60-mile station search,
combined station reports and optional HERE Fuel Prices integration.
UK Fuel Finder data via https://cheapfuelnearme.uk/api/ contains public
sector information licensed under the Open Government Licence v3.0
(https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).

The 2026-12-28 changes add an adjustable search radius, price comparisons
and additional station reports. Exchange-rate estimates use fxRatesAPI
(https://fxratesapi.com/) with Frankfurter (https://frankfurter.dev/) as a
fallback. FuelWatch Ireland (https://data.fuelwatch.ie/)
can supply Irish station reports when configured.

LocaPort contributors adapted two datasets for offline searches on
2026-12-28. See tools/fuel_geography.py for the transformations.
- src/static/fuel-regions.json.gz contains simplified borders and coastlines
  from Natural Earth 1:10m Admin 0 map subunits (public domain).
  https://naturalearth.s3.amazonaws.com/10m_cultural/ne_10m_admin_0_map_subunits.zip
- src/static/fuel-cities.json.gz and src/static/fuel-places.json.gz contain
  selected city names, coordinates, region codes and identifiers from
  GeoNames cities15000, with Canadian provinces and Japanese prefectures
  remapped using the GeoNames administrative codes.
  https://download.geonames.org/export/dump/admin1CodesASCII.txt
  © GeoNames contributors, https://www.geonames.org/, CC BY 4.0.
  https://download.geonames.org/export/dump/cities15000.zip
  https://creativecommons.org/licenses/by/4.0/

Québec station reports are from the Régie de l’énergie du Québec
(https://regieessencequebec.ca/). LocaPort filters active prices, converts
Canadian cents to dollars and uses Jauge's current reports or the daily
open dataset from Données Québec to fill gaps.
https://prixessence.virkespriser.org/methode/
https://www.donneesquebec.ca/recherche/dataset/reqc-prix
https://creativecommons.org/licenses/by/4.0/

The 2026-12-28 city search additions use posted prices on demand from
Sentinelle Auto (https://groupesentinelle.ca/auto/en/method/),
gasprices.fyi (https://gasprices.fyi/sources/) and GasMap Japan
(https://gasmap.jp/about). The fuel-pumps-*.json.gz address indices in
src/static were adapted from All The Places (https://www.alltheplaces.xyz/,
CC0 1.0, run 2026-12-12-13-32-53). They contain selected brand names,
addresses and coordinates from speedway_us, seven_eleven_ca_us, circle_k,
shell and eneos_jp. See tools/retail_pumps.py.
https://creativecommons.org/publicdomain/zero/1.0/

Pilot Flying J publishes prices at https://pilotcompany.com/fuel-prices.
The separate station directory in src/static/pilot-pumps.csv is derived
from All The Places (https://www.alltheplaces.xyz/, CC0 1.0, run
2026-12-12-13-32-53, pilot_flying_j). See tools/pilot_pumps.py.
https://creativecommons.org/publicdomain/zero/1.0/

Japanese expressway prices come from Highway GS (https://highwaygs.jp/search/).
The separate src/static/japan-pumps.csv database is © OpenStreetMap
contributors, licensed under the Open Database License 1.0. It contains
fuel points matched to directional service areas on 2026-12-28.
See tools/japan_pumps.py for the query and transformations.
https://www.openstreetmap.org/copyright
https://opendatacommons.org/licenses/odbl/1-0/

This modified work is free software under the GNU General Public License
version 3. You may copy, modify and redistribute it under that license.
It is provided without warranty. See LICENSE for the full terms.
