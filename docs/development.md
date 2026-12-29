# Developing LocaPort

Use [uv](https://docs.astral.sh/uv/), [Node.js](https://nodejs.org/) 20 or newer and Git. GitHub runs the checks with Python 3.12 and Node.js 24. Run the following from the repository root once per clone.

```sh
uv venv --python 3.12
uv pip install -r requirements-dev.txt
uv run --no-project pre-commit install --install-hooks
uv run --no-project pre-commit run --all-files
```

The first run downloads the hook environments and application dependencies. Make sure Git can find `uv` and `node` when committing from an editor. Keep the virtual environment in place. If you recreate it, reinstall the hook.

## What runs

[The shared configuration](../.pre-commit-config.yaml) checks staged files for merge markers, case conflicts, broken symlinks, private keys, large files, invalid JSON or YAML, Python syntax, lint errors, whitespace and line endings. Keep generated packages in the ignored `dist/` directory.

Ruff formats Python to 79 columns and fixes safe lint issues. Flake8 checks for remaining E501 violations. Split long comments and string literals by hand if the formatter cannot wrap them safely. If a hook edits a file, review the diff, stage your intended changes again and retry the commit.

Every commit checks JavaScript syntax and runs the browser controls, Python smoke tests, [release notes tests](../tests/test_release_notes.py) and [Mac retry tests](../tests/test_retry_macos.py), even for documentation changes.

GitHub runs `pre-commit run --all-files --show-diff-on-failure` on pushes to main, pull requests targeting main, version tags and manual runs. The [release workflow](../.github/workflows/release.yml) requires a successful check before packaging. Pushes to main exercise all four native packages. Only manual runs and version tag pushes upload packages.

## Run a test suite directly

```sh
uv run --isolated --python 3.12 --with-requirements requirements.txt python -m unittest discover -s tests -v
node --test tests/controls.test.cjs
```

[The smoke tests](../tests/test_smoke.py) simulate device discovery, pairing, developer tunnels, location changes and failures. [The control tests](../tests/controls.test.cjs) exercise button states and requests without a browser. Neither suite needs a phone. Verify real USB and Wi-Fi behavior separately using the [README](../README.md#connect-by-usb).

For release builds and the final package checks, see [Packaging LocaPort](releases.md).

## Desktop controls and icons

Qt WebEngine renders the same HTML, JavaScript and CSS as the browser tests. The `locaport://app/` scheme in [desktop.py](../src/desktop.py) uses [transport.py](../src/transport.py) to dispatch calls in memory. Keep Qt objects on the GUI thread. Only forward required headers and preserve the session token and response status. The app has no HTTP listener.

Run the following Apple Silicon tests to exercise the native renderer with simulated discovery and a temporary export directory. They check the first-launch choice, target button, simulation, CSV import, downloads, Help and both exit paths with Python socket binding blocked. Two additional launches check that theme, units and startup preferences persist and the second launch uses a new synthetic position. Never request a real location in automated checks.

```sh
uv run --managed-python --isolated --python 3.12 --with-requirements requirements.txt python -m unittest discover -s tests -p desktop_smoke.py -v
```

Use [src/static/mark.svg](../src/static/mark.svg) as the only artwork source. After changing it, run `bash tools/build_icons.sh` on macOS with librsvg, ImageMagick and iconutil installed. Commit the generated files in `images/` with the SVG. The package builds use the checked-in icons directly.

## Browser checks

The release workflow runs the [Chromium smoke tests](../tests/browser_smoke.py) after the hooks. Only this test harness serves the templates on a temporary loopback port. The tests simulate device operations, and use test responses for map tiles and search. To run them locally, first install the matching Playwright browser and then run the suite.

```sh
uv run --isolated --python 3.12 --with playwright==1.66.1 playwright install --only-shell chromium
uv run --isolated --python 3.12 --with playwright==1.66.1 --with-requirements requirements.txt python -m unittest discover -s tests -p browser_smoke.py -v
```

## Dependency checks

The GPX and KML importer uses a local browser bundle of `saxes` and
`xmlchars`. Rebuild it with `npm ci --ignore-scripts` followed by
`npm run bundle:xml`. The pinned `esbuild-wasm` tool is only needed during
this step. Check the result with `git diff -- src/static/vendor/saxes` and
`node --test tests/controls.test.cjs`. When upgrading, refresh the
[saxes license](https://github.com/lddubeau/saxes/blob/v6.0.0/LICENSE)
from the matching upstream revision and the xmlchars license from
`node_modules/xmlchars/LICENSE`. Update `NOTICE.md` alongside the bundle.

Leaflet and Country Coder ship in `src/static/vendor/`. Use `npm ci --ignore-scripts` to reproduce the locked downloads. When updating Leaflet, copy its license and the distribution's JS, source map, CSS and images together. For `@rapideditor/country-coder`, copy the browser bundle `dist/country-coder.iife.js`, its source map and `LICENSE.md`. Include each bundled dependency's license as `<package>-LICENSE.txt`. Keep versions in the lockfile and notice in sync.

The unit tests use the shipped country data offline. The app stores simulation speeds in km/h and distances in metres. Only the display and custom speed input convert units. The browser tests cover switching countries, price conversions, persistent overrides and stable travel times.

Run the browser audit and check every pinned Python build dependency, including pins for other operating systems, from the repository root.

```sh
npm audit --package-lock-only
sed 's/ ;.*//' requirements-build.lock > build-pins.tmp
uv run --isolated --python 3.12 --with pip-audit pip-audit --no-deps --disable-pip -r build-pins.tmp
```

The [security and privacy review](security-privacy.md) records advisory status, package checks and remaining risks. The build excludes both Pillow ImageMath modules and checks the module list before packaging. Audit the source environment separately.

When upgrading pymobiledevice3, review the two developer image clients in `src/apple_signing.py`. The pinned version has no signing transport option. Remove the scoped adapter once the library enforces verified HTTPS itself. Test both image paths before shipping. Check Apple's published root fingerprint independently before updating `src/apple-root.pem` and the test fixture.

## Offline fuel data

The application bundles compressed geography and station coordinates. The
[attribution notice](../NOTICE.md) lists the source archives and licenses.
Keep the archive versions and credits in sync when regenerating them.

1. Download the Natural Earth map subunits and GeoNames cities15000 archives. Run
   `uv run --python 3.12 --with shapely --with pyshp --with pycountry python tools/fuel_geography.py countries.zip cities15000.zip`.
2. Extract the five All The Places GeoJSON files listed in
   [retail_pumps.py](../tools/retail_pumps.py) into one directory, preserving
   the original filenames. Run
   `uv run --python 3.12 --with shapely --with pyshp --with pycountry python tools/retail_pumps.py DIRECTORY`.
3. Verify representative station names, grades, prices, currency and coordinates.
   Check the radius and counts after duplicate removal. A place centroid,
   estimate or average must never become a station price.
