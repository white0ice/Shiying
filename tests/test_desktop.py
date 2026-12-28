"""在构建好的 Windows 目录运行。参数是一段带音轨、短边至少 480 的 MP4 测试片。"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json
import os
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading
import time

os.environ['QT_QPA_PLATFORM']='offscreen'
from app import QApplication, QSettings, Window
from system_io import filename


class Clip(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path!='/clip.mp4':
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header('Content-Type','video/mp4')
        self.send_header('Content-Length',str(len(sample)))
        self.end_headers()
        self.wfile.write(sample)

    def log_message(self,*args):
        pass


def wait_for(test):
    end=time.monotonic()+70
    while not test():
        app.processEvents()
        time.sleep(.04)
        if time.monotonic()>end:
            raise TimeoutError()
    app.processEvents()


def save(mode):
    window.options.options[mode].click()
    if mode=='video' and window.local:
        window.quality.setCurrentIndex(1)
    window.action.click()
    wait_for(lambda:window.running is None)
    row=window.rows[0]
    print(mode,row.state,row.message,flush=True)
    assert row.path and row.path.is_file() and row.path.parent==dest
    assert not window.items
    blob=subprocess.check_output(['ffprobe.exe','-v','error','-print_format','json','-show_streams',str(row.path)])
    streams=json.loads(blob)['streams']
    expected={'video':['audio','video'],'silent':['video'],'audio':['audio']}[mode]
    assert sorted(s['codec_type'] for s in streams)==expected
    return row,streams


sample=Path(sys.argv[1]).read_bytes()
assert filename('CON')=='_CON' and filename('a<b>.')=='a_b_'
app=QApplication([])
with TemporaryDirectory(prefix='拾影测试-') as tmp, ThreadingHTTPServer(('127.0.0.1',0),Clip) as server:
    threading.Thread(target=server.serve_forever,daemon=True).start()
    dest=Path(tmp)/'我的 下载'
    prefs=QSettings(str(Path(tmp)/'test.ini'),QSettings.IniFormat)
    prefs.setValue('folder',str(dest))
    window=Window(prefs)
    window.show()
    window.switch.options['night'].click()
    assert window.dark
    window.editor.setPlainText(f'分享文案 http://127.0.0.1:{server.server_port}/clip.mp4 测试')
    wait_for(lambda:window.stack.currentIndex()==1 and window.inspect is None)
    assert window.info,window.explain.text()
    original,_=save('video')
    server.shutdown()
    assert original.path.read_bytes()==sample
    for mode in ('video','audio','silent'):
        window.local_preview(original)
        wait_for(lambda:window.inspect is None)
        assert window.info.get('audio') and len(window.info.get('qualities',[]))>1
        size=window.info['qualities'][1]
        result,streams=save(mode)
        if mode=='video':
            v=next(s for s in streams if s['codec_type']=='video')
            assert min(v['height'],v['width'])==size
    assert original.path.read_bytes()==sample
    assert not list(dest.glob('.拾影*'))
    assert 'http://' not in prefs.value('history')
    window.close()
    restored=Window(prefs)
    assert restored.dark and len(restored.rows)==4
    restored.close()
print('OK',flush=True)
