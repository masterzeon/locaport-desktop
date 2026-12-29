#!/usr/bin/env bash
# Compile the web mark for the desktop packages. Run on macOS with
# librsvg and ImageMagick installed. No conversion tools ship in the app.
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
icons="$work/LocaPort.iconset"
mkdir "$icons"
source_svg=src/static/mark.svg

# PNGs for desktop launchers, the status window and the system tray.
for size in 16 20 24 32 40 48 64 96 128 256 512; do
    rsvg-convert -w "$size" -h "$size" "$source_svg" -o "$work/$size.png"
done
cp "$work/512.png" images/LocaPort.png
cp "$work/48.png" images/status.png
cp "$work/16.png" images/tray.png
magick "$work"/{16,20,24,32,40,48,64,96,128,256}.png -strip "$work/LocaPort.ico"

# Leave space around the macOS mark for its neighbours in the Dock.
for size in 16 32 128 256 512; do
    for scale in 1 2; do
        pixels=$((size * scale))
        margin=$(((pixels * 100 + 512) / 1024))
        side=$((pixels - 2 * margin))
        suffix=""
        if [[ $scale == 2 ]]; then suffix="@2x"; fi
        rsvg-convert -w "$side" -h "$side" --page-width "$pixels" \
            --page-height "$pixels" --left "$margin" --top "$margin" \
            "$source_svg" -o "$icons/icon_${size}x${size}${suffix}.png"
    done
done
iconutil -c icns -o "$work/LocaPort.icns" "$icons"
cp "$work/LocaPort.ico" "$work/LocaPort.icns" images/
