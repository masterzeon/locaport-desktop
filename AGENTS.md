# LocaPort working context

**After every context compaction, reread this file before continuing work.**
Recheck the latest user instructions and the working tree. Keep this record
current as decisions, verification results and outstanding work change.
Keep secrets, device identifiers and personal location data out of this file.

## Repository and user decisions

- LocaPort is a GPLv3 desktop fork based on commit
  `16f33211afa070c7c07729519cd0b8d8488b384c`. Preserve the original credits,
  license and modification notices. Do not inspect later upstream code.
- The latest published release is v1.1.1 at `25a297b` on `main`.
  Keep tags and published downloads unchanged unless requested.
- Before pushing release changes to `dev` or opening a release PR to
  `main`, compare `CURRENT_VERSION` with the latest published tag. Set
  the intended new version once per release in `X.Y.Z` form. Include the
  matching `## vX.Y.Z` changelog entry and update the version examples
  in `FAQ.md`, `docs/releases.md` and `docs/signing.md` in the same PR.
  Verify the release notes select that entry and the package filenames
  use the new version. Preserve previous changelog sections and tags.
- Run local tests only on Apple Silicon macOS. Leave Windows, Linux and
  Intel Mac testing to the GitHub Actions build when changes reach main.
  Do not start containers or emulated targets for those tests locally.
- Local dev now uses Qt WebEngine and an in-process Flask adapter at
  `locaport://app/`. No runtime web server or loopback port. Run locally with
  `uv run --python 3.12 --with-requirements requirements.txt python src/main.py`.
  Keep tests independent of real phones. Avoid interrupting a device session.
- The UI uses Leaflet, bundled JS and CSS in src/static and src/templates/map.html.
  Automatic road units and the system theme have separate overrides. Show the
  world unless the user opts into a one-shot computer position. Start with
  OpenStreetMap. Appearance affects the controls only. Do not recolor
  map tiles or switch providers when the system or app theme changes.
- Search station reports within a configurable 60 mile default radius. Combine
  applicable sources without a station limit, compare the same grade cheapest
  first, and keep area averages separate. Fuel price defaults follow the search
  country. Support temporary and saved currency and volume overrides. Show
  native and comparable prices together for foreign stations. Auto includes
  Schengen neighbours and the Irish land border. Other crossings are opt-in.
- Verify changes with pre-commit including untracked sources, Python unittest,
  Node controls and the separate Playwright browser suite. See docs/development.md.
  The browser suite stubs remote services, so also verify actual map tiles and
  representative station searches separately. Document feed limitations.

## Work log

- 2026-12-28. Local UI modernization, security, device discovery, maps, units
  and fuel changes are in the working tree. Last baseline passed 70 Python,
  27 browser and 10 Node tests. Local preview artifacts live in dist/ui-preview.
- 2026-12-28 follow-up. Removed 24 sample city defaults from production.
  Station searches resolve the country from the location. Averages and
  Local CSV retain country browsing. The opening view uses a pin or a map
  centre at zoom 10 or closer. Entering a new search leaves the map alone.
  Search labels follow ZIP/postcode usage. The map starts independently of
  fuel controls and switches to OpenStreetMap on total tile failure.
  If the host supplies no country, the browser's region determines the
  initial prompts and units. No location is inferred from that preference.
- Current live-rate implementation requests fxRatesAPI with 1m resolution
  on station searches, with a Frankfurter fallback. Always display source
  time and avoid implying tick-by-tick data. GasBuddy's terms exclude
  automated price downloads. The new src/retail_prices.py reads public
  city listings from Sentinelle Auto, gasprices.fyi and GasMap Japan,
  matching exact pins or uniquely identified addresses. Sources can be
  incomplete or stale. Keep local data attribution in NOTICE.md up to date.
- Verification on 2026-12-28 passed pre-commit, actionlint, 76 Python,
  31 Playwright and 10 Node tests. Live Firefox and Chromium sessions
  each loaded 28 map tiles. Firefox resolved ZIP code 40505, displayed
  110 results and converted prices with a timestamped quote. The reported
  blank screen did not recur in clean profiles. Simulated provider failure
  exercised the fallback. Device tests used mocks.
- Live 60-mile regular-grade samples with the additional feeds increased
  from 105 to 110 in Lexington, 60 to 76 in Toronto, 28 to 31 in Tokyo and
  22 to 53 in Osaka. These are snapshots, not coverage guarantees. Consult
  dist/ui-preview/station-samples.csv for date gaps and older reports.
- 2026-12-28 security, privacy and performance review completed locally.
  Read docs/security-privacy.md before changing dependencies or shipping.
  Developer image signing for both device clients now uses verified Apple
  HTTPS through src/apple_signing.py with a scoped root certificate. Recheck
  this integration and real phone setup on dependency updates. Discovery
  defers USB pairing. Device commands from stale browser sessions are
  rejected. Releases through v1.1.1 trusted headerless local clients.
- Fuel search now has bounded downloads, spatial duplicate matching and
  a saved setting to turn off automatic map searches. Defaults preserve
  map prefill and automatic search. No fixed Pillow or OpenSSL releases
  were available for the documented advisories on the review date.
- All 130 automated tests passed (87 Python, 11 Node, 32 Playwright), plus
  pre-commit and actionlint. Verified the Apple Silicon preview, app assets,
  Apple root, ImageMath exclusions, live tiles and a public ZIP search.
  Signing used synthetic tickets and a TLS-only connection check. The
  user's previously running server was left in place. Restart before
  testing the new Python code. No commits or pushes during the review.
- 2026-12-28 Developer Mode guidance. Apple documents that the switch can
  stay hidden until developer pairing starts. README, FAQ, security notes,
  release guidance and the connection prompt link to Apple. In-app Help
  renders the bundled FAQ with raw HTML and images disabled. Preserve the
  `#enable-developer-mode-on-iphone` anchor in the web and release links.
  Show the optional restart request only for USB. Users enter passcodes
  on the phone. Tested the Help page in a temporary Mac package and verified
  the connection prompts and Wi-Fi warning in Firefox with a simulated phone.
  Pre-commit, actionlint, 88 Python, 12 Node and 33 Playwright tests passed.
  The running app, published release and existing preview files are unchanged.
- 2026-12-28. Set CURRENT_VERSION to 1.1.0 on local dev. See the version
  inventory in docs/releases.md. The station User-Agent and UI now read
  the same value through src/app_info.py. The release generator selected
  the v1.1.0 changelog entry. All 133 tests, pre-commit and actionlint
  passed. A temporary Apple Silicon build verified the DMG, app ZIP and
  both bundle version fields. No release tag, commit or push was made.
- 2026-12-28. PR #1 security review flagged route import in tracks.js.
  GPX and KML now use a bundled saxes reader. Keep imports in the tab,
  reject DTDs and excessive nesting, and render labels as plain text.
  Rebuild the bundle with the steps in docs/development.md. Pre-commit,
  npm audit, 88 Python, 15 Node and 34 Chromium tests passed, along with
  three Firefox import checks and a temporary Apple Silicon package test.
- 2026-12-28. The v1.1.0 Actions build passed on all four targets and
  all release checksums were verified. The desktop changes that follow
  are unreleased. The native status window uses Tk on the main thread.
  Both Quit and web Exit stop the same server and clean up the phone.
  Keep the artwork in src/static/mark.svg and regenerate the desktop icons
  with tools/build_icons.sh. See docs/development.md for GUI tests.
  Pushes to main also test the native packages without uploading them.
  Local Apple Silicon checks passed 92 Python, 15 Node, 34 Chromium and
  two native desktop tests, plus actionlint. The signed ad hoc ARM64
  preview passed DMG, ZIP icon, packaged web Exit and macOS Quit checks.
  Devices were simulated. Other targets await GitHub Actions on main.
- 2026-12-28. Published v1.1.1 after PRs #2–4. PR #4 fixed an Ubuntu
  crash by collecting Tk objects on the main thread between smoke tests.
  The Qt migration replaces that Tk test on `dev`. Actions run
  52439963431 passed on Ubuntu, Windows, Apple Silicon and Intel via
  Rosetta. Verified all seven download checksums, the tagged source,
  the ARM64 app and DMG, and the public checksum manifest. No physical
  iPhone or Intel Mac was tested for this release.
- 2026-12-28. Local `dev` uses matching `macos-arm64` and `macos-x64`
  prefixes for DMGs and app ZIPs.
  Pre-commit, 34 browser tests and a temporary Apple Silicon package build
  passed. Verify the Intel output in Actions on the next main build.
- 2026-12-28. Renamed the published Mac DMGs for v1.0.0, v1.1.0 and
  v1.1.1 in place. All v1.0.0 downloads now use the LocaPort spelling.
  Updated release notes and checksum manifests. Verified all 24 public
  URLs and unchanged tags, package IDs, sizes and hashes. Preserve those
  names when documenting older versions, even if their build scripts differ.
- 2026-12-28. Local `dev` now bundles PySide6-WebEngine 6.12.1.140 with
  the existing UI. Qt passes requests directly to WSGI. Keep response
  header values in lists and abort pending requests during teardown.
  Settings have a separate persistent profile. Closing the window quits
  LocaPort. Only the browser test harness needs an HTTP server.
  That preview used World streets with OSM fallback. Stadia desktop tiles
  need an optional LOCAPORT_STADIA_KEY. The Qt build requires macOS 14+.
  Live maps, a public ZIP search and 106 fuel results worked on retry.
  A provider connection failed, so station coverage remains partial.
  The Apple Silicon app preserved preferences across three restarts.
  The local version stays at 1.1.1. Do not publish these preview files.
  Windows, Ubuntu and Intel Mac remain for Actions on main.
- Apple Silicon checks passed 96 Python, 16 Node, 35 Chromium and 3 native
  tests with simulated devices, plus actionlint. The final DMG checksum
  and the extracted app signature passed. The packaged offline self-test
  showed no TCP listeners in LocaPort or its Qt helper. Local DMG, ZIP,
  checksums and screenshots are in the ignored dist/embedded-preview/.
- 2026-12-29. Local dev defaults to OpenStreetMap with one fallback to
  World streets. Other layers can fall back to OSM once. Removed Auto
  from the map styles and kept Auto for the UI theme. The previous Mac
  preview triggered a Chrome data denial on both observed launches.
  An explicit unavailable Widevine path stops Qt looking in other
  browsers' profiles. Two offline launches of the rebuilt Apple Silicon
  app had zero other-app data requests in the macOS privacy logs. Keep
  access disabled. Recheck on Qt updates. See the in-app Mac privacy FAQ.
  Passed 97 Python, 16 Node, 37 Chromium and 3 native tests. Live OSM
  loaded at both world and street zoom. Public ZIP search returned 106
  stations despite a provider error. New preview in dist/openstreetmap-preview/.
- 2026-12-29. Local dev is v1.1.2. The target above zoom and opt-in startup
  use Qt Positioning via src/host_position.py and an internal desktop POST.
  First launch asks for a choice. Keep the world option, one-shot requests,
  no IP fallback and the user's fuel auto-search preference for every pin. The
  target selects a pin only. Map layers holds the previous fit action.
  The renderer limits outbound requests to known maps, geocoding and walking
  routes. The desktop verifies missing as well as stale session tokens under
  the device lock. See docs/security-privacy.md for exposure and advisories.
- Apple Silicon verification passed 106 Python, 16 Node, 40 Chromium and
  3 native Qt tests. All location fixes and phone sessions were simulated.
  Real permission prompts and positioning remain for manual verification.
  Public tiles loaded. A sample ZIP returned 106 reports with a feed error.
  The ARM64 DMG, app ZIP, SHA256SUMS.txt and synthetic screenshots are in
  dist/location-preview/. The package passed ad hoc signature and offline
  startup checks, including discovery of the Core Location plugin. No TCP
  listener was observed. Keep other OS and CPU tests in Actions on main.
  No changes to public releases, branches or tags.
- 2026-12-29. Updated README privacy history against the fork point and
  v1.0.0, v1.1.0 and v1.1.1 tags. The smaller v1.1.2 Apple Silicon build is
  in dist/compact-preview/. Keep the custom hooks in tools/pyinstaller-hooks/
  with the spec. They skip unused QML components and pycountry gettext
  catalogs. Keep all ISO databases and Qt translations. See docs/releases.md.
  With the same app contents, the DMG install used 213 MB on APFS and the
  ZIP install used 490 MB, down from 650 MB. Verified signatures, identical
  contents and links, checksums, offline startup, all 165 tests and hooks.
  The previous preview and installed apps were left alone.
- 2026-12-29. Opening Fuel prices now searches a shared computer location
  automatically unless the user disabled automatic fuel searches. A pending
  location can fill the open menu. Editing the query or closing the menu
  prevents a late search. Sharing alone never starts a fuel search.
  Apple Silicon passed 106 Python, 16 Node, 43 Chromium and 3 native tests.
  The native window issued one live search when opened near a synthetic US
  test point. It returned 106 stations despite one provider connection error.
  Both verified packages and the sample screenshot are in dist/fuel-preview/.
- 2026-12-29. On local dev v1.1.2, Qt lowercased the session response
  header and the first simulation failed on all six USB and Wi-Fi trials.
  Lowercase hex retains 24 random bytes and passes strict session checks.
  All six trials now pass. Keep the native tests on real session handling
  with simulated phone drivers. Apple Silicon passed 107 Python, 16 Node,
  43 Chromium and 3 Qt tests. The DMG and ZIP in dist/session-preview/
  passed signature, content, checksum and offline startup checks. Physical
  phone verification is outstanding. No remote or release changes.
- 2026-12-29. Local dev v1.1.2 uses src/static/places.js for the map,
  Point and Stations. Text searches return up to eight OpenStreetMap
  matches. Show untrusted names as text. Keep coordinate entry local and
  never send keystrokes or viewport bounds for place searches. The last
  lookup stays in memory for a minute. See the FAQ for the public service
  limits and LOCAPORT_NOMINATIM_HOST. Use a dedicated server for scale.
  Apple Silicon passed 108 Python, 16 Node, 46 Chromium and 3 native tests.
  Live business and post office queries each returned eight matches. A
  selected US branch gave 131 station reports in a live sample. No phone
  or personal location was used. Preview files go in dist/poi-preview/.
