# LocaPort security and privacy review

Reviewed 29 December 2026 against the local v1.1.2 development build.
Published releases through v1.1.1 predate the embedded app. This report covers
the Python app, browser code and templates, shipped web dependencies,
data import and generation, package scripts and both Actions workflows.
Tests used simulated phones and synthetic computer positions. The operating
system and third-party services are outside the scope of this review.

## Changes in the 1.1.2 review

- **Location and consent.** The target used to refit the map without
  locating the computer. On startup, users can opt in to a single
  [foreground position request](https://doc.qt.io/qt-6/qlocationpermission.html).
  Each target click requests a fresh fix. The native handler accepts
  only an internal POST and returns a non-cacheable response. There is
  no Flask location endpoint, IP lookup fallback or background watch.
  The operating system can use network services to find the computer.
  A denied request turns off startup lookup. Users can re-enable it.
- **Correctness.** A delayed fix could replace a user's manual pin.
  New input, a map drag or zoom, and route changes cancel pending work.
  A timeout, stale reading or denial leaves the selection intact. The
  saved preference contains only the choice. The target never sends
  a location to the iPhone. Sharing a computer location alone does not
  start a fuel search. Opening Fuel prices uses the same automatic search
  setting for a computer location and a manually selected pin.
- **Device commands.** The old session check ignored an absent token.
  The desktop now treats a missing token as a disconnected client.
  With an active phone session, missing and stale tokens both fail
  before simulation, clearing, disconnect or exit. This check runs
  inside the serialized device queue. The session token guards against
  stale UI state. Code running within the trusted UI can still access
  its own session.
- **Renderer network access.** The Qt request interceptor previously
  allowed any HTTPS destination, relying on the page's content security
  policy. It now allows remote GET requests only to the configured map
  services, Nominatim search and reverse lookup, and the pedestrian router.
  This restriction applies to the embedded renderer. Python device and
  fuel clients make their own connections. External links open separately.

## What users should know

| Action | Information involved | How to limit exposure |
| --- | --- | --- |
| Launch and discovery | LocaPort scans USB and the LAN. Device names, identifiers and connection details appear in the embedded window. The desktop UI has no listening web port. | Choose Exit or close the main window to disconnect. Remove identifiers and private locations from screenshots and logs. |
| Use my location | A system location fix selects a map pin. Online tile requests reveal its area and IP address. The profile may cache imagery. | Choose the world map or disable **Use my location on startup**. [Manage Mac Location Services](https://support.apple.com/guide/mac-help/allow-apps-to-see-the-location-of-your-mac-mh35873/mac) to revoke access. |
| Pair or connect | Trust and Wi-Fi setup can persist. Developer images may be fetched from GitHub and cached locally. Apple's signing service receives hardware information for personalized images, including a unique chip identifier. | Pair only on a computer you control. Disconnecting ends the session and leaves the existing pairing in place. Keep pairing files private. |
| Enable Developer Mode | Location simulation requires this setting on iOS 16 or later. Apple warns that it reduces device security. It stays on after you exit LocaPort. | Enter the passcode only on the iPhone. When you no longer need development features, [turn off Developer Mode and restart](https://developer.apple.com/documentation/xcode/enabling-developer-mode-on-a-device/). |
| View a map | Tile services can infer the viewed area and zoom from tile requests, including areas viewed after opening an imported route. They see the network IP address. If OpenStreetMap fails, the app tries Esri World streets. Other layers fall back to OpenStreetMap. | Avoid viewing sensitive places if this disclosure is unacceptable. LocaPort has no fully offline map mode. |
| Search or route | The configured Nominatim host receives submitted place names, addresses, cities and postal codes. Keystrokes and the map viewport stay out of these queries. The most recent response and query are cached in memory for up to a minute. The selected place remains available while in use. Online walking directions send both endpoints of each requested leg to routing.openstreetmap.de. | Prefer coordinates and public landmarks. Keep online walking paths off for private routes. [Nominatim's policy](https://operations.osmfoundation.org/policies/nominatim/) asks users to avoid confidential data. |
| Open Fuel prices | By default, opening the menu searches the selected point, including a shared computer location, or the map centre at zoom 10 or closer. US and Canadian searches may reverse-geocode coordinates rounded to three decimals. This can still identify a small area. | Disable **Search the map location automatically** in Settings to review every prefilled value before submitting. A market catalog lookup can still occur. |
| Search stations | Some providers see city or area identifiers, geographic bounds and fuel grades. Optional HERE receives the exact centre and radius. Exchange services receive currency requests without location parameters. | Review the [provider list](../README.md#network-use). Leave optional keys unset if you do not want those services contacted. Keep keys out of the repository, screenshots and shell history. |
| Import, save or export | Route files and CSVs are processed in the app. A GeoJSON export contains locations and notes in a readable file. The local WebEngine profile can retain preferences and cached map images. | Quit to clear session data. Protect or delete exported files. Use a trusted OS account. |

No first-party analytics collector or upload of route files to a remote
server was found. Providers can log requests under their own policies.
The app cannot control external links, synced downloads, OS backups,
third-party retention or the local computer's other users.

## Findings and changes

- **Developer image privacy.** The pinned pymobiledevice3 11.84.0 signing
  client used plain HTTP. Both developer image paths now use a scoped
  [HTTPS adapter](../src/apple_signing.py) with certificate and hostname
  verification, no redirects and no HTTP fallback. The Apple root is
  limited to that service. Its SHA-256 fingerprint matches
  [Apple's published certificate list](https://support.apple.com/en-la/103251).
  HTTPS protects transit. Apple still receives the signing data.
  Recheck the integration on every library or Apple certificate change.
- **Device control.** An older tab could keep sending commands after
  another connection replaced its phone. The UI now binds commands to the
  active session, checked inside the device queue. The device and tunnel
  identities must match before mounting an image. A passive USB scan no
  longer initiates pairing. Unexpected driver exceptions are summarized,
  access logging is reduced and Stop clears the legacy pending location.
- **Desktop trust boundary.** This development build dispatches the
  bundled workspace's requests directly to the Python handlers. Only the
  internal `locaport://app` origin can call device and fuel APIs. The
  native shell restricts the scheme, paths, methods and request sizes.
  Only selected request and response headers cross this boundary. The
  application opens user-selected external HTTPS links in the default
  browser. Keep the Qt sandbox enabled and update Qt WebEngine regularly.
  Earlier releases through v1.1.1 expose the device API on loopback to
  local programs. Only the browser test harness starts a web server here.
- **Browser profiles.** LocaPort has no use for protected video playback.
  Startup overrides Qt WebEngine's default Widevine search path to avoid
  looking in other browsers' data folders. Keep this check in place when
  updating Qt. See [Mac privacy troubleshooting](../FAQ.md#macos-shows-data-access-blocked).
- **Map credentials.** `LOCAPORT_STADIA_KEY` is optional. The desktop
  sends it in the authorization header for HTTPS tile requests to
  `tiles.stadiamaps.com`. The page receives only a flag indicating
  whether those layers are available.
- **Route imports.** The GPX and KML reader extracts data from XML events
  in the browser without building a document from file contents. It rejects
  DTDs, entity declarations and excessive nesting. Saved names and notes
  stay plain text, including in map tooltips. The existing 4 MiB file,
  500 bookmark and 25,000 track point limits still apply.
- **Online data.** Fuel and exchange downloads now limit decoded response
  size and time, restrict redirects and explicitly avoid automatic
  [Requests netrc authentication](https://requests.readthedocs.io/en/latest/user/authentication/).
  Oversized, incomplete or slow responses may make a feed unavailable.
  Search and route requests omit credentials, decline redirects and
  request no browser caching. A malformed numeric fuel query stays local.
- **Release process.** The reviewed workflows use commit-pinned actions.
  The draft job has release write access and the scoped retry job has
  Actions write access. Rig is an additional build trust boundary when
  enabled. Installer checksums do not establish publisher identity.
  Windows builds are unsigned and macOS uses ad hoc signing without
  notarization. The Python build lock pins versions without archive hashes.

## Dependencies and remaining advisories

The 29 December pip-audit run checked 140 distinct package/version pairs
from the build lock, local Python environment, hooks, UI tests and geography
tools. No entries were skipped. npm audit reported no known issues for the
lockfile. These checks cannot cover all bundled native libraries. Recheck
[Qt advisories](https://www.qt.io/blog/tag/security) and the linked TLS
libraries for each release platform.

| Component | Finding | Follow-up |
| --- | --- | --- |
| Pillow 13.0.0 | The only pip-audit finding was [CVE-2026-137940](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9), moderate. LocaPort does not use ImageMath. The desktop build excludes and checks both affected modules. Source installs still contain Pillow. | No patched release was listed. Update the lock and retest when one ships. |
| Qt 6.12.1 | [CVE-2026-124632](https://www.qt.io/blog/security-advisory-cve-2026-124632-qt) affects FreeType rendering of malformed bitmap fonts. The app offers no font import and its page policy blocks web fonts. Affected Qt code can still be present. The app does not run a Qt HTTP or Remote Objects server. | Check for compatible patched PySide6, WebEngine and Shiboken wheels together, targeting Qt 6.12.2 or later. Recheck each published build. |
| OpenSSL 3.5.10 and 4.1.1 | The local Python TLS runtime and cryptography wheel reported these versions. [OpenSSL's December advisory](https://openssl-library.org/news/secadv/20261222.txt) covers CVE-2026-95690 and CVE-2026-120664 in both, plus CVE-2026-121481 in 4.1.1. All are low severity. No direct app use of DTLS, custom RFC 3779 path validation or multi-gigabyte EVP encoding was found. | OpenSSL schedules 3.5.11 and 4.1.2 for 26 January 2027. Update the Intel source URL and checksum together, refresh Python and wheel builds, and recheck the linked libraries for each target. |

Bandit reported a possible SQL issue in the Québec snapshot. The query
interpolates a fixed dataset identifier and contains no user input.
Remaining low-severity process warnings were in build and release tools.
These invoke named tools through argument lists without a shell. Run them
in a trusted build environment with a controlled PATH.

## Verification and limitations

On 29 December the Apple Silicon run passed 106 Python, 16 Node, 43
Chromium and 3 native Qt tests. The browser tests cover automatic fuel
search, the saved opt-out and late location responses after an edit or
closing the menu. The native tests used two different
synthetic fixes on separate launches, exercised the target, and verified
device commands only went to a simulated phone after the simulation
action. The package self-test verifies discovery of the Core Location
plugin without starting a location request. The real macOS permission
dialog, position accuracy, physical iPhones and other OS builds remain
unverified. A public ZIP search returned 106 results with a provider
connection error. Coverage varies. The multi-window Qt test also logged
Skia graphics warnings while closing windows, with no observed failure.

### Earlier results from 28 December

The optimized station matcher groups nearby pumps in three dimensions
and compares only neighbouring cells. Eight saved public result sets with
added duplicate rows matched the previous implementation. On this Mac,
five runs with 1,500 synthetic same-brand reports had median merge times
of 235 ms before and 4 ms after. Network and browser time are excluded.

The automated suite covers device selection, multiple sessions, malformed
input, verified signing with synthetic responses, feed limits, redirects,
search privacy, currency handling, routes and map failures. Live public
checks used sample city centres. A TLS-only check of Apple's service sent
no device identifiers. The service returned HTTP 401 to the empty HEAD
request after successful certificate verification. No ticket was requested.

All 87 Python, 11 Node and 32 Playwright tests passed, along with pre-commit
and actionlint. The Apple Silicon package passed startup, resource, ad hoc
signature and disk image checks. The packaged certificate matched the source
and neither affected ImageMath module was present. Firefox and Chromium
loaded live map tiles. A public 40505 search returned 110 regular-grade
reports with a timestamped exchange quote.

Physical USB, Wi-Fi, image installation, and native Windows,
Linux and Intel Mac builds still need separate verification before release.
Repeat [the checks](development.md) on the exact release commit.
