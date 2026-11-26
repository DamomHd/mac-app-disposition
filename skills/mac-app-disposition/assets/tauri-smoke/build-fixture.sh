#!/bin/sh
set -eu
cd "$(dirname "$0")"
"$HOME/.cargo/bin/cargo" build --offline --locked
app="$PWD/dist/TauriDispositionFixture.app"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
cp target/debug/tauri-disposition-fixture "$app/Contents/MacOS/TauriDispositionFixture"
"$HOME/.cargo/bin/rustc" src/sidecar.rs -o "$app/Contents/MacOS/fixture-sidecar"
cp fixture-message.txt "$app/Contents/Resources/fixture-message.txt"
cat > "$app/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleDevelopmentRegion</key><string>en</string>
<key>CFBundleDisplayName</key><string>TauriDispositionFixture</string>
<key>CFBundleExecutable</key><string>TauriDispositionFixture</string>
<key>CFBundleIdentifier</key><string>local.codex.tauri-disposition-fixture</string>
<key>CFBundleInfoDictionaryVersion</key><string>6.0</string>
<key>CFBundleName</key><string>TauriDispositionFixture</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>0.1.0</string>
<key>CFBundleVersion</key><string>1</string>
<key>LSMinimumSystemVersion</key><string>10.13</string>
<key>LSUIElement</key><true/>
<key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST
printf '%s\n' "$app"
