# 从源码构建拾影 1.2.0

在仓库根目录执行。以下命令使用 Bash 与 Python 3.11。构建产物放在 `build/`，请使用干净的工作目录。图标和内置解析模块都可从源码生成。无需将个人下载目录、浏览器资料或账号配置复制到项目中。

## 共用下载模块

```bash
set -eu
mkdir -p build/deps
curl -fL https://codeload.github.com/ytdl-org/youtube-dl/zip/41b8560994f9c9a6d1591cd48e0b5d768634b100 -o build/deps/youtube-dl.zip
python3.11 -m pip download --only-binary=:all: --no-deps yt-dlp==2026.12.12 -d build/deps
python3.11 shared/extractors.py build/deps
```

`shared/extractors.py` 校验两个上游包的 SHA-256，保留解析源码、许可和抖音分享适配模块。`shared/posts.py` 负责小红书、Instagram、X 的图文解析。两个平台都使用 JSON 行与各自的下载进程通信。

## macOS 14+ · arm64

需要 Xcode 命令行工具、uv 和两个独立运行的 Apple 芯片版静态工具 ffmpeg、ffprobe。可用 `otool -L` 核对它们不依赖开发机上的非系统动态库。下例假定工具目录在 `$FFBIN`。发布包的编译选项见[组件说明](../THIRD_PARTY.md)。

```bash
uv python install 3.11.15
PYROOT="$(dirname "$(dirname "$(uv python find --managed-python 3.11.15)")")"
python3.11 -m pip download --no-deps --only-binary=:all: --require-hashes -r macos/requirements.txt -d build/deps/mac
bash macos/build.sh "$PYROOT" "$FFBIN"
codesign --verify --deep --strict "build/拾影.app"
mkdir -p build/disk
ditto --norsrc --noextattr --noacl "build/拾影.app" "build/disk/拾影.app"
ln -s /Applications build/disk/Applications
hdiutil create -srcfolder build/disk -fs HFS+ -format UDZO -volname "拾影 1.2.0" build/Shiying-1.2.0-macOS-arm64.dmg
hdiutil verify build/Shiying-1.2.0-macOS-arm64.dmg
```

构建脚本以 SwiftUI 编译前端，运行 `MakeIcon.swift` 生成图标，并在写入运行时后执行本地签名。公开版使用独立的 `io.github.white0ice.shiying` 标识，早期本地构建的偏好与记录不会自动导入。

## Windows 10 / 11 · x64

可在 macOS 上交叉构建。需要 Zig 0.13.0 与 NSIS 3.13，确保 `zig` 和 `makensis` 在 PATH 中。`windows/launcher.res` 来自同目录的 launcher.rc、app.manifest 和 app.ico。修改资源后，在 windows 目录使用支持 Windows 资源的工具链重新编译，例如 `zig rc /fo launcher.res launcher.rc`。

```bash
python3.11 -m pip download --only-binary=:all: --platform win_amd64 --python-version 3.13 --implementation cp --abi cp313 --abi abi3 --abi none --no-deps --require-hashes -r windows/wheels.txt -d build/deps/wheels
curl -fL https://www.python.org/ftp/python/3.13.16/python-3.13.16-embed-amd64.zip -o build/deps/python313.zip
curl -fL https://www.gyan.dev/ffmpeg/builds/packages/ffmpeg-9.1-essentials_build.zip -o build/deps/ffmpeg-9.1.zip
zig build-exe -target x86_64-windows-gnu -O ReleaseSmall -fstrip -lc -luser32 --subsystem windows windows/launcher.c windows/launcher.res -femit-bin=build/Shiying.exe
python3.11 windows/stage.py build/deps build/Shiying.exe build/release
makensis -INPUTCHARSET UTF8 "-DPAYLOAD=$PWD/build/release" "-DOUTPUT=$PWD/build/Shiying-1.2.0-Windows-x64.exe" windows/installer.nsi
```

程序使用 PySide6 Widgets，内嵌 Python 3.13。NSIS 按当前用户安装。卸载清单只列出程序文件。

## 测试

macOS 在构建完成后执行下列命令。需要指定其他资源目录时可设置 `SHIYING_RUNTIME`。

```bash
for suite in test_album test_posts; do
  "build/拾影.app/Contents/Resources/runtime/bin/python3.11" -IBS "tests/$suite.py"
done
```

Windows 安装完成后在源码目录中运行 PowerShell。界面测试只会在本机回环地址提供自备的 MP4 测试片，要求含音轨且短边至少为 480。符号链接测试需要系统允许创建符号链接。

```powershell
$runtime = "$env:LOCALAPPDATA\Programs\Shiying"
$env:Path = "$runtime;$env:Path"
& "$runtime\python.exe" -IBS -X utf8 tests\test_posts.py
& "$runtime\python.exe" -IBS -X utf8 tests\test_album.py
& "$runtime\python.exe" -IBS -X utf8 tests\test_desktop.py "C:\测试\样片.mp4"
```

1.2.0 的 Windows 版在 Wine 11.23 完成安装、启动、卸载和本地样片导出验证，尚未在 Windows 实机验证。图文测试使用模拟数据，不代表每个平台的全部在线作品均可下载。
