#!/usr/bin/env bash
# Prepare x86_64 Python and its native dependencies on an Apple Silicon CI host.
set -euo pipefail

[[ $(uname -m) == arm64 ]] && /usr/bin/arch -x86_64 /usr/bin/true || {
  echo "This Intel build requires an Apple Silicon runner with Rosetta." >&2
  exit 1
}
work=$(mktemp -d "${RUNNER_TEMP:?}/locaport-intel.XXXXXXXX")
lock="$PWD/requirements-build.lock"
cd "$work"

fetch() {
  local dir=$1 url=$2 sha=$3
  curl --proto '=https' --retry 3 -fsSL "$url" -o "$dir.tar"
  echo "$sha  $dir.tar" | shasum -a 256 --check
  mkdir "$dir"
  tar -xf "$dir.tar" --strip-components=1 -C "$dir"
}

# cryptography has no Intel wheel for the version pinned by this release.
# Use Intel Rust binaries under Rosetta and a static Intel OpenSSL build.
rust=https://static.rust-lang.org/dist/2026-12-24
target=1.101.0-x86_64-apple-darwin
fetch rustc "$rust/rustc-$target.tar.xz" \
  d61902508b0d27d80202540b96326879125dbb2c64c87094f095b471d6084f13
fetch rust-std "$rust/rust-std-$target.tar.xz" \
  7ba6198488cbb87776cabcb0b711f885a2f3e7fa8ec33b121c48f52c880a01f3
fetch cargo "$rust/cargo-$target.tar.xz" \
  af6b1252140c0588bb43a0e443844dc7969996afc3212ffcccee4a2fc3d28fa9
for component in rustc rust-std cargo; do
  (cd "$component" && ./install.sh --prefix="$work/rust" --disable-ldconfig)
done
export PATH="$work/rust/bin:$PATH"

openssl=https://github.com/openssl/openssl/releases/download/openssl-3.5.10
fetch openssl "$openssl/openssl-3.5.10.tar.gz" \
  809c73022dfbda5dc7c6c6908cb838d59cbbace61c02f4e6b5cbf0b3c456ca03
export OPENSSL_DIR="$work/libssl" OPENSSL_STATIC=1
(
  cd openssl
  ./Configure darwin64-x86_64-cc no-shared no-module no-tests --prefix="$OPENSSL_DIR"
  make -s -j4 build_libs
  make -s install_dev
)

export ARCHFLAGS="-arch x86_64" MACOSX_DEPLOYMENT_TARGET=12.0
export UV_PYTHON_INSTALL_DIR="$work/python"
uv python install cpython-3.12-macos-x86_64-none --no-bin
uv venv --python cpython-3.12-macos-x86_64-none "$work/venv"
uv pip install --python "$work/venv/bin/python" -r "$lock"
"$work/venv/bin/python" -c 'import platform; assert platform.machine() == "x86_64"'
echo "$work/venv/bin" >> "${GITHUB_PATH:?}"
