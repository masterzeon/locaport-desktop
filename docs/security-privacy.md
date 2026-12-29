# LocaPort security and privacy review

Reviewed 28 December 2026 against the local, unreleased working tree.
The published v1.0.0 installers predate this review. This report covers
the Python app, browser code and templates, shipped web dependencies,
data import and generation, package scripts and both Actions workflows.
Tests used simulated phones. This is a source and dependency review,
not a certification of the operating system or third-party services.

## What users should know

| Action | Information involved | How to limit exposure |
| --- | --- | --- |
| Launch and discovery | The app looks for devices on USB and the LAN. The local browser receives device names, identifiers, iOS versions and connection types. Other programs on this computer can access the local API. | Use a trusted computer. Choose Exit in the browser or Quit LocaPort in the desktop window when finished. Closing the tab leaves the server running. Remove identifiers and private locations from screenshots and logs. |
| Pair or connect | Trust and Wi-Fi setup can persist. Developer images may be fetched from GitHub and cached locally. Apple's signing service receives hardware information for personalized images, including a unique chip identifier. | Pair only on a computer you control. Disconnecting ends the session and leaves the existing pairing in place. Keep pairing files private. |
| Enable Developer Mode | Location simulation requires this setting on iOS 16 or later. Apple warns that it reduces device security. It stays on after you exit LocaPort. | Enter the passcode only on the iPhone. When you no longer need development features, [turn off Developer Mode and restart](https://developer.apple.com/documentation/xcode/enabling-developer-mode-on-a-device/). |
| View a map | Tile services can infer the viewed area and zoom from tile requests, including areas viewed after opening an imported route. They see the network IP address. Automatic fallback can contact OpenStreetMap if the chosen layer fails. | Avoid viewing sensitive places if this disclosure is unacceptable. LocaPort has no fully offline map mode. |
| Search or route | Nominatim receives submitted addresses, cities and postal codes. Online walking directions send both endpoints of each requested leg to routing.openstreetmap.de. | Prefer coordinates and public landmarks. Keep online walking paths off for private routes. [Nominatim's policy](https://operations.osmfoundation.org/policies/nominatim/) asks users to avoid confidential data. |
| Open Fuel prices | Automatic search is on by default. It uses a selected point or a map centre at zoom 10 or closer. US and Canadian searches may reverse-geocode coordinates rounded to three decimals. This can still identify a small area. | Disable **Search the map location automatically** in Settings before opening Fuel prices. Review the prefilled value and submit when ready. A market catalog lookup can still occur. |
| Search stations | Some providers see city or area identifiers, geographic bounds and fuel grades. Optional HERE receives the exact centre and radius. Exchange services receive currency requests without location parameters. | Review the [provider list](../README.md#network-use). Leave optional keys unset if you do not want those services contacted. Keep keys out of the repository, screenshots and shell history. |
| Import, save or export | Bookmarks and route files are processed in the tab. CSV contents are validated by the loopback server. A GeoJSON export contains locations and notes in a readable file. | Reload to clear tab data. Protect or delete exports. Browser storage retains theme, unit and fuel settings. City reports and feed caches can stay in process memory until eviction or Exit. |

No first-party analytics collector or upload of route files to a remote
server was found. Providers can log requests under their own policies.
The app cannot control browser extensions, synced downloads, OS backups,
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
- **Local trust boundary.** The app binds to IPv4 loopback, restricts host
  and browser request origins, denies framing and disables browser camera,
  microphone and geolocation access. The session header prevents stale UI
  commands. It does not authenticate local processes. Headerless CLI access
  remains for compatibility. Do not expose this server through a proxy,
  port forward or shared computer.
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

The audit checked 115 cross-platform build pins, 113 locally resolved
runtime and development pins, and 24 CI and maintenance pins. These
overlap, totalling 141 distinct Python package/version pairs. The npm
lock contains nine runtime packages and one build tool, including the
XML parser added during PR review. Shipped Leaflet and Country Coder scripts,
maps, styles and images matched a fresh install with lifecycle scripts
disabled. npm audit reported no known advisories.

| Component | Finding | Follow-up |
| --- | --- | --- |
| Pillow 13.0.0 | The only pip-audit finding was [CVE-2026-137940](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9), moderate. LocaPort does not use ImageMath. The desktop build excludes and checks both affected modules. Source installs still contain Pillow. | No patched release was listed. Update the lock and retest when one ships. |
| OpenSSL 3.5.10 and 4.1.1 | The local Python TLS runtime and cryptography wheel reported these versions. The Rosetta build pins 3.5.10. [OpenSSL's December advisory](https://openssl-library.org/news/secadv/20261222.txt) covers CVE-2026-95690 and CVE-2026-120664, both low severity. No direct use of DTLS or custom RFC 3779 path validation was found in the app. | OpenSSL schedules 3.5.11 and 4.1.2 for 26 January 2027. Update the Intel source URL and checksum together, refresh Python and wheel builds, and recheck the linked libraries for each target. |

Bandit reported a possible SQL issue in the Québec snapshot. The query
interpolates a fixed dataset identifier and contains no user input.
Remaining low-severity process warnings were in build and release tools.
These invoke named tools through argument lists without a shell. Run them
in a trusted build environment with a controlled PATH.

## Verification and limitations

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
