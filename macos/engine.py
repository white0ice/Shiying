"""拾影单任务下载进程。标准输入和输出为 JSON 行，不记录链接或提取器日志。"""
import ctypes
import hashlib
import json
import logging
import math
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from http.client import HTTPException
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

VIDEO_EXTENSIONS = {'mp4', 'm4v', 'mov', 'webm', 'mkv', 'flv', 'avi', 'ts', 'mpeg'}
AUDIO_EXTENSIONS = {'m4a', 'mp3', 'aac', 'wav', 'ogg', 'oga', 'flac', 'opus', 'mka'}
SELECTORS = {'video': 'bv*+ba/b/bv', 'audio': 'ba[ext=m4a]/ba/b/bv', 'silent': 'bv*',
             'inspect': 'bv*+ba/b/bv/ba'}
CHANNEL = sys.stdout.buffer


class JobError(Exception):
    """仅用于可直接显示给用户的提示。"""


def send(event, message, **fields):
    record = json.dumps(dict(event=event, message=message, **fields), ensure_ascii=False)
    CHANNEL.write((record + '\n').encode('utf-8'))
    CHANNEL.flush()


def cancel(*_):
    # 仅转发给本任务独立的进程组，避免留下 FFmpeg 子进程。
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    if os.getpgrp() == os.getpid():
        os.killpg(os.getpid(), signal.SIGTERM)
    raise KeyboardInterrupt


def read_job():
    try:
        job = json.loads(sys.stdin.buffer.readline(65536))
        url, mode = job['url'].strip(), job.get('mode', 'video')
        folder = Path(job.get('folder') or '/') if mode == 'inspect' else Path(job['folder'])
        quality = job.get('quality', 'best')
        parts = urlsplit(url)
        if (parts.scheme not in ('https', 'http') or not parts.hostname or parts.username is not None
                or '\\' in url or re.search(r'[\s\x00-\x1f\x7f]', url)
                or '__youtubedl_smuggle' in url.lower() or parts.port == 0):
            raise ValueError
        if mode not in SELECTORS or not folder.is_absolute():
            raise ValueError
        if quality != 'best' and not re.fullmatch(r'[1-9][0-9]{0,4}', quality):
            raise ValueError
        choice = job.get('postChoice', 'auto')
        if choice not in ('auto', 'album', 'video'):
            raise ValueError
        return url, folder, quality, mode, choice
    except (KeyError, TypeError, AttributeError, ValueError):
        raise JobError('请检查保存位置，并粘贴单条公开作品的 HTTP 或 HTTPS 链接。') from None


def readable_error(error):
    text = str(error).lower()
    for words, hint in [
        (('drm protected', 'digital rights'), '该视频使用了内容保护，无法下载。'),
        (('private', 'members-only', 'premium', 'subscriber'), '作品未公开或需要会员权限，请换用公开作品。'),
        (('sign in', 'log in', 'login', 'logged-in', 'empty media response', 'cookie', 'captcha', 'bot', 'unauthorized', '401'),
         '平台需要登录或验证。请确认未登录时也可以查看这条作品。'),
        (('429', 'rate limit', 'too many requests'), '平台暂时限制了访问，请稍后再试。'),
        (('403', 'forbidden', 'blocked'), '平台拒绝访问，请检查作品权限或重新复制分享链接。'),
        (('geo-restrict', 'your country', 'your region'), '作品在当前地区不可用。'),
        (('unsupported url', 'no video', 'no media'), '未找到可下载的视频或图片，请粘贴单条公开作品的链接。'),
        (('not available', 'unavailable', 'not found', '404', 'removed'), '作品不可用或已删除，请确认分享链接仍有效。'),
        (('no space left', 'disk full'), '磁盘空间不足，请选择其他保存位置。'),
        (('timed out', 'connection', 'network', 'resolve', 'ssl'), '网络连接失败，请检查网络后重试。'),
        (('ffmpeg', 'ffprobe'), '视频处理失败，请检查 FFmpeg 或尝试其他清晰度。'),
    ]:
        if any(word in text for word in words):
            return hint
    return '平台未提供可下载的内容。请检查链接、公开状态或稍后重试。'


def short_edge(fmt):
    w, h = fmt.get('width'), fmt.get('height')
    if all(isinstance(v, int) and 0 < v <= 65536 for v in (w, h)):
        return min(w, h)


def item_name(info, url, mode):
    tag = {'silent': ' - 仅画面', 'audio': ' - 仅音频'}.get(mode, '')
    description = ' '.join(str(info.get('title') or '').split())
    if info.get('extractor') == 'douyin':
        # 与原先的抖音入口采用相同命名，已有文件无需再次下载。
        from youtube_dl.utils import sanitize_filename
        title = sanitize_filename(description.partition(' #')[0] or description)[:50].strip('. ')
        return f"{title or '抖音视频'}{tag} - {info['id']}"
    from yt_dlp.utils import sanitize_filename
    if re.search(r'://|[?&=]|^[a-zA-Z0-9_-]{32,}$', description):
        description = ''
    title = sanitize_filename(description)[:44].strip('. ') if description else '视频'
    code = str(info.get('id') or '')
    if info.get('extractor') == 'generic' or not re.fullmatch(r'[\w-]{1,32}', code, re.ASCII):
        code = hashlib.sha256(url.encode()).hexdigest()[:10]
    # 区分同一作品的不同清晰度，横、竖屏均采用画面的短边。
    pixels = short_edge(info) if mode != 'audio' else None
    quality = f' - {pixels}p' if pixels else ''
    return f'{title}{quality}{tag} - {code}'


def probe_tracks(path=None, prefix=None):
    # 预览仅把有限的 MP4 文件头送入管道，FFprobe 永远不直接访问网址。
    source = (['-protocol_whitelist', 'pipe', '-f', 'mov', '-i', 'pipe:0']
              if prefix is not None else ['-protocol_whitelist', 'file', '-i', str(path)])
    probe = subprocess.run(
        ['ffprobe', '-v', 'error', '-show_entries',
         'stream=codec_type,codec_name,width,height:stream_disposition=attached_pic:format=duration',
         '-of', 'json', *source], input=prefix, capture_output=True, timeout=20)
    try:
        data = json.loads(probe.stdout)
        duration = float(data['format']['duration'])
        video = next((s for s in data['streams'] if s['codec_type'] == 'video'
                      and not s.get('disposition', {}).get('attached_pic') and short_edge(s)), None)
        audio = next((s for s in data['streams'] if s['codec_type'] == 'audio'), None)
        if probe.returncode or not math.isfinite(duration) or duration <= 0 or not (video or audio):
            raise ValueError
        return video, audio, duration
    except (ValueError, KeyError, IndexError, TypeError):
        raise JobError('媒体文件未通过检查，请重新获取链接。') from None


def make_track(path, mode, output_dir=None):
    if mode == 'video':
        return path
    output_dir = output_dir or path.parent
    video, audio, _ = probe_tracks(path)
    if mode == 'audio':
        if not audio:
            raise JobError('源视频没有音轨，请选择仅画面。')
        send('status', '正在提取音频…')
        target = output_dir / 'audio.m4a'
        codec = ['-c:a', 'copy'] if audio.get('codec_name') in ('aac', 'alac') else [
            '-c:a', 'aac', '-b:a', '192k']
        args = ['-map', '0:a:0', '-vn', *codec, '-movflags', '+faststart']
    else:
        if not video:
            raise JobError('未找到视频画面，请选择仅音频。')
        if not audio:
            return path
        send('status', '正在保留画面并移除音轨…')
        target = output_dir / ('silent' + path.suffix)
        args = ['-map', '0:V:0', '-an', '-c:v', 'copy']
    result = subprocess.run(['ffmpeg', '-v', 'error', '-nostdin', '-n', '-protocol_whitelist',
                             'file', '-i', str(path), '-map_metadata', '-1', '-map_chapters', '-1',
                             *args, str(target)], capture_output=True)
    if result.returncode:
        raise JobError('音视频分离失败，请尝试其他画质或下载完整视频。')
    return target


def checked_message(path, mode, message):
    video, audio, _ = probe_tracks(path)
    if mode == 'audio':
        if video or not audio:
            raise JobError('未取得独立音频文件，请重试。')
    elif not video or (mode == 'silent' and audio):
        raise JobError('视频轨道与所选模式不符，请检查文件或更换保存位置。')
    elif mode == 'video' and not audio:
        return f'{message}（源视频无音轨）'
    return message


def publish(path, target):
    # macOS 同卷原子移动，RENAME_EXCL 对同名文件和符号链接均拒绝覆盖。
    rename = ctypes.CDLL(None, use_errno=True).renamex_np
    if rename(os.fsencode(path), os.fsencode(target), 0x00000004):
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code))


def allowed_format(fmt):
    return (fmt.get('protocol') in ('http', 'https', 'm3u8', 'm3u8_native', 'http_dash_segments')
            and urlsplit(fmt.get('url', '')).scheme in ('http', 'https') and not fmt.get('has_drm'))


def check_public(item):
    if item.get('is_live') or item.get('live_status') in ('is_live', 'is_upcoming', 'post_live'):
        raise JobError('暂不支持直播和预约视频，请等待回放发布。')
    if item.get('availability') in ('private', 'premium_only', 'subscriber_only', 'needs_auth'):
        raise JobError('作品需要登录或额外权限，请换用公开视频。')


def preview_text(value, limit):
    text = re.sub(r'https?://\S+', '', str(value or ''), flags=re.I)
    return ' '.join(text.split())[:limit].strip()


def public_https(url):
    try:
        parts = urlsplit(url)
        return (parts.scheme == 'https' and parts.hostname and parts.username is None
                and '.' in parts.hostname and not parts.hostname.endswith('.local')
                and not re.fullmatch(r'[\d.]+', parts.hostname)
                and parts.port in (443, None) and not re.search(r'[\s\\\x00-\x1f]', url))
    except (ValueError, TypeError):
        return False


def mp4_header(fmt):
    # 只读取最多 256 KiB，避免将临时媒体地址放入命令行或日志。
    headers = {k: v for k, v in (fmt.get('http_headers') or {}).items()
               if k.lower() in ('user-agent', 'referer')}
    headers['Range'] = 'bytes=0-262143'
    try:
        with build_opener().open(Request(fmt['url'], headers=headers), timeout=3) as response:
            resolved = response.geturl()
            length = int(response.headers.get('Content-Length') or 0)
            if length <= 1:
                return None
            limit = min(length - 1, 262144)
            deadline = time.monotonic() + 2
            prefix = bytearray()
            while len(prefix) < limit and time.monotonic() < deadline:
                block = response.read1(limit - len(prefix))
                if not block:
                    break
                prefix.extend(block)
                if b'moov' in prefix and b'mdat' in prefix:
                    break
        if b'moov' in prefix:
            return probe_tracks(prefix=prefix), resolved
    except (OSError, HTTPException, ValueError, JobError, subprocess.TimeoutExpired):
        return None


def douyin_share(url):
    parts = urlsplit(url)
    match = re.fullmatch(r'/(?:share/)?(note|video)/([0-9]{10,22})/?', parts.path)
    if (parts.hostname not in ('www.douyin.com', 'douyin.com', 'www.iesdouyin.com', 'iesdouyin.com')
            or not match):
        raise ValueError
    return f'https://www.iesdouyin.com/share/{match[1]}/{match[2]}/'


class ShareRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return super().redirect_request(req, fp, code, msg, headers, douyin_share(newurl))


def album_title(item):
    # 分享页通常只有完整文案，优先取独立标题，否则取首句，保留版本号里的小数点。
    title = (item.get('item_title') or item.get('title') or '').strip()
    if not title:
        desc = (item.get('desc') or '').strip()
        title = re.split(r'[。！？\r\n]|[.!?](?=\s|$)|\s+#', desc, maxsplit=1)[0]
    title = preview_text(title, 120)
    if len(title) > 60:
        boundary = title.rfind(' ', 42, 61)
        title = title[:boundary if boundary > 0 else 60]
    title = re.sub(r'[\\/:*?"<>|\x00-\x1f\x7f]', ' ', title)
    title = ' '.join(title.split()).strip('. ')
    # 避免 Finder 将标题结尾当成软件包扩展名。
    if title.lower().endswith(('.app', '.bundle', '.pkg', '.plugin', '.framework')):
        title += ' 图文'
    return title or f"{item.get('platform', '抖音')}图文 - {item.get('id') or item['aweme_id']}"


def picture_site(url):
    if not isinstance(url, str) or not public_https(url):
        return None
    parts = urlsplit(url)
    if parts.hostname.endswith(('.douyinpic.com', '.byteimg.com')):
        return '抖音'
    if parts.hostname.endswith(('.cdninstagram.com', '.fbcdn.net')):
        return 'Instagram'
    if parts.hostname == 'pbs.twimg.com' and parts.path.startswith('/media/'):
        return 'X'
    if parts.hostname.endswith('.xhscdn.com'):
        return '小红书'


class PictureRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        site = picture_site(newurl)
        if not site or site != picture_site(req.full_url):
            raise ValueError
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def album_metadata(item):
    platform = item.get('platform', '抖音')
    pictures = []
    for index, picture in enumerate(item['images'], 1):
        candidates = picture
        if platform == '抖音':
            candidates = picture.get('download_url_list') or picture.get('url_list') or []
        urls = list(dict.fromkeys(u for u in candidates if picture_site(u) == platform))
        if not urls:
            raise JobError(f'第 {index} 张图片没有可用的公开地址，无法保存完整图文。')
        if platform == '抖音':
            urls.sort(key=lambda u: not urlsplit(u).path.lower().endswith(('.jpeg', '.jpg')))
        pictures.append(urls[:4])
    return dict(id=str(item.get('aweme_id') or item['id']), title=album_title(item),
                description=item.get('desc') or '',
                uploader=item.get('uploader') or (item.get('author') or {}).get('nickname'), images=pictures)


def fetch_picture(url):
    import douyin
    site = picture_site(url)
    if not site:
        raise ValueError
    origin = {'抖音': 'www.iesdouyin.com', 'Instagram': 'www.instagram.com',
              '小红书': 'www.xiaohongshu.com', 'X': 'x.com'}[site]
    headers = {'User-Agent': douyin.UA, 'Referer': f'https://{origin}/',
               'Accept': 'image/jpeg,image/png,image/webp'}
    limit = 40 * 1024 * 1024
    with build_opener(PictureRedirect).open(Request(url, headers=headers), timeout=15) as response:
        size = int(response.headers.get('Content-Length') or 0)
        if response.status != 200 or size > limit:
            raise ValueError
        data = response.read(limit + 1)
    if len(data) > limit or (size and size != len(data)):
        raise ValueError
    if data.startswith(b'\xff\xd8\xff') and data.endswith(b'\xff\xd9'):
        ext, codec = 'jpg', 'mjpeg'
    elif data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        ext = codec = 'webp'
    elif data.startswith(b'\x89PNG\r\n\x1a\n'):
        ext = codec = 'png'
    else:
        raise ValueError
    # 限定图片解码器和输入协议，避免误存错误页面或残缺的图片。
    check = subprocess.run(['ffmpeg', '-v', 'error', '-nostdin', '-xerror', '-protocol_whitelist', 'pipe',
                            '-f', 'image2pipe', '-c:v', codec, '-max_pixels', '100000000', '-i', 'pipe:0',
                            '-frames:v', '1', '-abort_on', 'empty_output', '-f', 'null', '-'],
                           input=data, capture_output=True, timeout=15)
    if check.returncode:
        raise ValueError
    return data, ext


def save_album(info, folder):
    pictures = info['images']
    count = len(pictures)
    if not count:
        raise JobError('没有可保存的图片。')
    folder.mkdir(exist_ok=True)
    digits = max(2, len(str(count)))
    with TemporaryDirectory(dir=folder, prefix='.拾影-') as scratch:
        album = Path(scratch) / '图文'
        album.mkdir()
        for i, urls in enumerate(pictures, 1):
            send('progress', f'正在下载图片 {i} / {count}', fraction=(i - 1) / count)
            for url in urls:
                try:
                    data, ext = fetch_picture(url)
                    break
                except (OSError, HTTPException, ValueError, subprocess.TimeoutExpired):
                    continue
            else:
                raise JobError(f'第 {i} 张图片下载或校验失败，未保存不完整的图文。请重试。')
            (album / f'{i:0{digits}d}.{ext}').write_bytes(data)
        (album / '文案.txt').write_text(info['description'] or info['title'], encoding='utf-8')
        # 整个文件夹一次移入目标目录。同名、并发和符号链接都不能覆盖已有内容。
        for number in range(1, 1001):
            suffix = '' if number == 1 else f' ({number})'
            target = folder / (info['title'] + suffix)
            try:
                publish(album, target)
            except FileExistsError:
                continue
            return target, f'已保存 {count} 张图片和文案'
        raise JobError('同名文件夹过多，请更换保存位置。')


def douyin_metadata(url, dy):
    parts = urlsplit(url)
    if parts.hostname == 'v.douyin.com' and re.fullmatch(r'/[A-Za-z0-9_-]+/?', parts.path):
        share = 'https://v.douyin.com/' + parts.path.strip('/') + '/'
    else:
        share = douyin_share(url)
    with build_opener(ShareRedirect).open(Request(share, headers={'User-Agent': dy.UA}), timeout=15) as r:
        page_url = douyin_share(r.geturl())
        video_id = page_url.split('/')[-2]
        html = r.read(4_000_000).decode()
    marker = re.search(r'window\._ROUTER_DATA\s*=\s*', html)
    data, _ = json.JSONDecoder().raw_decode(html, marker.end())
    for section in data['loaderData'].values():
        for item in (section or {}).get('videoInfoRes', {}).get('item_list') or []:
            if str(item['aweme_id']) != video_id:
                continue
            if item.get('images'):
                return album_metadata(item)
            if '/share/note/' in page_url:
                raise JobError('分享页没有提供图片，请检查图文是否公开。')
            # 手机分享页的 width/height 是上传素材规格，实际公开流可能更小。
            video = item['video']
            covers = (video.get('cover') or {}).get('url_list') or []
            for media in video['play_addr']['url_list']:
                parts = urlsplit(media)
                if (parts.scheme == 'https' and parts.username is None and
                        (parts.hostname == 'aweme.snssdk.com' or
                         (parts.hostname or '').endswith(('.douyinvod.com', '.douyin.com')))):
                    return dict(id=video_id, title=item.get('desc') or '抖音视频',
                                uploader=(item.get('author') or {}).get('nickname'),
                                thumbnail=next(filter(public_https, covers), None),
                                url=media, ext='mp4', protocol='https', extractor='douyin',
                                http_headers={'User-Agent': dy.UA, 'Referer': 'https://www.iesdouyin.com/'})
    raise ValueError


def inspect_result(item):
    while item and item.get('entries') is not None:
        item = next(iter(item['entries']), None)
    if not item:
        raise JobError('没有找到可用的视频。')
    check_public(item)
    formats = [fmt for fmt in item.get('formats') or [item] if allowed_format(fmt)]
    if not formats:
        raise JobError('没有找到可供下载的公开格式。')
    sizes = {short_edge(fmt) for fmt in formats if fmt.get('vcodec') != 'none'}
    sizes.discard(None)
    audio = None
    if any(fmt.get('acodec') not in (None, 'none') for fmt in formats):
        audio = True
    elif all(fmt.get('acodec') == 'none' for fmt in formats):
        audio = False
    duration = item.get('duration')
    if not isinstance(duration, (int, float)) or not math.isfinite(duration) or duration <= 0:
        duration = None
    direct = [f for f in formats if f.get('ext') == 'mp4' and f.get('protocol') in ('http', 'https')
              and f.get('vcodec') != 'none' and f.get('acodec') != 'none']
    source = min(direct, key=lambda f: abs((short_edge(f) or 0) - 540), default=None)
    preview = None
    if source and source.get('acodec') and source.get('vcodec') and public_https(source['url']):
        preview = source['url']
    if source and (not sizes or not source.get('acodec') or not source.get('vcodec') or not duration):
        tracks = mp4_header(source)
        if tracks:
            (video, sound, duration), resolved = tracks
            if len(formats) == 1:
                sizes = {short_edge(video)} if video else set()
            if sound or len(formats) == 1:
                audio = bool(sound)
            # 使用视频服务最终返回的 MP4，播放器无需复现分享页的重定向请求。
            preview = resolved if video and sound and public_https(resolved) else None
    cover = item.get('thumbnail')
    title = preview_text(item.get('title'), 120).partition(' #')[0].strip()
    user = preview_text(item.get('uploader') or item.get('creator') or item.get('channel'), 48)
    code = str(item.get('id') or '')
    if item.get('extractor') == 'generic' or not re.fullmatch(r'[A-Za-z0-9_-]{1,40}', code):
        code = None
    return dict(id=code, title=title or '视频', user=user, duration=duration,
                qualities=sorted(sizes, reverse=True), audio=audio,
                thumbnail=cover if public_https(cover) else None, preview=preview)


class Progress:
    def __init__(self):
        self.last = 0
        self.count = 1
        self.finished = 0
        self.fraction = 0

    def __call__(self, state):
        if state['status'] == 'finished':
            self.finished += 1
            self.last = 0
            return
        now = time.monotonic()
        if state['status'] != 'downloading' or now - self.last < 0.25:
            return
        self.last = now
        size = state.get('downloaded_bytes') or 0
        total = state.get('total_bytes') or state.get('total_bytes_estimate')
        current = size / max(size, total) if total else 0
        self.fraction = max(self.fraction, min(0.96, (self.finished + current) / self.count * 0.96))
        label = f'已下载 {size / 1e6:.1f} MB'
        if state.get('speed'):
            label += f"  ·  {state['speed'] / 1e6:.1f} MB/s"
        send('progress', label, fraction=self.fraction)


def run(url, folder, quality, mode, choice='auto'):
    os.environ['YTDLP_NO_PLUGINS'] = '1'
    base = Path(__file__).resolve().parent
    sys.path[:0] = [str(base), str(base / 'vendor')]
    from yt_dlp import YoutubeDL
    from yt_dlp.utils import DownloadError, ExtractorError
    import posts

    send('status', '正在解析作品…')
    info = None
    album = None
    host = urlsplit(url).hostname
    if host in ('douyin.com', 'www.douyin.com', 'v.douyin.com', 'www.iesdouyin.com', 'iesdouyin.com'):
        import douyin
        try:
            info = douyin_metadata(url, douyin)
        except (ValueError, AttributeError, TypeError, KeyError, IndexError):
            raise JobError('无法读取抖音作品，请粘贴单条公开视频或图文链接。') from None
        if 'images' in info:
            album, info = info, None

    progress = Progress()
    logger = logging.getLogger('engine')
    logger.disabled = True
    options = dict(
        outtmpl='video.%(ext)s', format=SELECTORS[mode],
        format_sort=['res' if quality == 'best' else 'res:' + quality, 'vcodec:h264', 'acodec:aac'],
        noplaylist=True, playlist_items='1', lazy_playlist=True, skip_unavailable_fragments=False,
        cachedir=False, js_runtimes={}, remote_components=[], geo_bypass=False,
        socket_timeout=20, retries=2, fragment_retries=2, extractor_retries=1,
        quiet=True, noprogress=True, logger=logger, progress_hooks=[progress],
    )
    if host in posts.HOSTS:
        try:
            with YoutubeDL(dict(options, ignore_no_formats_error=True), auto_init=False) as ydl:
                post, info, url = posts.resolve(url, ydl)
            if post:
                album = album_metadata(post)
        except posts.PostError as error:
            raise JobError(str(error)) from None
        except (ExtractorError, DownloadError) as error:
            raise JobError(readable_error(error)) from None
        except (ValueError, AttributeError, KeyError, TypeError, IndexError):
            raise JobError('平台未返回完整作品，请重新复制公开帖子链接。') from None
    if choice == 'album' and not album:
        raise JobError('未能重新获取图片，请重新预览这条作品。')
    if album and choice != 'video':
        if mode != 'inspect':
            return save_album(album, folder)
        result = dict(id=album['id'], title=album['title'], user=preview_text(album['uploader'], 48),
                      imageCount=len(album['images']), thumbnail=album['images'][0][0])
        if info:
            try:
                with YoutubeDL(options) as ydl:
                    video = inspect_result(ydl.process_ie_result(info, download=False))
                result.update(hasVideo=True, videoThumbnail=video.get('thumbnail'),
                              **{k: video.get(k) for k in ('qualities', 'duration', 'audio', 'preview')})
            except (DownloadError, JobError):
                pass  # 混合帖中的视频不可用时仍可下载公开图片。
        return result
    if album and not info:
        raise JobError('这条作品没有可下载的视频，请选择图文。')
    if mode == 'inspect':
        try:
            with YoutubeDL(options) as ydl:
                if info and info.get('extractor') != 'douyin':
                    info = ydl.process_ie_result(info, download=False)
                return inspect_result(info or ydl.extract_info(url, download=False))
        except DownloadError as error:
            raise JobError(readable_error(error)) from None

    folder.mkdir(exist_ok=True)
    extensions = VIDEO_EXTENSIONS | AUDIO_EXTENSIONS if mode == 'audio' else VIDEO_EXTENSIONS
    class SingleVideo(YoutubeDL):
        name = None
        existing = None

        def process_info(self, item):
            if self.name is not None:
                raise JobError('一次只能保存一个视频，请使用单条作品的链接。')
            check_public(item)
            if item.get('ext') not in extensions:
                raise JobError('未找到支持的视频格式，请尝试其他作品。')
            formats = item.get('requested_formats') or [item]
            for fmt in formats:
                if not allowed_format(fmt):
                    raise JobError('该视频使用受保护或暂不支持的传输格式。')
            if mode == 'audio' and all(fmt.get('acodec') == 'none' for fmt in formats):
                raise JobError('源视频没有音轨，请选择仅画面。')
            progress.count = len(formats)
            self.name = item_name(item, url, mode)
            ext = 'm4a' if mode == 'audio' else item['ext']
            target = folder / f"{self.name}.{ext}"
            if target.is_file() and not target.is_symlink():
                self.existing = target
                return
            send('status', '正在连接视频源…')
            return super().process_info(item)

    with TemporaryDirectory(dir=folder, prefix='.拾影-') as temp:
        options['paths'] = {'home': temp}
        try:
            with SingleVideo(options) as ydl:
                if info is not None:
                    ydl.process_ie_result(info, download=True)
                else:
                    ydl.extract_info(url, download=True)
                if ydl.existing:
                    return ydl.existing, checked_message(ydl.existing, mode, '已存在')
        except DownloadError as error:
            raise JobError(readable_error(error)) from None

        send('status', '正在检查媒体文件…')
        files = [f for f in Path(temp).iterdir() if f.stem == 'video'
                 and f.suffix[1:] in extensions and f.is_file() and not f.is_symlink()]
        if len(files) != 1 or not ydl.name:
            raise JobError('未获得单个有效视频，请使用视频详情页的链接。')
        result = make_track(files[0], mode)
        message = checked_message(result, mode, '已保存')
        target = folder / (ydl.name + result.suffix)
        try:
            publish(result, target)
        except FileExistsError:
            if not target.is_file() or target.is_symlink():
                raise JobError('保存位置有同名项目，请选择其他文件夹。') from None
            return target, checked_message(target, mode, '已存在')
        return target, message


def main():
    if os.getpgrp() != os.getpid():
        os.setpgid(0, 0)
    signal.signal(signal.SIGTERM, cancel)
    try:
        result = run(*read_job())
    except KeyboardInterrupt:
        hint = '已取消'
    except JobError as error:
        hint = str(error)
    except (URLError, TimeoutError, subprocess.TimeoutExpired):
        hint = '网络或媒体处理超时，请稍后再试。'
    except OSError:
        hint = '无法读写保存位置，请检查磁盘空间、文件夹权限和硬盘连接。'
    except (Exception, SystemExit):
        hint = '无法处理该作品，请检查链接或尝试其他公开作品。'
    else:
        if isinstance(result, dict):
            send('info', '解析完成', **result)
        else:
            path, message = result
            send('done', message, path=str(path))
        return 0
    send('error', hint)
    return 1


if __name__ == '__main__':
    # 第三方组件的诊断信息可能含临时链接，不进入应用日志和事件通道。
    with open(os.devnull, 'w') as sink:
        sys.stdout = sys.stderr = sink
        sys.exit(main())
