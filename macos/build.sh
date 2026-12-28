#!/bin/bash
set -euo pipefail
export COPYFILE_DISABLE=1
src="$(cd "$(dirname "$0")" && pwd)"
root="$(dirname "$src")"
out="$root/build/拾影.app"
if [[ -e "$out" || -L "$out" ]]; then
  echo "目标已存在，请先移走旧的构建产物。" >&2
  exit 1
fi
if [[ $# -ne 2 || ! -x "$1/bin/python3.11" || ! -x "$2/ffmpeg" || ! -x "$2/ffprobe" ]]; then
  echo "用法 bash macos/build.sh 独立Python根目录 静态FFmpeg工具目录" >&2
  exit 2
fi
res="$out/Contents/Resources"
mkdir -p "$res" "$out/Contents/MacOS"
python3.11 "$src/stage.py" "$res" "$root/build/deps" "$1" "$2"
cp "$src/Info.plist" "$out/Contents/"
cp "$src/engine.py" "$src/local.py" "$root/shared/posts.py" "$root/LICENSE" "$root/THIRD_PARTY.md" "$res/"
cp -R "$root/shared/Icons" "$res/"
(cd "$root/build" && xcrun swift "$src/MakeIcon.swift")
cp "$root/build/AppIcon.icns" "$res/"
xcrun swiftc -swift-version 5 -target arm64-apple-macos14.0 \
  "$src/Downloads.swift" "$src/Components.swift" "$src/Preview.swift" "$src/ShiyingApp.swift" \
  -o "$out/Contents/MacOS/Shiying"
while IFS= read -r -d '' f; do
  codesign --force --sign - --timestamp=none "$f"
done < <(find "$res" -type f \( -name '*.so' -o -path '*/runtime/bin/*' \) -print0)
codesign --force --sign - --timestamp=none "$out"
codesign --verify --deep --strict "$out"
echo "$out"
