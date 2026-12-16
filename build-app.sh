#!/bin/bash
# 在 Mac 上编译原生窗口 App / Build the native-window macOS app
set -e
cd "$(dirname "$0")"
APP="$HOME/Desktop/重复文件整理.app"
pkill -f "重复文件整理.app/Contents/MacOS/DuplicateFinder" || true
sleep 1
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp dedupe.py "$APP/Contents/Resources/dedupe.py"
cp main.swift "$APP/Contents/Resources/main.swift"
cat > "$APP/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleName</key><string>重复文件整理</string>
<key>CFBundleDisplayName</key><string>重复文件整理</string>
<key>CFBundleIdentifier</key><string>com.nuobu.duplicatefinder</string>
<key>CFBundleVersion</key><string>4.2</string>
<key>CFBundleShortVersionString</key><string>4.2</string>
<key>CFBundleExecutable</key><string>DuplicateFinder</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>LSMinimumSystemVersion</key><string>11.0</string>
<key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST
swiftc -O main.swift -framework Cocoa -framework WebKit -o "$APP/Contents/MacOS/DuplicateFinder"
codesign --force --deep --sign - "$APP"
xattr -dr com.apple.quarantine "$APP" || true
echo "已生成 / Built: $APP"
open "$APP"
