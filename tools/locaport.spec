# Run this PyInstaller spec through tools/package.py with native Python 3.12.
import sys
from pathlib import Path
from PyInstaller.utils.hooks import (
    collect_data_files,
    copy_metadata,
    get_package_paths,
)

root = Path(SPECPATH).parent
version = (root / "CURRENT_VERSION").read_text().strip()
mac = sys.platform == "darwin"
windows = sys.platform == "win32"
name = "LocaPort"
data = [
    (str(root / file), ".")
    for file in ("CURRENT_VERSION", "LICENSE", "NOTICE.md", "FAQ.md")
]
data += [
    (str(root / "src" / folder), folder) for folder in ("templates", "static")
]
data.append((str(root / "images" / "*.png"), "images"))
data.append((str(root / "src/apple-root.pem"), "."))
data += collect_data_files("pymobiledevice3")
for package in ("pymobiledevice3", "pycountry", "Flask", "requests"):
    data += copy_metadata(package, recursive=True)

# pytun loads this DLL by path at import time on Windows.
binaries = []
if windows:
    wintun = Path(get_package_paths("pytun_pmd3")[1]) / "wintun"
    binaries.append(
        (str(wintun / "bin/amd64/wintun.dll"), "pytun_pmd3/wintun/bin/amd64")
    )
    data.append((str(wintun / "LICENSE.txt"), "pytun_pmd3/wintun"))

a = Analysis(
    [str(root / "src/main.py")],
    datas=data,
    binaries=binaries,
    hookspath=[str(root / "tools/pyinstaller-hooks")],
    excludes=[
        "PIL.ImageMath",
        "PIL._imagingmath",
        "tkinter",
        # pymobiledevice3's interactive CLI shell is not part of LocaPort.
        "IPython",
        "jedi",
    ],
)
if any(
    "imagingmath" in name.lower() or name == "PIL.ImageMath"
    for name, _, _ in a.pure + a.binaries
):
    raise RuntimeError("Unexpected Pillow ImageMath module in package")
if not any(
    "QtWebEngineProcess" in path for path, _, _ in a.binaries + a.datas
):
    raise RuntimeError("Missing the bundled Qt WebEngine helper")
if mac and not any(
    "libqtposition_cl.dylib" in path for path, _, _ in a.binaries
):
    raise RuntimeError("Missing the Qt Core Location plugin")
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries if windows else [],
    a.datas if windows else [],
    exclude_binaries=not windows,
    name=name,
    icon=str(root / "images/LocaPort.ico") if windows else None,
    console=not (windows or mac),
    upx=False,
)
if not windows:
    bundle = COLLECT(exe, a.binaries, a.datas, name=name, upx=False)
if mac:
    app = BUNDLE(
        bundle,
        name=name + ".app",
        icon=str(root / "images/LocaPort.icns"),
        bundle_identifier="com.github.masterzeon.locaport",
        version=version,
        info_plist={
            "CFBundleVersion": version,
            "CFBundleShortVersionString": version,
            "NSLocationUsageDescription": (
                "LocaPort uses your Mac's location to center the map. "
                "Map providers receive requests for the visible area."
            ),
            "NSLocalNetworkUsageDescription": (
                "LocaPort uses the local network to find and connect "
                "to your paired iPhone."
            ),
            "NSBonjourServices": [
                "_apple-mobdev2._tcp",
                "_remotepairing._tcp",
            ],
        },
    )
