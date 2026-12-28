"""将公开帖子中属于本帖的静态图片与视频分开，媒体地址只留在内存。"""
import json
import re
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from yt_dlp.extractor.instagram import InstagramIE
from yt_dlp.extractor.twitter import TwitterIE
from yt_dlp.utils import js_to_json


class PostError(Exception):
    """可以直接展示的作品解析提示。"""


class InstagramPost(InstagramIE):
    # 复用内置提取器的公开帖子请求，在它将图片降为视频缩略图前保留原始类型。
    def _extract_product(self, product_info, *args, **kwargs):
        self.product = product_info[0] if isinstance(product_info, list) else product_info
        return super()._extract_product(product_info, *args, **kwargs)


class TwitterPost(TwitterIE):
    def _extract_status(self, twid):
        self.status = super()._extract_status(twid)
        return self.status


def instagram_album(product, code):
    if product.get('code') not in (None, code):
        raise PostError('返回的作品与 Instagram 链接不符，请重新复制。')
    children = product.get('carousel_media') or []
    if (product.get('media_type') == 8 and not children
            or product.get('carousel_media_count') not in (None, len(children))):
        raise PostError('Instagram 未返回完整轮播，请检查作品权限。')
    photos = []
    for child in children or [product]:
        if child.get('media_type') == 2 or child.get('video_versions') or child.get('video_dash_manifest'):
            continue
        if child.get('media_type') != 1:
            raise PostError('Instagram 未提供完整的图片信息，请重新复制公开帖子链接。')
        candidates = (child.get('image_versions2') or {}).get('candidates') or []
        # 无尺寸信息时依照服务端提供的先后次序，避免选中头像和裁切预览。
        candidates = sorted(candidates, key=lambda c: c.get('width') or 0, reverse=True)
        photos.append([c.get('url') for c in candidates] + [child.get('display_uri')])
    if photos:
        return dict(platform='Instagram', id=code, title=product.get('title'),
                    desc=(product.get('caption') or {}).get('text') or '',
                    uploader=(product.get('user') or {}).get('username'), images=photos)


def twitter_media(status):
    # 内嵌页的 extended_entities 可能混入引用帖。优先使用本帖的 mediaDetails。
    if 'mediaDetails' in status or 'quoted_tweet' in status:
        return status.get('mediaDetails') or []
    return (status.get('extended_entities') or {}).get('media') or []


def twitter_album(status, code):
    photos = []
    caption = status.get('full_text') or status.get('text') or ''
    for item in twitter_media(status):
        if item.get('type') != 'photo':
            continue
        url = item.get('media_url_https') or ''
        original = re.fullmatch(r'https://pbs\.twimg\.com/media/([\w-]+)\.(jpg|jpeg|png|webp)', url)
        urls = [url]
        if original:
            urls.insert(0, f'https://pbs.twimg.com/media/{original[1]}?format={original[2]}&name=orig')
        photos.append(urls)
        if link := item.get('url'):
            caption = caption.removesuffix(link).rstrip()
    if photos:
        user = status.get('user') or {}
        return dict(platform='X', id=code, desc=caption, uploader=user.get('name') or user.get('screen_name'),
                    images=photos)


XHS_HOSTS = {'www.xiaohongshu.com', 'xiaohongshu.com', 'm.xiaohongshu.com',
             'xhslink.com', 'www.xhslink.com', 'xhslink.cn', 'www.xhslink.cn'}
IG_HOSTS = {'www.instagram.com', 'instagram.com', 'instagr.am', 'www.instagr.am'}
X_HOSTS = {'x.com', 'www.x.com', 'm.x.com', 'mobile.x.com', 'twitter.com', 'www.twitter.com',
           'm.twitter.com', 'mobile.twitter.com'}
HOSTS = XHS_HOSTS | IG_HOSTS | X_HOSTS | {'t.co'}
XHS_PATH = re.compile(r'^/(?:explore|discovery/item|user/profile/[a-f0-9]{24})/([a-f0-9]{24})/?$', re.I)
UA = ('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/133.0.0.0 Safari/537.36')


class PostRedirect(HTTPRedirectHandler):
    def __init__(self, hosts):
        self.hosts = hosts

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        safe = post_url(newurl, self.hosts)
        return super().redirect_request(req, fp, code, msg, headers, safe)


def post_url(url, hosts):
    parts = urlsplit(url)
    if (parts.scheme not in ('https', 'http') or parts.hostname not in hosts or parts.username is not None
            or parts.port not in (None, 443) or re.search(r'[\s\\\x00-\x1f]', url)):
        raise PostError('分享链接跳转到了其他网站，请提供原平台的作品链接。')
    return parts._replace(scheme='https', fragment='').geturl()


def open_share(url, hosts):
    from douyin import UA as mobile_ua
    req = Request(post_url(url, hosts), headers={'User-Agent': mobile_ua if hosts == XHS_HOSTS else UA})
    return build_opener(PostRedirect(hosts)).open(req, timeout=15)


def xhs_note(html, code):
    match = re.search(r'window\.__INITIAL_STATE__\s*=\s*', html)
    if match:
        body = html[match.end():].split('</script>', 1)[0]
        state = json.JSONDecoder().raw_decode(js_to_json(body))[0]
        details = (state.get('note') or {}).get('noteDetailMap') or {}
        note = (details.get(code) or {}).get('note')
        if not note:
            data = (state.get('noteData') or {}).get('data') or {}
            if isinstance(data, dict):
                note = data.get('noteData') or data.get('note') or data
        if note and (note.get('noteId') or note.get('id') or code) == code:
            return note
    raise PostError('小红书未返回这篇笔记的内容，请从 App 重新复制完整分享链接。')


def xhs_album(note, code):
    if note.get('type') == 'video' or (note.get('video') and note.get('type') != 'normal'):
        return None
    images = note.get('imageList') or []
    if not images or note.get('imageCount') not in (None, len(images)):
        raise PostError('小红书未提供完整图片，请检查公开状态或重新分享。')
    photos = []
    for image in images:
        choices = [image.get('urlDefault')]
        choices.extend(x.get('url') for x in image.get('infoList') or []
                       if x.get('imageScene') in ('H5_DTL', 'WB_DFT'))
        choices.append(image.get('url'))
        choices.append(image.get('urlPre'))
        photos.append([re.sub(r'^(?:http:)?//', 'https://', u) for u in choices if isinstance(u, str)])
    user = note.get('user') or {}
    return dict(platform='小红书', id=code, title=note.get('title'), desc=note.get('desc') or '',
                uploader=user.get('nickname') or user.get('nickName'), images=photos)


def resolve(url, ydl):
    """返回图文、首条可用视频和可交给常规提取器的链接。"""
    parts = urlsplit(url)
    host = parts.hostname
    if host in XHS_HOSTS and (host.startswith(('xhslink.', 'www.xhslink.')) or XHS_PATH.match(parts.path)):
        with open_share(url, XHS_HOSTS) as response:
            final = response.geturl()
            path = urlsplit(final).path
            match = XHS_PATH.match(path)
            if not match:
                raise PostError('小红书未开放此笔记的网页访问，请重新分享。仅限 App 查看或需登录的作品暂不支持。')
            original = XHS_PATH.match(parts.path)
            if original and original[1] != match[1]:
                raise PostError('小红书跳转到了其他笔记，请重新复制链接。')
            html = response.read(6_000_000).decode('utf-8')
        code = match[1]
        album = xhs_album(xhs_note(html, code), code)
        return album, None, final

    if host == 't.co' or (host in IG_HOSTS and parts.path.startswith('/share/')):
        with open_share(url, X_HOSTS | {'t.co'} if host == 't.co' else IG_HOSTS) as response:
            url = response.geturl()
        parts = urlsplit(url)
        host = parts.hostname
    if host in IG_HOSTS:
        match = re.fullmatch(r'/(?:[\w.]+/)?p/([\w-]{5,28})/?', parts.path, re.ASCII)
        if match:
            code = match[1]
            url = f'https://www.instagram.com/p/{code}/'
            ie = InstagramPost(ydl)
            raw = ie.extract(url)
            album = instagram_album(ie.product, code)
            video = next((v for v in raw.get('entries', [raw]) if v.get('formats')), None)
            return album, video, url
    if host in X_HOSTS and TwitterIE.suitable(url) and '/video/' not in parts.path:
        ie = TwitterPost(ydl)
        code = ie._match_id(url)
        raw = ie.extract(f'https://x.com/i/web/status/{code}')
        album = twitter_album(ie.status, code)
        video = next((v for v in raw.get('entries', [raw]) if v.get('formats')), None)
        if album and not any(m.get('type') in ('video', 'animated_gif') for m in twitter_media(ie.status)):
            video = None
        return album, video or (raw if not album else None), url
    return None, None, url
