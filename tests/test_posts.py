"""本地平台结构及分流测试。只使用合成数据和内置资源。"""
from io import BytesIO
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
RES = Path(os.environ.get('SHIYING_RUNTIME') or (Path(sys.executable).parent if os.name == 'nt' else HERE.parent / 'build/拾影.app/Contents/Resources'))
sys.path[:0] = [str(HERE.parent/('windows' if os.name=='nt' else 'macos')), str(HERE.parent/'shared'), str(RES / 'vendor')]
os.environ['YTDLP_NO_PLUGINS'] = '1'
import engine
import posts


class PostTests(unittest.TestCase):
    note_id = 'a' * 24
    image = 'https://sns-webpic-qc.xhscdn.com/note/item.jpg'
    ig = 'https://scontent.cdninstagram.com/p/'
    x = 'https://pbs.twimg.com/media/'

    def setUp(self):
        self.note = dict(noteId=self.note_id, type='normal', title='沿海骑行，行前清单',
                         desc='一段正文。\n#设计', user=dict(nickname='作者'),
                         imageList=[dict(url=self.image), dict(infoList=[
                             dict(imageScene='H5_PRV', url=self.image + 'tiny'),
                             dict(imageScene='H5_DTL', url=self.image + 'detail')])])
        for mock in (patch('socket.getaddrinfo', side_effect=AssertionError('禁止联网')), patch.object(engine,'send')):
            mock.start()
            self.addCleanup(mock.stop)

    def html(self, mobile=True):
        if mobile:
            state = dict(noteData=dict(data=dict(noteData=self.note)))
        else:
            state = dict(note=dict(noteDetailMap={self.note_id: dict(note=self.note)}))
        return '<script>window.__INITIAL_STATE__=' + json.dumps(state, ensure_ascii=False) + ';</script>'

    def test_xhs_mobile_desktop(self):
        for mobile in (True, False):
            raw = posts.xhs_note(self.html(mobile), self.note_id)
            data = engine.album_metadata(posts.xhs_album(raw, self.note_id))
            self.assertEqual(data['title'], self.note['title'])
            self.assertEqual(data['uploader'], '作者')
            self.assertEqual(data['images'], [[self.image], [self.image + 'detail']])
            self.assertEqual(data['description'], self.note['desc'])

    def test_xhs_full_flow(self):
        for host in ('xhslink.com', 'xhslink.cn'):
            page = BytesIO(self.html().encode())
            page.geturl = lambda: 'https://www.xiaohongshu.com/discovery/item/' + self.note_id
            with patch.object(posts, 'open_share', return_value=page), TemporaryDirectory(dir=HERE) as parent:
                with patch.object(engine, 'fetch_picture', side_effect=[(b'one','jpg'), (b'two','png')]):
                    folder, _ = engine.run('http://' + host + '/o/SAMPLE', Path(parent), 'best', 'video', 'album')
                self.assertEqual(folder.name, self.note['title'])
                self.assertEqual((folder / '01.jpg').read_bytes(), b'one')
                self.assertEqual((folder / '02.png').read_bytes(), b'two')
                self.assertEqual((folder / '文案.txt').read_text(), self.note['desc'])

    def test_xhs_id_and_type(self):
        with self.assertRaises(posts.PostError):
            posts.xhs_note(self.html(), 'b' * 24)
        self.assertIsNone(posts.xhs_album(dict(self.note, type='video'), self.note_id))
        with self.assertRaises(posts.PostError):
            posts.xhs_album(dict(self.note, imageCount=4), self.note_id)

    def test_share_hosts(self):
        for addr in ['file:///tmp/x', 'https://www.xiaohongshu.com.other.org/',
                     'https://xhslink.com@other.org', 'https://xhslink.cn:9090/']:
            with self.assertRaises(posts.PostError):
                posts.post_url(addr, posts.XHS_HOSTS)
        self.assertEqual(posts.post_url('http://xhslink.cn/o/test', posts.XHS_HOSTS), 'https://xhslink.cn/o/test')

    def test_instagram_mixed(self):
        def photo(key):
            return dict(media_type=1, image_versions2=dict(candidates=[
                dict(url=self.ig + key + '-small', width=240), dict(url=self.ig + key, width=1080)]))
        raw = dict(code='ABCDE', media_type=8, caption=dict(text='这是一组图。\n说明'),
                   carousel_media=[photo('1'), dict(media_type=2, display_uri=self.ig + 'video'), photo('3')])
        info = engine.album_metadata(posts.instagram_album(raw, 'ABCDE'))
        self.assertEqual(info['title'], '这是一组图')
        self.assertEqual([urls[0] for urls in info['images']], [self.ig+'1', self.ig+'3'])
        with self.assertRaises(posts.PostError):
            posts.instagram_album(dict(raw, carousel_media_count=4), 'ABCDE')
        self.assertIsNone(posts.instagram_album(dict(media_type=2), 'ABCDE'))

    def test_x_photo_order_and_quote(self):
        photos = [dict(type='photo', media_url_https=self.x + key + '.jpg', url='https://t.co/link') for key in 'cadb']
        status = dict(full_text='A new day. Full text https://t.co/link', extended_entities=dict(media=photos))
        post = engine.album_metadata(posts.twitter_album(status, '123'))
        self.assertEqual(post['title'], 'A new day')
        self.assertEqual(post['description'], 'A new day. Full text')
        self.assertEqual([entry[0] for entry in post['images']],
                         [self.x + k + '?format=jpg&name=orig' for k in 'cadb'])
        self.assertIsNone(posts.twitter_album(dict(status, quoted_tweet=dict(mediaDetails=photos)), '123'))
        self.assertEqual(len(posts.twitter_album(dict(status, mediaDetails=photos[:1]), '123')['images']), 1)

    def test_reject_missing_or_unrelated_photos(self):
        for addr in ('https://pbs.twimg.com/profile_images/avatar.jpg', self.ig + 'foreign', 'https://127.0.0.1/a'):
            with self.assertRaises(engine.JobError):
                engine.album_metadata(dict(platform='X', id='123', images=[[addr]]))
        with self.assertRaises(ValueError):
            posts_redirect = engine.PictureRedirect()
            posts_redirect.redirect_request(posts.Request(self.image), None, 302, '', {}, self.ig + 'other')

    def test_titles(self):
        self.assertEqual(engine.album_title(dict(platform='Instagram', id='ABCDE', desc='')), 'Instagram图文 - ABCDE')
        self.assertEqual(engine.album_title(dict(platform='X', id='123', desc='https://t.co/link')), 'X图文 - 123')
        self.assertEqual(engine.album_title(dict(platform='小红书', id='123', desc='文案。第二句', title='笔记标题')), '笔记标题')

    def test_no_silent_type_changes(self):
        with patch.object(posts, 'resolve', return_value=(None, None, 'https://x.com/me/status/1')):
            with self.assertRaises(engine.JobError):
                engine.run('https://x.com/me/status/1', HERE, 'best', 'video', 'album')


if __name__ == '__main__':
    unittest.main(verbosity=2)
