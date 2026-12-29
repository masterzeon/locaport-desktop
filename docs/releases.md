# Packaging LocaPort

The [Package LocaPort workflow](../.github/workflows/release.yml) first runs the [same pre-commit checks as local commits](development.md) against every tracked file. Pull requests targeting main stop after validation. Pushes to main also build and test all four native packages without uploading downloads or creating a release. A manual run produces downloadable test files by default. Pushing a version tag or explicitly rebuilding an existing tag from main creates a **draft** release after all four builds pass. Publishing is a separate step.

Each build uses Python 3.12 with Tk and [PyInstaller](https://pyinstaller.org/) on its target operating system. Each runner repeats the Python smoke suite, exercises the desktop controls, checks the application icon and launches the packaged executable. Linux runs the GUI checks under Xvfb. The Mac jobs use uv-managed Python with Tk.

## Where the version comes from

Set the numeric app version in [CURRENT_VERSION](../CURRENT_VERSION). Use the same number with a leading `v` for the [changelog heading](../CHANGELOG.md) and the Git release tag. The heading selects release notes and the workflow checks the tag before packaging.

| File | How it uses the version |
| --- | --- |
| [src/app_info.py](../src/app_info.py) | Reads the version for source and packaged apps. |
| [src/desktop.py](../src/desktop.py), [src/main.py](../src/main.py), [map.html](../src/templates/map.html) and [credits.html](../src/templates/credits.html) | Display the version in the status window, on the About button and in the credits. |
| [src/stations.py](../src/stations.py) | Identifies LocaPort in the User-Agent sent to the station provider. |
| [tools/locaport.spec](../tools/locaport.spec) | Bundles the version file and sets both macOS bundle version fields. |
| [tools/package.py](../tools/package.py) | Names the native downloads and checks the version served by the executable. |
| [tools/release_notes.py](../tools/release_notes.py) | Selects the changelog section, checks filenames and generates versioned release notes and links. |
| [release.yml](../.github/workflows/release.yml) | Checks the tag, names the source ZIP and uses the verified tag for the draft title. |

When bumping the version, refresh the examples in this guide, the [FAQ](../FAQ.md) and the [signing guide](signing.md). Keep older changelog sections and published tags intact.

## Package filenames

These examples show what the current build produces with version 1.1.0. For previously published builds, use the filenames in that release's checksum manifest.

| Target | File | How to use it |
| --- | --- | --- |
| macOS Apple Silicon | `LocaPort-arm-v1.1.0.dmg` | Open the disk image and drag LocaPort to Applications. |
| macOS Intel x64 | `LocaPort-x86-v1.1.0.dmg` | Use the Intel build on an Intel Mac. |
| macOS Apple Silicon ZIP | `LocaPort-macos-arm64-v1.1.0.app.zip` | Extract the app in Finder and move it to Applications. |
| macOS Intel ZIP | `LocaPort-macos-x64-v1.1.0.app.zip` | Extract the Intel app in Finder and move it to Applications. |
| Windows x64 | `LocaPort-Windows-v1.1.0.exe` | Run the standalone executable. |
| Ubuntu x64 | `LocaPort-ubuntu-v1.1.0.zip` | Extract the entire folder and run `./LocaPort/LocaPort`. Keep `_internal` beside the executable. |
| Tagged source | `LocaPort-source-v1.1.0.zip` | Includes the application, GPLv3 license, notices and build instructions from the same commit. |
| SHA-256 checksums | `SHA256SUMS.txt` | Covers all seven downloads above. |

The Ubuntu build runs on a 22.04 runner. Other Linux distributions may have incompatible system libraries. In the extracted folder, run `./LocaPort --install-launcher` to register the application icon in your desktop menu. The launcher refers to this folder. Run the command again if you move it.

The application includes Python. Device access still depends on the host's Apple device support, phone pairing and local network permissions. Stop any old copy using port 54321 before launching a package. Use **Quit LocaPort** in the status window or **Exit** in the web page.

## Release notes

Add a heading matching the tag, for example `## v1.1.0`, in [CHANGELOG.md](../CHANGELOG.md). The [notes generator](../tools/release_notes.py) uses that version's highlights or falls back to commit summaries. It checks that all seven downloads and the checksum manifest are present and nonempty, then generates the feature overview, package list and versioned setup links. The workflow shows a preview in the job summary and uploads a separate `release-notes` artifact.

The default GitHub-hosted Apple Silicon job targets `macos-26` and Intel uses `macos-15-intel`. For tag pushes and manual builds from main, [Retry Mac runner timeouts](../.github/workflows/retry-macos.yml) can request up to four retries of the same run. Every unsuccessful job must be a Mac build with no runner, no steps and a GitHub annotation confirming that no host was assigned. Successful builds carry over. A failed test, a manual cancellation or a moved tag stops automatic retries.

After five total attempts, check the annotations and use **Re-run failed jobs** on the original run when capacity returns. This preserves the release commit. Never move a tag to retry a queue timeout.

## Building both Mac packages with Rig

To use [Rig](https://userig.app/mac-runners), connect the Rig Runners GitHub App to this repository and confirm its free allowance and spending limit. Select **Use Rig for both Macs (Intel via Rosetta)** on a manual run. Both Mac jobs request `rig-build-macos-latest`. The job with permission to create the draft stays on GitHub-hosted Ubuntu.

The ARM64 job runs natively. The Intel job requires Rosetta on the runner. The [Intel setup script](../tools/prepare_intel_macos.sh) verifies the Rust and OpenSSL downloads, prepares x86_64 Python and installs the locked dependencies. The job checks the interpreter architecture and smoke-tests the Intel executable under Rosetta. Test on a physical Intel Mac before claiming native hardware compatibility.

For future tag builds, set the Actions repository variable `LOCAPORT_RIG_MACOS` to `true` after a successful test. Delete the variable to restore GitHub-hosted Macs. A rerun of an older workflow keeps its original configuration.

To recover an unpublished release after a workflow change, run **Package LocaPort** from `main` and enter the existing tag in `release_tag`. Check that there is no existing draft for that version. The workflow validates the tag against main and `CURRENT_VERSION`, builds and archives its exact commit, then checks that the tag still points there before creating a draft.

## Test before tagging

1. [Install the hooks](development.md), run all checks, commit your changes and push to `main` through your normal review process. Confirm the validation run passes. GitHub needs the manual workflow on the default branch.
2. Open **Actions → Package LocaPort → Run workflow** and select the branch. Leave `release_tag` blank for a test without a draft.
3. Download the **release-files** artifact and extract it. Check the packages on their target systems. The build tests launch the actual executable on a temporary loopback port and check the page, JavaScript, help, credits, license and clean shutdown. They do not test phone hardware.
4. On iOS 16 or later, check [Developer Mode setup](../FAQ.md#enable-developer-mode-on-iphone) and the link to [Apple’s instructions](https://developer.apple.com/documentation/xcode/enabling-developer-mode-on-a-device/). Try USB and Wi-Fi, simulate two locations, stop simulation, disconnect and exit. See the [device checklist](../README.md#connect-by-usb).

## Create a release candidate

Set `CURRENT_VERSION` to the desired numeric version such as `1.1.0`, without a leading `v`. Commit it with the changes before tagging. Once the tested commit is on GitHub's `main`, use a clean checkout and confirm the commit shown below is the one you tested.

```sh
git switch main
git pull --ff-only origin main
git status --short
git log -1 --oneline origin/main
```

For version 1.1.0, create an annotated tag on the verified remote commit and push just that tag.

```sh
git tag -a v1.1.0 origin/main -m "LocaPort 1.1.0"
git push origin refs/tags/v1.1.0
```

Tags point to commits. The workflow checks that the tagged commit is reachable from `origin/main` and that the tag matches `CURRENT_VERSION`. A later commit landing on main will not invalidate an earlier tested commit. Protect release tags with a GitHub ruleset limiting who can create or change `v*` tags. Avoid moving published tags.

On the **Releases** page, review the generated **LocaPort Desktop v1.1.0** draft and test the actual downloads. Each run rebuilds the packages. Their hashes may differ from a previous manual run. From the extracted download directory, use `sha256sum -c SHA256SUMS.txt` on Ubuntu or `shasum -a 256 -c SHA256SUMS.txt` on macOS. In PowerShell use `Get-FileHash .\LocaPort-Windows-v1.1.0.exe -Algorithm SHA256` and compare it with the manifest.

### Before public distribution

The current Mac builds use ad hoc signatures and have no Apple notarization. The Windows executable has no Authenticode signature. Users may see warnings or be blocked by operating system policy. Follow the [public signing setup guide](signing.md) before enabling signing. The current workflow does not access signing credentials or submit binaries to either service.

Keep the matching source, notices and build instructions available with the binaries. The source ZIP contains this repository only. Review the redistribution terms, notices and source requirements for bundled third-party dependencies before publishing. The workflow does not collect third-party source archives.

## Build one package locally

Run these commands at the repository root on the target platform with [uv](https://docs.astral.sh/uv/) installed. The Mac build uses the system disk image and signing tools. The Ubuntu build uses a Linux Python interpreter. Build the Windows EXE using native Windows Python.

For an **Intel Mac**, install Xcode Command Line Tools, Rust and Homebrew's `openssl@3` first. The locked [cryptography package](https://cryptography.io/en/stable/installation/) builds from source on Intel macOS. Run `export OPENSSL_DIR="$(brew --prefix openssl@3)" OPENSSL_STATIC=1` before building. GitHub Actions uses a native Intel runner.

```sh
uv run --isolated --python 3.12 --with-requirements requirements-build.lock python tools/package.py
```

The packaging script writes intermediate files under `build/` and the native package under `dist/`. Rebuilding replaces the package for that version and platform. The workflow assembles the source archive and checksums after collecting all four native packages.

After changing the dependencies in `requirements.txt` or `requirements-build.txt`, regenerate and review the build lock, then run the manual workflow again.

```sh
uv pip compile requirements-build.txt --universal --python-version 3.12 --no-annotate --no-header --output-file requirements-build.lock
```
