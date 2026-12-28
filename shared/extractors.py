"""用经过校验的上游源码生成两个平台共用的 extractors.zip。"""
import hashlib
from pathlib import Path
import sys
from zipfile import ZipFile, ZIP_DEFLATED

def verified(path, expected):
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise SystemExit(f'文件校验失败 {path.name}')
    return ZipFile(path)

def build(directory):
    upstream = directory / 'youtube-dl.zip'
    wheel = directory / 'yt_dlp-2026.12.12-py3-none-any.whl'
    with (verified(upstream, '821fe6431d0bbd528e0f4192849c93114fa21d84018004d045750d04fd0ed907') as youtube,
          verified(wheel, '76b13e5485f34841bf10807be1103bb9d8e0551c0aef9aedbfd0e8eb69d9d974') as ytdlp,
          ZipFile(directory/'extractors.zip', 'x', compression=ZIP_DEFLATED) as out):
        for item in youtube.infolist():
            name = item.filename.partition('/')[2]
            if name == 'LICENSE':
                name = 'youtube-dl-LICENSE.txt'
            if not item.is_dir() and name.startswith(('youtube_dl/', 'youtube-dl-LICENSE.txt')):
                out.writestr(name, youtube.read(item))
        for item in ytdlp.infolist():
            if not item.is_dir() and item.filename.startswith(('yt_dlp/', 'yt_dlp-2026.12.12.dist-info/')):
                out.writestr(item.filename, ytdlp.read(item))
        out.write(Path(__file__).with_name('douyin.py'), 'douyin.py')

if __name__ == '__main__':
    build(Path(sys.argv[1]))
