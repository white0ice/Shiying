# 第三方组件与源码

拾影的 MIT 许可适用于本项目原创代码。第三方组件、平台名称和标识保留各自的许可与权利。发布包中可单独替换 FFmpeg 可执行文件以及 Qt 动态库，允许为调试替换库而进行的逆向工程。

## 下载与界面

- [youtube-dl](https://github.com/ytdl-org/youtube-dl/tree/41b8560994f9c9a6d1591cd48e0b5d768634b100) 和 [yt-dlp 2026.12.12](https://github.com/yt-dlp/yt-dlp/tree/2026.12.12) 的 Python 源码及许可随包提供，见 vendor 下的 youtube-dl-LICENSE.txt 与 yt_dlp 的 dist-info。
- Windows 使用 [Python 3.13.16](https://www.python.org/downloads/release/python-31316/)，macOS 使用 [Python 3.11.15](https://www.python.org/downloads/release/python-31115/) 的 [独立发行版](https://github.com/astral-sh/python-build-standalone)。许可见各自的 LICENSE.txt。
- Windows 通过动态链接使用 [Qt 6.10.3](https://download.qt.io/archive/qt/6.10/6.10.3/) 和 [PySide6 / Shiboken6](https://download.qt.io/official_releases/QtForPython/pyside6/)，按 LGPLv3 提供。相关许可见 windows/licenses。预览使用 [Qt Multimedia](https://code.qt.io/cgit/qt/qtmultimedia.git/) 随附的 FFmpeg 动态库。
- Python 依赖的版本、哈希见 [Windows 清单](windows/wheels.txt) 和 [macOS 清单](macos/requirements.txt)。许可保留在 vendor 内的各 dist-info 目录中。部分依赖包括 [Mutagen 1.48.1](https://pypi.org/project/mutagen/1.48.1/#files)、[curl_cffi](https://github.com/lexiforest/curl_cffi)、[Requests](https://github.com/psf/requests) 和 [certifi](https://github.com/certifi/python-certifi)。
- 平台图标来自 [Simple Icons](https://github.com/simple-icons/simple-icons)，仅用于指示内容来源。拾影与这些平台没有隶属关系。

## FFmpeg 和 FFprobe

应用将 FFmpeg 和 FFprobe 作为独立进程调用。在相应的程序目录运行 ffmpeg -version 可查看编译参数，运行 ffmpeg -L 可查看许可信息。

- Windows 使用 [Gyan 9.1 essentials](https://www.gyan.dev/ffmpeg/builds/) 静态发行版，GPLv3，见 [上游对应源码](https://github.com/FFmpeg/FFmpeg/tree/74e4393595) 和安装目录的 licenses/FFmpeg-README.txt、licenses/FFmpeg-LICENSE。
- macOS 使用 [FFmpeg 9.0](https://ffmpeg.org/releases/ffmpeg-9.0.tar.xz)，启用 GPL、[x264](https://code.videolan.org/videolan/x264) 和 [libvpx 1.17.0](https://github.com/webmproject/libvpx/tree/v1.17.0)，使用系统 zlib。构建选项为 `--enable-gpl --enable-libx264 --enable-libvpx --enable-zlib --disable-doc --disable-debug --disable-network --disable-autodetect`。打包脚本对副本中的本机编译前缀作了匿名化处理。GPLv2 许可文本见应用资源内 vendor/mutagen-1.48.1.dist-info/licenses/COPYING。
