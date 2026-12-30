"""Generate the release body from this version's changes and actual assets."""

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def highlights(tag, changelog):
    sections = re.split(r"^## (\S+)\s*$", changelog, flags=re.MULTILINE)
    for heading, body in zip(sections[1::2], sections[2::2], strict=True):
        if heading == tag and body.strip():
            return body.strip()
    # Allow a new version with no curated entry to use its commit summaries.
    previous = subprocess.run(
        [
            "git",
            "describe",
            "--tags",
            "--abbrev=0",
            "--match",
            "v[0-9]*",
            "HEAD^",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    revision = (
        [previous.stdout.strip() + "..HEAD"]
        if previous.returncode == 0
        else ["-1", "HEAD"]
    )
    return subprocess.check_output(
        ["git", "log", "--first-parent", "--format=- %s", *revision],
        cwd=ROOT,
        text=True,
    ).strip()


def render(tag, changes, directory):
    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag):
        raise ValueError("Expected vX.Y.Z")
    downloads = {
        "Windows x64": [f"LocaPort-Windows-{tag}.exe"],
        "macOS Apple Silicon": [
            f"LocaPort-macos-arm64-{tag}.dmg",
            f"LocaPort-macos-arm64-{tag}.app.zip",
        ],
        "macOS Intel": [
            f"LocaPort-macos-x64-{tag}.dmg",
            f"LocaPort-macos-x64-{tag}.app.zip",
        ],
        "Ubuntu x64": [f"LocaPort-ubuntu-{tag}.zip"],
        "GPLv3 source and build instructions": [f"LocaPort-source-{tag}.zip"],
        "SHA-256 checksums": ["SHA256SUMS.txt"],
    }
    required = {name for group in downloads.values() for name in group}
    present = {
        path.name
        for path in directory.iterdir()
        if path.is_file() and path.stat().st_size
    }
    if required != present:
        raise ValueError(f"Unexpected or missing assets: {required ^ present}")
    files = [
        f"- **{label}** — " + " or ".join(f"`{name}`" for name in names)
        for label, names in downloads.items()
    ]
    source = f"https://github.com/masterzeon/locaport-desktop/blob/{tag}"
    return "\n".join(
        [
            f"# LocaPort Desktop {tag} 🌍",
            "",
            "**Simulate iPhone locations on Windows, macOS and Ubuntu.**",
            "",
            "---",
            "",
            f"### 🔧 New in {tag}",
            "",
            changes,
            "",
            "---",
            "",
            f"### 🗺️ Included in {tag}",
            "",
            "- Enter coordinates, search by name or double-click the map.",
            "- Draw a route or load a GPX track and choose a playback speed.",
            "- Connect by USB or paired Wi-Fi. No account or paid features.",
            "- On iOS 16 or later, enable [Developer Mode]"
            "(https://developer.apple.com/documentation/xcode/"
            "enabling-developer-mode-on-a-device/). "
            f"[Missing the switch?]({source}/FAQ.md"
            "#enable-developer-mode-on-iphone)",
            "",
            "---",
            "",
            f"### 📦 Official installers and downloads (`{tag}`)",
            "",
            *files,
            "",
            "On Mac, choose either the DMG or the app ZIP for your processor.",
            "The Mac apps use ad hoc signatures without Apple notarization.",
            "The Windows executable is unsigned. Verify downloads before use.",
            "",
            f"[Setup and usage]({source}/README.md) · "
            f"[Troubleshooting]({source}/FAQ.md) · "
            f"[Credits and license]({source}/NOTICE.md)",
            "",
        ]
    )


if __name__ == "__main__":
    version = (ROOT / "CURRENT_VERSION").read_text().strip()
    tag = f"v{version}"
    changes = highlights(
        tag, (ROOT / "CHANGELOG.md").read_text(encoding="utf8")
    )
    print(render(tag, changes, ROOT / "dist"))
