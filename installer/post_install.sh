#!/bin/bash
# Runs once after the installer has unpacked the conda environment into $PREFIX.
set -u
PY="$PREFIX/bin/python"

# 1) Install SmartPhylo Build itself (offline, from the bundled wheel)
"$PY" -m pip install --no-deps --no-index --no-warn-script-location "$PREFIX"/share/smartphylo/smartphylo_build-*.whl || exit 1
PKG="$(cd / && "$PY" -I -c 'import os, smartphylo_build; print(os.path.dirname(smartphylo_build.__file__))')"
VIEW="$PKG/assets/SmartPhylo.html"
ICONS="$PKG/assets/icons"

# 2) Launcher that puts this environment's tools (augur, mafft, iqtree, seqkit) first on PATH
cat > "$PREFIX/bin/smartphylo-build-launch" <<LAUNCH
#!/bin/bash
export PATH="$PREFIX/bin:\$PATH"
exec "$PREFIX/bin/smartphylo-build" "\$@"
LAUNCH
chmod +x "$PREFIX/bin/smartphylo-build-launch"

# 3) Shortcuts (never fail the install because of a shortcut)
HOME_DIR="${HOME:-}"
case "$HOME_DIR" in ""|/var/root|/root) HOME_DIR="$(dirname "$PREFIX")";; esac

mac_app() {   # mac_app "<App Name>" <exec name> <icon name> <command...>
  local APP="$HOME_DIR/Applications/$1.app" EXE="$2" ICN="$3"; shift 3
  mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources" || return 0
  printf '#!/bin/bash\nexec %s\n' "$*" > "$APP/Contents/MacOS/$EXE"
  chmod +x "$APP/Contents/MacOS/$EXE"
  cp "$ICONS/$ICN.icns" "$APP/Contents/Resources/AppIcon.icns" 2>/dev/null || true
  cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>$1</string>
  <key>CFBundleDisplayName</key><string>$1</string>
  <key>CFBundleIdentifier</key><string>io.github.smartphylo.$ICN</string>
  <key>CFBundleExecutable</key><string>$EXE</string>
  <key>CFBundleIconFile</key><string>AppIcon</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>LSMinimumSystemVersion</key><string>11.0</string>
  <key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST
  touch "$APP"   # make Finder pick up the icon
}

linux_entry() {   # linux_entry <file> "<Name>" "<Comment>" "<Exec>" <icon>
  local DESK="$HOME_DIR/.local/share/applications"
  mkdir -p "$DESK" || return 0
  cat > "$DESK/$1.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=$2
Comment=$3
Exec=$4
Icon=$ICONS/$5-256.png
Terminal=false
Categories=Science;Biology;
DESKTOP
}

if [ "$(uname)" = "Darwin" ]; then
  mac_app "SmartPhylo Build" SmartPhyloBuild build "\"$PREFIX/bin/smartphylo-build-launch\" \"\$@\"" 2>/dev/null || true
  mac_app "SmartPhylo View"  SmartPhyloView  view  "/usr/bin/open \"$VIEW\"" 2>/dev/null || true
else
  linux_entry smartphylo-build "SmartPhylo Build" "Build phylogenetic and time trees (Nextstrain Augur)" \
    "\"$PREFIX/bin/smartphylo-build-launch\"" build 2>/dev/null || true
  linux_entry smartphylo-view "SmartPhylo View" "View and style phylogenetic trees" \
    "xdg-open \"$VIEW\"" view 2>/dev/null || true
fi
exit 0
