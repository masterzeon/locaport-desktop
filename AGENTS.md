# LocaPort working context

**After every context compaction, reread this file before continuing work.**
Recheck the latest user instructions and the working tree. Keep this record
current as decisions, verification results and outstanding work change.
Keep secrets, device identifiers and personal location data out of this file.

## Repository and user decisions

- LocaPort is a GPLv3 desktop fork based on commit
  `16f33211afa070c7c07729519cd0b8d8488b384c`. Preserve the original credits,
  license and modification notices. Do not inspect later upstream code.
- PR #2 merged the desktop controls into `main`. The next release is
  1.1.1. Keep tags and published downloads unchanged unless requested.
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
- Flask listens on loopback, normally port 54321. Run locally with
  `uv run --python 3.12 --with-requirements requirements.txt python src/main.py`.
  Keep tests independent of real phones. Avoid interrupting a device session.
- The UI uses Leaflet, bundled JS and CSS in src/static and src/templates/map.html.
  Automatic road units and the system theme have separate overrides. Show the
  active map layer at world scale until a point is chosen.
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
  rejected. Headerless local clients still assume a trusted computer.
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
