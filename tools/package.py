"""Build and exercise one native LocaPort package. See docs/releases.md."""

import os
import platform
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
VERSION = (ROOT / "CURRENT_VERSION").read_text().strip()
BUILD = ROOT / "build"
DIST = ROOT / "dist"
NAME = "LocaPort"


def smoke_test(executable):
    """Exercise the real embedded renderer without a port or a phone."""
    with tempfile.TemporaryDirectory() as cwd:
        subprocess.run(
            [executable, "--smoke-test", VERSION],
            cwd=cwd,
            timeout=90,
            check=True,
        )


def make_dmg(app, destination):
    info = plistlib.loads((app / "Contents/Info.plist").read_bytes())
    if not info.get("NSLocationUsageDescription"):
        raise RuntimeError("Missing Mac location permission description")
    icon = app / "Contents/Resources" / info["CFBundleIconFile"]
    if icon.read_bytes() != (ROOT / "images/LocaPort.icns").read_bytes():
        raise RuntimeError("Incorrect Mac application icon")
    verify = ["codesign", "--verify", "--deep", "--strict"]
    subprocess.run([*verify, app], check=True)
    with tempfile.TemporaryDirectory() as temp:
        stage = Path(temp)
        installed = stage / app.name
        # APFS clones bypass compression. Compress only the staged app so
        # the portable ZIP is always created from ordinary files.
        subprocess.run(
            ["ditto", "--noclone", "--hfsCompression", app, installed],
            check=True,
        )
        subprocess.run([*verify, installed], check=True)
        smoke_test(installed / "Contents/MacOS" / NAME)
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
        target = "macos-arm64" if machine == "arm64" else "macos-x64"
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
            archive = candidate.with_suffix(".app.zip")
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
