"""Build and exercise one native LocaPort package. See docs/releases.md."""

import os
import platform
import plistlib
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.request import ProxyHandler, Request, build_opener
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
VERSION = (ROOT / "CURRENT_VERSION").read_text().strip()
BUILD = ROOT / "build"
DIST = ROOT / "dist"
NAME = "LocaPort"


def smoke_test(executable):
    """Start the binary outside the checkout without a phone."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    origin = f"http://127.0.0.1:{port}"
    http = build_opener(ProxyHandler({}))
    with tempfile.TemporaryDirectory() as cwd:
        process = subprocess.Popen(
            [executable, "--no-browser", "--port", str(port)], cwd=cwd
        )
        try:
            deadline = time.monotonic() + 90
            while True:
                if process.poll() is not None:
                    raise RuntimeError(
                        f"App exited at startup ({process.returncode})"
                    )
                try:
                    with socket.create_connection(
                        ("127.0.0.1", port), timeout=1
                    ):
                        break
                except OSError:
                    if time.monotonic() > deadline:
                        raise TimeoutError(
                            "Packaged app did not start"
                        ) from None
                    time.sleep(0.25)
            for path, marker in {
                "/": f"{NAME} {VERSION}",
                "/static/locaport.js": "updateControls",
                "/static/map.js": "initializeMap",
                "/static/theme.js": "prefers-color-scheme",
                "/static/units.js": "initializeUnits",
                "/static/vendor/country-coder/country-coder.iife.js": (
                    "roadSpeedUnit"
                ),
                "/static/vendor/country-coder/LICENSE.md": "ISC License",
                "/static/fuel.js": "initializeFuel",
                "/static/stations.csv": "country,station,lat,lon",
                "/static/tracks.js": "initializeTracks",
                "/static/vendor/saxes/saxes.js": "SaxesParser",
                "/static/vendor/saxes/LICENSE": "The ISC License",
                "/static/vendor/saxes/xmlchars-LICENSE.txt": "xmlchars",
                "/static/vendor/tcltk/Tcl-LICENSE.txt": "Regents",
                "/static/vendor/tcltk/Tk-LICENSE.txt": "Regents",
                "/static/locaport.css": ".workspace",
                "/static/icons.svg": 'id="pin"',
                "/static/mark.svg": "<svg",
                "/static/vendor/leaflet/leaflet.js": "Leaflet",
                "/static/vendor/leaflet/leaflet.css": ".leaflet-container",
                "/static/vendor/leaflet/LICENSE": "BSD 2-Clause",
                "/faq": 'id="enable-developer-mode-on-iphone"',
                "/credits": "davesc63",
                "/license": "GNU GENERAL PUBLIC LICENSE",
            }.items():
                with http.open(origin + path, timeout=10) as response:
                    if marker not in response.read().decode():
                        raise RuntimeError(
                            f"Missing packaged resource at {path}"
                        )
            with http.open(
                Request(origin + "/exit", data=b""), timeout=10
            ) as response:
                response.read()
            if process.wait(timeout=15) != 0:
                raise RuntimeError("Packaged app failed to shut down cleanly")
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()


def make_dmg(app, destination):
    info = plistlib.loads((app / "Contents/Info.plist").read_bytes())
    icon = app / "Contents/Resources" / info["CFBundleIconFile"]
    if icon.read_bytes() != (ROOT / "images/LocaPort.icns").read_bytes():
        raise RuntimeError("Incorrect Mac application icon")
    subprocess.run(
        ["codesign", "--verify", "--deep", "--strict", app], check=True
    )
    with tempfile.TemporaryDirectory() as temp:
        stage = Path(temp)
        subprocess.run(["ditto", app, stage / app.name], check=True)
        (stage / "Applications").symlink_to("/Applications")
        subprocess.run(
            [
                "hdiutil",
                "create",
                "-ov",
                "-format",
                "UDZO",
                "-volname",
                NAME,
                "-srcfolder",
                stage,
                destination,
            ],
            check=True,
        )
    subprocess.run(["hdiutil", "verify", destination], check=True)


def make_zip(folder, destination):
    with ZipFile(destination, "w", compression=ZIP_DEFLATED) as archive:
        for path in sorted(folder.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(folder.parent))
        for file in ("LICENSE", "NOTICE.md", "FAQ.md"):
            archive.write(ROOT / file, f"{NAME}/{file}")
    with ZipFile(destination) as archive:
        if bad_file := archive.testzip():
            raise RuntimeError(f"Corrupt file in Linux package: {bad_file}")


def check_linux_launcher(executable):
    with tempfile.TemporaryDirectory() as data:
        subprocess.run(
            [executable, "--install-launcher"],
            env={**os.environ, "XDG_DATA_HOME": data},
            timeout=30,
            check=True,
        )
        entry = (
            Path(data) / "applications/com.github.masterzeon.locaport.desktop"
        )
        lines = entry.read_text(encoding="utf-8").splitlines()
        icon = executable.parent / "_internal/images/LocaPort.png"
        if (
            f'Exec="{executable}"' not in lines
            or f"Icon={icon}" not in lines
            or icon.read_bytes() != (ROOT / "images/LocaPort.png").read_bytes()
        ):
            raise RuntimeError("Incorrect Linux launcher or icon")


def check_windows_icon(executable):
    from PyInstaller.utils.win32.icon import IconFile

    # Each ICO resolution becomes a separate resource in the PE file.
    icons = IconFile(ROOT / "images/LocaPort.ico").images
    binary = executable.read_bytes()
    if not icons or not all(image in binary for image in icons):
        raise RuntimeError("Missing Windows application icon")


def package(frozen):
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", VERSION):
        raise SystemExit(
            "CURRENT_VERSION must contain a numeric X.Y.Z version"
        )
    machine = platform.machine().lower()
    if sys.platform == "darwin" and machine in ("arm64", "x86_64"):
        target = "arm" if machine == "arm64" else "x86"
        app = frozen / f"{NAME}.app"
        executable = app / "Contents/MacOS" / NAME
        suffix = "dmg"
    elif sys.platform == "linux" and machine == "x86_64":
        target, suffix = "ubuntu", "zip"
        executable = frozen / NAME / NAME
    elif sys.platform == "win32" and machine in ("amd64", "x86_64"):
        target, suffix = "Windows", "exe"
        executable = frozen / f"{NAME}.exe"
    else:
        raise SystemExit(f"Unsupported build host: {sys.platform} {machine}")
    DIST.mkdir(exist_ok=True)
    destination = DIST / f"{NAME}-{target}-v{VERSION}.{suffix}"
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--distpath",
            frozen,
            "--workpath",
            BUILD / "work",
            ROOT / "tools/locaport.spec",
        ],
        cwd=ROOT,
        check=True,
    )
    smoke_test(executable)
    with tempfile.TemporaryDirectory(dir=DIST) as staging:
        candidate = Path(staging) / destination.name
        if suffix == "dmg":
            make_dmg(app, candidate)
            arch = "arm64" if machine == "arm64" else "x64"
            archive = Path(staging) / f"{NAME}-macos-{arch}-v{VERSION}.app.zip"
            subprocess.run(
                ["ditto", "-c", "-k", "--keepParent", app, archive],
                check=True,
            )
            with ZipFile(archive) as bundle:
                entry = bundle.getinfo(f"{NAME}.app/Contents/MacOS/{NAME}")
                if not (entry.external_attr >> 16 & 0o111) or bundle.testzip():
                    raise RuntimeError("Invalid Mac application archive")
            archive.replace(DIST / archive.name)
        elif suffix == "zip":
            check_linux_launcher(executable)
            make_zip(executable.parent, candidate)
        else:
            check_windows_icon(executable)
            shutil.copy2(executable, candidate)
        candidate.replace(destination)
    print(f"Built {destination}")


if __name__ == "__main__":
    # Build outside synced folders. File providers can attach Finder metadata
    # to a new .app during assembly, which invalidates macOS code signing.
    with tempfile.TemporaryDirectory() as output:
        package(Path(output))
