#!/bin/sh
# Builds the portable Windows executable from Linux, with Windows Python running under Wine
# in a container (podman or docker). Result: dist/taggpx-<version>-windows-x64.exe
# On Windows itself, use packaging\build-windows.ps1 instead.
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
IMAGE=${TAGGPX_WINE_IMAGE:-docker.io/tobix/pywine:3.12}

if [ -z "${TAGGPX_IN_CONTAINER:-}" ]; then
  ENGINE=$(command -v podman || command -v docker || true)
  [ -n "$ENGINE" ] || { echo "podman or docker is required" >&2; exit 1; }
  OWNER=""
  case "$ENGINE" in *docker) OWNER="$(id -u):$(id -g)" ;; esac
  echo ">> building in a container ($ENGINE, $IMAGE)"
  exec "$ENGINE" run --rm -v "$ROOT:/src:Z" -e TAGGPX_IN_CONTAINER=1 -e HOST_OWNER="$OWNER" \
    "$IMAGE" sh /src/packaging/build-windows-wine.sh
fi

export WINEDEBUG=-all
BUILD="$ROOT/packaging/build"
mkdir -p "$BUILD" "$ROOT/dist"
WORK=$(mktemp -d)
mkdir "$WORK/src"
(cd "$ROOT" && tar cf - --exclude=./.git --exclude=./.venv --exclude=./dist --exclude=./packaging/build \
  --exclude='*.egg-info' --exclude=__pycache__ .) | (cd "$WORK/src" && tar xf -)
VERSION=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$ROOT/taggpx/__init__.py")

echo ">> ExifTool for Windows"
if [ ! -f "$BUILD/exiftool-windows/exiftool.exe" ]; then
  ET_VER=$(curl -fsSL https://exiftool.org/ver.txt | tr -d '[:space:]')
  curl -fsSL -o "$WORK/et.zip" "https://sourceforge.net/projects/exiftool/files/exiftool-${ET_VER}_64.zip/download"
  unzip -q "$WORK/et.zip" -d "$WORK/et"
  SRC=$(find "$WORK/et" -mindepth 1 -maxdepth 1 -type d | head -1)
  rm -rf "$BUILD/exiftool-windows"
  mkdir -p "$BUILD/exiftool-windows"
  cp "$SRC/exiftool(-k).exe" "$BUILD/exiftool-windows/exiftool.exe"
  cp -r "$SRC/exiftool_files" "$BUILD/exiftool-windows/"
fi
mkdir -p "$WORK/src/packaging/build"
cp -r "$BUILD/exiftool-windows" "$WORK/src/packaging/build/"

echo ">> Python packages (Windows, under Wine)"
cd "$WORK/src"
# Qt >= 6.10 for Windows needs the system ICU (icuuc.dll) that Wine lacks: PyInstaller
# could not inspect it, so the cross-build uses PySide6 6.9 (build-windows.ps1 uses the latest)
echo "PySide6-Essentials<6.10" > "$WORK/constraints.txt"
wine python -m pip install -q --disable-pip-version-check -c "Z:$WORK/constraints.txt" ".[build]"

echo ">> PyInstaller"
TAGGPX_ONEFILE=1 wine pyinstaller --noconfirm --log-level WARN --distpath "Z:$WORK/dist" \
  --workpath "Z:$WORK/work" packaging/taggpx.spec
OUT="$ROOT/dist/taggpx-$VERSION-windows-x64.exe"
cp "$WORK/dist/taggpx.exe" "$OUT"
if [ -n "${HOST_OWNER:-}" ]; then chown -R "$HOST_OWNER" "$ROOT/dist" "$BUILD"; fi
rm -rf "$WORK"
echo ">> $OUT"
