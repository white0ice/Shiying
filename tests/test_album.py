"""Offline checks. Run with python3 -IBS tests/test_album.py."""
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import os
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest
from unittest.mock import patch
from urllib.error import URLError

HERE = Path(__file__).resolve().parent
RESOURCES = Path(os.environ.get('SHIYING_RUNTIME') or (Path(sys.executable).parent if os.name == 'nt' else HERE.parent / 'build/拾影.app/Contents/Resources'))
BIN = RESOURCES if os.name == 'nt' else RESOURCES / 'runtime/bin'
sys.dont_write_bytecode = True
sys.path[:0] = [str(HERE.parent/('windows' if os.name=='nt' else 'macos')), str(HERE.parent/'shared'), str(RESOURCES / 'vendor')]
import engine


def jpeg(color):
    return subprocess.check_output([
        str(BIN / 'ffmpeg'), '-nostdin', '-v', 'error', '-f', 'lavfi',
        '-i', f'color=c={color}:s=64x64', '-frames:v', '1', '-f', 'image2pipe',
        '-vcodec', 'mjpeg', 'pipe:1'])


class AlbumTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.photos = {f'https://p11-sign.douyinpic.com/{name}.jpeg?test=private': jpeg(color)
                      for name, color in [('b', 'crimson'), ('a', 'navy')]}

    def setUp(self):
        temp = TemporaryDirectory(dir=HERE, prefix='图文-')
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.info = dict(id='1234567890123456789', title='海边散步 V2.0', uploader='示例作者',
                         description='海边散步 V2.0。完整文案\n第二行 #风景',
                         images=[[url] for url in self.photos])
        for p in [patch.object(socket, 'getaddrinfo', side_effect=AssertionError('禁止联网')),
                  patch.dict(os.environ, PATH=str(BIN) + os.pathsep + os.environ['PATH']),
                  patch.object(engine, 'send')]:
            p.start()
            self.addCleanup(p.stop)

    def test_title(self):
        item = dict(aweme_id=self.info['id'], desc=self.info['description'])
        self.assertEqual(engine.album_title(item), self.info['title'])
        self.assertEqual(engine.album_title(dict(item, item_title='作品标题')), '作品标题')

    def test_safe_folder_component(self):
        for text in ('', '.', '..', '../上层/路径', '/tmp/逃逸', '子目录\\文件', 'a\0b', '图' * 500):
            with self.subTest(text=text[:15]):
                title = engine.album_title(dict(aweme_id=self.info['id'], desc=text))
                self.assertNotIn(title, ('', '.', '..'))
                self.assertNotRegex(title, r'[/\\\x00]')
                self.assertLessEqual(len(title.encode('utf-8')), 255)

    def test_download_validation(self):
        url, data = next(iter(self.photos.items()))

        def read(body, size):
            response = BytesIO(body)
            response.headers = {'Content-Length': str(size)}
            response.status = 200
            with patch.object(engine, 'build_opener') as opener:
                opener.return_value.open.return_value = response
                return engine.fetch_picture(url)

        self.assertEqual(read(data, len(data)), (data, 'jpg'))
        for body, size in ((data, len(data) + 1), (b'<html>error</html>', 0),
                           (data[:-2], 0), (b'\xff\xd8\xffbad\xff\xd9', 0)):
            with self.subTest(size=size, length=len(body)), self.assertRaises(ValueError):
                read(body, size)

    def test_unsafe_picture_address(self):
        for bad in ('file:///tmp/file', 'http://p11-sign.douyinpic.com/a.jpeg',
                    'https://p11-sign.douyinpic.com.invalid/a.jpeg', 'https://127.0.0.1/a.jpeg',
                    'https://user@p11-sign.douyinpic.com/a.jpeg'):
            with self.subTest(address=bad), self.assertRaises(ValueError):
                engine.fetch_picture(bad)

    def test_metadata_and_preferred_format(self):
        jpg, other = self.photos
        webp = jpg.replace('.jpeg', '.webp')
        item = dict(aweme_id=self.info['id'], desc=self.info['description'],
                    author=dict(nickname=self.info['uploader']),
                    images=[dict(download_url_list=[webp, jpg, jpg]), dict(url_list=[other])])
        self.assertEqual(engine.album_metadata(item), dict(self.info, images=[[jpg, webp], [other]]))
        item['images'].append(dict(url_list=['https://invalid.example/blank']))
        with self.assertRaises(engine.JobError):
            engine.album_metadata(item)

    def check_album(self, folder):
        self.assertEqual(folder.parent, self.folder)
        self.assertEqual({p.name for p in folder.iterdir()}, {'01.jpg', '02.jpg', '文案.txt'})
        for i, expected in enumerate(self.photos.values(), 1):
            self.assertEqual((folder / f'{i:02d}.jpg').read_bytes(), expected)
        text = (folder / '文案.txt').read_text(encoding='utf-8')
        self.assertIn(self.info['description'], text)
        self.assertNotIn('test=private', text)
        self.assertNotIn('test=private', str(engine.send.call_args_list))

    def save(self):
        return engine.save_album(self.info, self.folder)[0]

    def fetch(self, url):
        return self.photos[url], 'jpg'

    def test_order_caption_and_duplicate(self):
        with patch.object(engine, 'fetch_picture', self.fetch):
            first = self.save()
            self.assertEqual(first.name, self.info['title'])
            self.check_album(first)
            (first / '文案.txt').write_text('用户编辑', encoding='utf-8')
            second = self.save()
            self.assertNotEqual(first, second)
            self.assertEqual((first / '文案.txt').read_text(encoding='utf-8'), '用户编辑')
            self.check_album(second)
            self.assertEqual(set(self.folder.iterdir()), {first, second})

    def test_existing_symlink(self):
        link = self.folder / self.info['title']
        target = self.folder / '原件'
        target.mkdir()
        link.symlink_to(target, target_is_directory=True)
        with patch.object(engine, 'fetch_picture', self.fetch):
            self.check_album(self.save())
        self.assertTrue(link.is_symlink())
        self.assertFalse(list(target.iterdir()))

    def test_concurrent_same_title(self):
        halfway = Barrier(2, timeout=8)

        def synced_fetch(url):
            if url == self.info['images'][1][0]:
                halfway.wait()
            return self.fetch(url)

        with patch.object(engine, 'fetch_picture', synced_fetch), ThreadPoolExecutor(2) as pool:
            futures = [pool.submit(self.save) for _ in range(2)]
            first, second = [job.result() for job in futures]
        self.assertNotEqual(first, second)
        self.assertEqual(set(self.folder.iterdir()), {first, second})
        self.check_album(first)
        self.check_album(second)

    def test_fallback_preserves_order(self):
        bad = 'https://p11-sign.douyinpic.com/missing.jpeg'
        self.info['images'][0].insert(0, bad)

        def flaky(url):
            if url == bad:
                raise URLError('test')
            return self.fetch(url)

        with patch.object(engine, 'fetch_picture', flaky):
            self.check_album(self.save())

    def test_failed_second_image(self):
        with patch.object(engine, 'fetch_picture', side_effect=[
                self.fetch(next(iter(self.photos))), URLError('test')]):
            with self.assertRaises(engine.JobError):
                self.save()
        self.assertFalse(list(self.folder.iterdir()))

    def test_cancel_second_image(self):
        with patch.object(engine, 'fetch_picture', side_effect=[
                self.fetch(next(iter(self.photos))), KeyboardInterrupt()]):
            with self.assertRaises(KeyboardInterrupt):
                self.save()
        self.assertFalse(list(self.folder.iterdir()))


if __name__ == '__main__':
    unittest.main(verbosity=2)
