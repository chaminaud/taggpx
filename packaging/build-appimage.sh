#!/bin/sh
# Builds dist/taggpx-<version>-x86_64.AppImage
#
#   packaging/build-appimage.sh           build inside an Ubuntu 22.04 container (podman or docker):
#                                         glibc 2.35, so the AppImage runs on Ubuntu 22.04+, Debian 12+,
#                                         Fedora 36+, openSUSE Leap 15.6+, Arch…
#   packaging/build-appimage.sh --native  build with the local python3 (runs on this glibc or newer)
#
# The AppImage bundles Python, Qt (PySide6) and ExifTool's Perl library; ExifTool runs with the
# system's perl (present on almost every distribution), or the system exiftool if there is no perl.
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
IMAGE=${TAGGPX_BUILD_IMAGE:-docker.io/library/ubuntu:22.04}

if [ "${1:-}" != "--native" ] && [ -z "${TAGGPX_IN_CONTAINER:-}" ]; then
  ENGINE=$(command -v podman || command -v docker || true)
  if [ -n "$ENGINE" ]; then
    echo ">> building in a container ($ENGINE, $IMAGE)"
    OWNER=""
    # rootful docker: give the results back to the user (rootless podman maps root to the user)
    case "$ENGINE" in *docker) OWNER="$(id -u):$(id -g)" ;; esac
    exec "$ENGINE" run --rm -v "$ROOT:/src:Z" -e TAGGPX_IN_CONTAINER=1 -e HOST_OWNER="$OWNER" \
      "$IMAGE" sh /src/packaging/build-appimage.sh
  fi
  echo ">> neither podman nor docker found: native build"
fi

if [ -n "${TAGGPX_IN_CONTAINER:-}" ]; then
  # Qt's X11 / Wayland dependencies: PyInstaller bundles the ones not always present on desktops
  apt_install() {
    apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends "$@"
  }
  PKGS="
    python3 python3-venv libpython3.10 curl ca-certificates file binutils libgl1 libegl1 libglib2.0-0 libfontconfig1 libfreetype6 libdbus-1-3 \
    libxkbcommon0 libxkbcommon-x11-0 libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 \
    libxcb-randr0 libxcb-render-util0 libxcb-shape0 libxcb-xinerama0 libxcb-xkb1 libxcb-xfixes0 \
    libxcb-shm0 libxcb-sync1 libxcb-render0 libx11-xcb1 libwayland-client0 libwayland-cursor0 \
    libwayland-egl1"
  # shellcheck disable=SC2086
  apt_install $PKGS >/dev/null || { sleep 20; apt_install $PKGS >/dev/null; }
fi

WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
BUILD="$ROOT/packaging/build"
mkdir -p "$BUILD" "$ROOT/dist"

# sources copied so that the build writes nothing in the working tree (except dist/ and packaging/build/)
mkdir "$WORK/src"
(cd "$ROOT" && tar cf - --exclude=./.git --exclude=./.venv --exclude=./dist --exclude=./packaging/build \
  --exclude='*.egg-info' --exclude=__pycache__ .) | (cd "$WORK/src" && tar xf -)
VERSION=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$ROOT/taggpx/__init__.py")

echo ">> Python environment"
python3 -m venv "$WORK/venv"
"$WORK/venv/bin/python" -m pip install -q --upgrade pip
"$WORK/venv/bin/python" -m pip install -q "$WORK/src[build]"

echo ">> ExifTool (Perl library)"
if [ ! -x "$BUILD/exiftool-linux/exiftool" ]; then
  ET_VER=$(curl -fsSL https://exiftool.org/ver.txt | tr -d '[:space:]')
  curl -fsSL -o "$WORK/et.tar.gz" \
    "https://sourceforge.net/projects/exiftool/files/Image-ExifTool-$ET_VER.tar.gz/download"
  tar xzf "$WORK/et.tar.gz" -C "$WORK"
  rm -rf "$BUILD/exiftool-linux"
  mkdir -p "$BUILD/exiftool-linux"
  cp "$WORK/Image-ExifTool-$ET_VER/exiftool" "$BUILD/exiftool-linux/"
  cp -r "$WORK/Image-ExifTool-$ET_VER/lib" "$BUILD/exiftool-linux/"
  cp "$WORK/Image-ExifTool-$ET_VER/README" "$BUILD/exiftool-linux/README.txt"
fi
mkdir -p "$WORK/src/packaging/build"
cp -r "$BUILD/exiftool-linux" "$WORK/src/packaging/build/"

echo ">> PyInstaller"
(cd "$WORK/src" && "$WORK/venv/bin/pyinstaller" --noconfirm --log-level WARN \
  --distpath "$WORK/pyi-dist" --workpath "$WORK/pyi-work" packaging/taggpx.spec)

echo ">> AppDir"
APPDIR="$WORK/taggpx.AppDir"
mkdir -p "$APPDIR/usr/lib" "$APPDIR/usr/share/applications" "$APPDIR/usr/share/icons/hicolor/256x256/apps"
cp -r "$WORK/pyi-dist/taggpx" "$APPDIR/usr/lib/taggpx"
cp "$ROOT/packaging/taggpx.desktop" "$APPDIR/taggpx.desktop"
cp "$ROOT/packaging/taggpx.desktop" "$APPDIR/usr/share/applications/"
cp "$ROOT/taggpx/resources/taggpx.png" "$APPDIR/taggpx.png"
cp "$ROOT/taggpx/resources/taggpx.png" "$APPDIR/usr/share/icons/hicolor/256x256/apps/"
ln -s taggpx.png "$APPDIR/.DirIcon"
cat > "$APPDIR/AppRun" <<'APPRUN'
#!/bin/sh
HERE=$(dirname "$(readlink -f "$0")")
exec "$HERE/usr/lib/taggpx/taggpx" "$@"
APPRUN
chmod +x "$APPDIR/AppRun"

echo ">> appimagetool"
TOOL="$BUILD/appimagetool-x86_64.AppImage"
if [ ! -x "$TOOL" ]; then
  curl -fsSL -o "$TOOL" \
    https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage
  chmod +x "$TOOL"
fi
OUT="$ROOT/dist/taggpx-$VERSION-x86_64.AppImage"
ARCH=x86_64 APPIMAGE_EXTRACT_AND_RUN=1 "$TOOL" --no-appstream "$APPDIR" "$OUT"

if [ -n "${HOST_OWNER:-}" ]; then
  chown -R "$HOST_OWNER" "$ROOT/dist" "$BUILD"
fi
echo ">> $OUT"
