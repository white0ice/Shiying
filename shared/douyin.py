"""将公开抖音分享页中的单条视频交给本地 youtube-dl。"""
import json
import logging
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / '视频下载'
sys.path.insert(0, str(ROOT / 'youtube-dl'))
from youtube_dl import YoutubeDL
from youtube_dl.utils import DownloadError, sanitize_filename

UA = ('Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) '
      'AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1')
SHARE = 'https://www.iesdouyin.com/share/video/{}/'
LINK = re.compile(
    r'https?://(?:v\.douyin\.com/([a-zA-Z0-9_-]+)|'
    r'(?:www\.)?(?:ies)?douyin\.com/(?:share/)?video/([0-9]{10,22}))'
    r'(?=$|[/?#\s]|[^\x00-\x7f]|[.,!])', re.I)


class ShareRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        match = LINK.match(newurl)
        if not match or not match[2]:
            raise ValueError
        return super().redirect_request(req, fp, code, msg, headers, SHARE.format(match[2]))


def extract(text):
    match = LINK.search(text)
    if not match:
        raise SystemExit('没有找到抖音视频链接。请粘贴单条视频的分享链接或含链接的分享文字。')
    url = ('https://v.douyin.com/' + match[1] + '/') if match[1] else SHARE.format(match[2])
    request = Request(url, headers={'User-Agent': UA})
    with build_opener(ShareRedirect).open(request, timeout=20) as response:
        page = response.read(4_000_000).decode('utf-8')
        video_id = LINK.match(response.geturl())[2]
    marker = re.search(r'window\._ROUTER_DATA\s*=\s*', page)
    if not marker or not video_id:
        raise ValueError
    data, _ = json.JSONDecoder().raw_decode(page, marker.end())
    for section in data['loaderData'].values():
        for item in (section or {}).get('videoInfoRes', {}).get('item_list') or []:
            if str(item['aweme_id']) != video_id:
                continue
            for url in item['video']['play_addr']['url_list']:
                parsed = urlsplit(url)
                if (parsed.scheme == 'https' and parsed.username is None and
                        (parsed.hostname == 'aweme.snssdk.com' or
                         (parsed.hostname or '').endswith(('.douyinvod.com', '.douyin.com')))):
                    return dict(id=video_id, title=item.get('desc') or '抖音视频',
                                url=url, ext='mp4', protocol='https', extractor='douyin',
                                http_headers={'User-Agent': UA, 'Referer': 'https://www.iesdouyin.com/'})
    raise ValueError


def progress(event):
    if event['status'] == 'downloading':
        size = event['downloaded_bytes']
        total = event.get('total_bytes')
        percent = f'{size / total:.0%}  ' if total else ''
        print(f'\r下载中  {percent}{size / 1000000:.1f} MB', end='', flush=True)


def save(info):
    description = ' '.join(info['title'].split())
    title = sanitize_filename(description.partition(' #')[0] or description)[:50].strip('. ') or '抖音视频'
    dest = DEST / f"{title} - {info['id']}.mp4"
    DEST.mkdir(exist_ok=True)
    if dest.exists():
        print('同名文件已存在，保留原文件。')
        return dest
    log = logging.getLogger('douyin')
    log.disabled = True  # 不输出带临时参数的媒体地址
    with TemporaryDirectory(dir=DEST, prefix='.下载中-') as temp:
        path = Path(temp) / 'video.mp4'
        options = dict(outtmpl=str(path), format='best', nooverwrites=True, cachedir=False,
                       socket_timeout=30, retries=2, logger=log, progress_hooks=[progress])
        with YoutubeDL(options, auto_init=False) as ydl:
            ydl.process_ie_result(info, download=True)
        probe = subprocess.run(['ffprobe', '-v', 'error', '-protocol_whitelist', 'file',
                                '-select_streams', 'v:0', '-show_entries', 'stream=width,height',
                                '-of', 'csv=p=0', str(path)], capture_output=True, text=True)
        if probe.returncode or not re.fullmatch(r'[1-9]\d*,[1-9]\d*', probe.stdout.strip()):
            raise SystemExit('\n没有取得有效的视频画面，未保存文件。')
        os.link(path, dest)
    print('\n下载完成。')
    return dest


def main():
    print('抖音单条视频下载  ·  仅限有权下载的公开视频')
    text = input('请粘贴抖音链接或分享文案，然后按回车 > ').strip()
    if not text:
        return
    print('正在读取抖音分享页…', flush=True)
    try:
        info = extract(text)
    except (ValueError, KeyError, TypeError, AttributeError):
        raise SystemExit('分享页未提供可用的公开视频。请确认链接有效，且作品是单条公开的视频。')
    except (URLError, OSError):
        raise SystemExit('无法打开抖音分享页，请检查网络或重新复制分享链接。')
    try:
        path = save(info)
    except DownloadError:
        raise SystemExit('\n抖音视频下载失败，请检查网络或重新复制公开链接。')
    except FileExistsError:
        raise SystemExit('\n同名文件已经存在，保留原文件。')
    except OSError:
        raise SystemExit('\n无法保存或检查视频，请检查硬盘空间、写入权限和 FFmpeg。')
    print(f'文件位置  {path}')
    if sys.stdin.isatty():
        subprocess.run(['/usr/bin/open', '-R', str(path)])


if __name__ == '__main__':
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print('\n已取消。')
