<p align="center"><img src="windows/logo.png" width="88" alt="拾影"></p>
<h1 align="center">拾影 · Shiying</h1>
<p align="center">把一段分享文案，变成电脑里按标题整理好的视频、图片和文字。</p>
<p align="center">
  <a href="https://github.com/white0ice/Shiying/releases/download/v1.2.0/Shiying-1.2.0-Windows-x64.exe"><b>下载 Windows x64</b></a>　·　
  <a href="https://github.com/white0ice/Shiying/releases/download/v1.2.0/Shiying-1.2.0-macOS-arm64.dmg"><b>下载 macOS Apple 芯片版</b></a>　·　
  <a href="https://github.com/white0ice/Shiying/releases">版本记录</a>
</p>

拾影是一款面向 Windows 和 macOS 的开源桌面下载工具。复制抖音、小红书、Instagram 或 X 的分享文案，整段粘贴即可预览作品，无需先把链接挑出来。视频可以选画质、单独提取声音或只保存画面。遇到图文，拾影会按作品标题建文件夹，把图片按原顺序编号，和正文放在一起。

| 白天 · 粘贴与归档 | 夜间 · 预览与选择画质 |
| :---: | :---: |
| ![白天模式下的作品输入与下载列表](docs/day.png) | ![夜间模式下的视频画质和声音选项](docs/night.png) |

*截图使用 Windows 版界面和示例数据。macOS 版使用原生 SwiftUI 界面。*

## 三步保存一条作品

1. 在平台里选择「分享 → 复制链接」，把链接或整段文案粘贴到拾影。多条链接可以分行粘贴。
2. 核对标题和预览。视频可选「视频含声音」「仅声音」「无声视频」和平台提供的清晰度。包含图片和视频的混合帖可按预览选项切换。
3. 选好保存位置，点击下载。下载完成后可直接打开文件或所在文件夹。已保存的视频还可以在本地另存为较低分辨率，或单独提取 M4A 音频。

例如，一条有三张照片的图文会保存成下面的样子。

```text
夏天的城市漫步/
├── 01.jpg
├── 02.jpg
├── 03.jpg
└── 文案.txt
```

没有独立标题时，拾影优先取文案首句。同名文件夹会追加 `(2)`、`(3)`。图片按平台提供的格式保存，整组校验通过后再放入目标目录。

## 下载和安装

| 系统 | 安装方法 |
| --- | --- |
| Windows 10 / 11，Intel 或 AMD 64 位 | [下载 EXE](https://github.com/white0ice/Shiying/releases/download/v1.2.0/Shiying-1.2.0-Windows-x64.exe)，双击后按中文向导安装。默认保存到「下载」里的「拾影下载」。 |
| macOS 14 及以上，Apple 芯片 | [下载 DMG](https://github.com/white0ice/Shiying/releases/download/v1.2.0/Shiying-1.2.0-macOS-arm64.dmg)，打开磁盘映像，把「拾影」拖入 Applications。 |

两个版本均内置 Python 和 FFmpeg。Windows 安装程序尚未做发布者签名，Mac 应用使用本地签名，尚未经过 Apple 公证。系统可能提示未知发布者或阻止首次打开。请从本仓库下载并核对 [SHA-256 校验值](https://github.com/white0ice/Shiying/releases/download/v1.2.0/SHA256SUMS.txt)。

## 平台与使用边界

- **图文**　适配抖音、小红书、Instagram 单图与轮播、X 帖子。优先使用新复制的完整分享文案。动态照片的视频部分和图文配乐不随图片保存。
- **视频**　支持解析上述平台和哔哩哔哩、YouTube 等站点的公开链接。实际可用性取决于作品、地区和平台访问条件。分辨率按短边标注，竖屏 720 × 1280 对应 720p。
- **隐私**　应用直接请求内容平台及其媒体服务器，不读取浏览器密码或登录 Cookie。本地偏好保存显示模式、保存目录和近期完成文件的路径与平台，不保存下载网址。
- **权限**　请仅保存自己有权下载的内容。需要登录、验证、付费或受访问保护的作品可能无法获取。遇到失效链接，可先回到原平台确认公开状态并重新复制。

## 开发与反馈

[构建与测试指南](docs/BUILD.md) · [第三方组件与源码](THIRD_PARTY.md) · [提交问题](https://github.com/white0ice/Shiying/issues)

反馈问题时，请注明系统版本、拾影版本、平台、作品类型和错误提示。公开提问前请移除账号信息、私人路径、Cookie 及链接中的私密参数。

拾影的原创代码以 [MIT 许可证](LICENSE) 发布。感谢 [youtube-dl](https://github.com/ytdl-org/youtube-dl)、[yt-dlp](https://github.com/yt-dlp/yt-dlp)、[FFmpeg](https://ffmpeg.org/)、[Qt for Python](https://www.qt.io/qt-for-python) 和 [Simple Icons](https://simpleicons.org/)。
