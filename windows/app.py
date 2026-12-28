"""拾影 Windows 桌面版。剪贴板仅在用户粘贴时读取，历史仅保留已保存路径与平台。"""
import html
import json
import os
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor')]
if os.name == 'nt':
    import ctypes
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('Jing.Shiying.Desktop')
    dll_paths = [os.add_dll_directory(str(ROOT/'vendor'/lib)) for lib in ('PySide6','shiboken6')]
    os.environ['QT_PLUGIN_PATH'] = str(ROOT / 'vendor/PySide6/plugins')
    os.environ['QT_MEDIA_BACKEND'] = 'ffmpeg'
    os.environ['PATH'] = str(ROOT) + os.pathsep + os.environ.get('PATH', '')

from PySide6.QtCore import (QProcess, QProcessEnvironment, QObject, QSettings, QSize, QStandardPaths,
                            Qt, QTimer, QUrl, Signal, QRectF, QPointF)
from PySide6.QtGui import (QColor, QDesktopServices, QFont, QIcon, QLinearGradient, QPainter, QPen,
                           QPixmap, QShortcut, QKeySequence)
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QApplication, QWidget, QFrame, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QPlainTextEdit, QScrollArea, QComboBox, QProgressBar, QMessageBox, QFileDialog, QDialog, QButtonGroup,
    QSizePolicy, QSlider, QStackedWidget)

SITES = {
 '抖音': ('tiktok','douyin.com','iesdouyin.com'), '小红书': ('xiaohongshu','xiaohongshu.com','xhslink.com','xhslink.cn'),
 'Instagram': ('instagram','instagram.com','instagr.am'), 'X': ('x','x.com','twitter.com','t.co'),
 'YouTube': ('youtube','youtube.com','youtu.be','youtube-nocookie.com'), '哔哩哔哩': ('bilibili','bilibili.com','b23.tv'),
 'TikTok': ('tiktok','tiktok.com'), 'Facebook': ('facebook','facebook.com','fb.watch','fb.com'),
 'Vimeo': ('vimeo','vimeo.com'), 'Reddit': ('reddit','reddit.com','redd.it'), 'Pinterest': ('pinterest','pinterest.com','pin.it')}
MODES = {'video':'视频含声音', 'audio':'仅声音', 'silent':'无声视频'}
MEDIA = {'.mp4','.mov','.m4v','.mkv','.webm','.avi','.flv','.ts','.mpeg','.m4a'}
PATHS = {
 'sun':'M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M19 5l-1.5 1.5m-11 11L5 19 M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0',
 'moon':'M20.8 13.8A9 9 0 0 1 10.2 3.2 9 9 0 1 0 20.8 13.8 M17 3v5m-2.5-2.5h5',
 'folder':'M2 7V5q0-1 2-1h5l2 2h9q2 0 2 2v10q0 2-2 2H4q-2 0-2-2Z M2 10h20',
 'link':'M10 13a4.8 4.8 0 0 0 7.2 0l3-3a4.7 4.7 0 0 0-6.7-6.7l-2 2 M14 11a4.8 4.8 0 0 0-7.2 0l-3 3a4.7 4.7 0 0 0 6.7 6.7l2-2',
 'paste':'M8 5H5q-2 0-2 2v12q0 2 2 2h10q2 0 2-2v-2M16 5h2q2 0 2 2v3 M8 3h8v4H8z M11 13h11m-4-4 4 4-4 4',
 'down':'M12 3v13m-5-5 5 5 5-5 M4 18v3h16v-3',
 'help':'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M9 9a3 3 0 1 1 4.3 2.7Q12 12.5 12 14 M12 17v.1',
 'close':'M6 6l12 12M18 6 6 18','play':'M6 4v16l13-8Z','prev':'M15 5l-7 7 7 7','next':'M9 5l7 7-7 7',
 'sliders':'M3 7h6m4 0h8M3 17h11m4 0h3 M9 5h4v4H9z M14 15h4v4h-4z',
 'retry':'M3 11a9 9 0 1 1 2 7 M3 4v7h7','web':'M13 3h8v8m0-8L10 14M9 5H4v15h15v-5',
 'stack':'M12 3 2 8l10 5 10-5-10-5M2 12l10 5 10-5M2 16l10 5 10-5',
 'done':'M21 12a9 9 0 1 1-9-9 9 9 0 0 1 9 9M8 12l3 3 5-6',
}
BLUE='#3468fa'
def svg_icon(key, color=BLUE, size=20):
    if key in SITES:
        raw = (ROOT/'Icons'/(SITES[key][0]+'.svg')).read_text('utf8').replace('<svg ',f'<svg fill="{color}" ',1)
    else:
        raw = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{PATHS.get(key, PATHS["web"])}" fill="none" stroke="{color}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/></svg>'
    pix = QPixmap(size*2,size*2)
    pix.fill(Qt.transparent)
    paint = QPainter(pix)
    QSvgRenderer(raw.encode('utf8')).render(paint)
    paint.end()
    pix.setDevicePixelRatio(2)
    return QIcon(pix)


def links(text):
    values = []
    for tok in re.findall(r'https?://[^\s<>「」『』【】。，、！；？“”‘’"\\]+', text[:60000], re.I):
        tok = tok.rstrip(".,;!：）'】]")
        while tok.endswith(')') and tok.count('(')<tok.count(')'):
            tok=tok[:-1]
        try:
            u = urlsplit(tok)
            if not u.hostname or u.username is not None or u.port == 0 or len(tok)>12000:
                continue
            if u.hostname.startswith(('xhslink.', 'v.douyin.com')):
                tok=re.split(r'[\u4e00-\u9fff]',tok,maxsplit=1)[0]
            if tok not in values:
                values.append(tok)
        except ValueError:
            continue
    return values


def site(url):
    host=urlsplit(url).hostname or ''
    return next((key for key,(_, *hosts) in SITES.items() if any(host==h or host.endswith('.'+h) for h in hosts)), '网页')


def layout(owner=None, vertical=False, gap=10, pad=0):
    box=(QVBoxLayout if vertical else QHBoxLayout)(owner)
    box.setContentsMargins(pad,pad,pad,pad)
    box.setSpacing(gap)
    return box


def label(text, name=''):
    w=QLabel()
    w.setTextFormat(Qt.PlainText)
    w.setText(str(text))
    w.setObjectName(name)
    return w


def button(text, slot, icon='', name='', tip=''):
    b=QPushButton(text)
    if icon:
        b.setIcon(svg_icon(icon,'#ffffff' if name=='primary' else '#6387ff'))
        b.setIconSize(QSize(18,18))
    b.setObjectName(name)
    if tip:
        b.setToolTip(tip)
        b.setAccessibleName(tip)
    if not text:
        b.setFixedSize(34,34)
    b.clicked.connect(lambda checked=False:slot())
    b.setCursor(Qt.PointingHandCursor)
    return b


def segment(items, slot):
    bar=QFrame()
    bar.setObjectName('segment')
    row=layout(bar,gap=2,pad=3)
    group=QButtonGroup(bar)
    bar.options={}
    for key, text in items.items():
        b=button(text,lambda k=key:slot(k),name='choice')
        b.setCheckable(True)
        bar.options[key]=b
        group.addButton(b)
        row.addWidget(b)
    next(iter(bar.options.values())).setChecked(True)
    return bar


def trim(w,text):
    w.setToolTip(str(text))
    w.setText(w.fontMetrics().elidedText(str(text),Qt.ElideMiddle,max(80,w.width()-6)))


def open_path(path):
    path=Path(path)
    if path.is_dir() or (path.is_file() and path.suffix.lower() in MEDIA):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


class Worker(QObject):
    event=Signal(dict)
    ended=Signal()

    def __init__(self,parent,params):
        super().__init__(parent)
        self.params=params
        self.proc=QProcess(self)
        self.buffer=bytearray()
        self.finished=False
        self.scratch=None
        self.proc.readyReadStandardOutput.connect(self.read)
        self.proc.setStandardErrorFile(QProcess.nullDevice())
        self.proc.finished.connect(self.finish)
        self.proc.errorOccurred.connect(self.on_error)

    def start(self):
        folder=Path(self.params['folder'])
        env=QProcessEnvironment.systemEnvironment()
        env.insert('PATH',str(ROOT)+os.pathsep+os.environ['PATH'])
        env.insert('YTDLP_NO_PLUGINS','1')
        env.remove('SHIYING_SCRATCH')
        if self.params['mode']!='inspect':
            try:
                folder.mkdir(parents=True,exist_ok=True)
                self.scratch=TemporaryDirectory(prefix='.拾影任务-',dir=folder,ignore_cleanup_errors=True)
                env.insert('SHIYING_SCRATCH',self.scratch.name)
            except OSError:
                self.event.emit(dict(event='error',message='无法写入文件夹，请更改保存位置。'))
                self.finish()
                return
        self.proc.setProcessEnvironment(env)
        self.proc.setWorkingDirectory(str(ROOT))
        exe=ROOT/'python.exe' if os.name=='nt' else sys.executable
        script=ROOT/('local.py' if self.params.get('source') else 'engine.py')
        self.proc.start(str(exe),['-IBS',str(script)])
        self.proc.write(json.dumps(self.params,ensure_ascii=False).encode('utf8')+b'\n')
        self.proc.closeWriteChannel()

    def read(self):
        self.buffer.extend(bytes(self.proc.readAllStandardOutput()))
        while b'\n' in self.buffer:
            line,_,self.buffer=self.buffer.partition(b'\n')
            try:
                ev=json.loads(line)
                if isinstance(ev,dict):
                    self.event.emit(ev)
            except (ValueError,UnicodeError):
                pass

    def on_error(self,error):
        if error==QProcess.FailedToStart:
            self.event.emit(dict(event='error',message='下载组件无法启动，请重新安装拾影。'))
            self.finish()

    def finish(self,*_):
        if self.finished:
            return
        self.finished=True
        self.read()
        if self.scratch:
            self.scratch.cleanup()
        self.ended.emit()
        self.deleteLater()

    def cancel(self):
        if not self.finished:
            self.proc.kill()


class Background(QWidget):
    dark=False

    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        bg=QLinearGradient(0,0,self.width(),120)
        colors=['#152858','#0b1021','#321530'] if self.dark else ['#dbe8ff','#f4f7ff','#ffe8f2']
        for position,color in zip([0,.57,1],colors):
            bg.setColorAt(position,QColor(color))
        p.fillRect(self.rect(),bg)
        p.fillRect(self.rect(),QColor(9,14,30,40) if self.dark else QColor(250,251,255,45))
        p.setOpacity(.24)
        c=self.width()*.39
        for x,w,t,k in [(-96,150,2,BLUE),(-68,168,9,BLUE),(-26,144,4,BLUE),(13,173,2,'#8c51fc'),
                         (28,188,13,'#f62e83'),(70,161,4,'#f62e83'),(99,177,1,'#f62e83')]:
            grad=QLinearGradient(c+x,110,c+x+w,0)
            grad.setColorAt(0,QColor(0,0,0,0));grad.setColorAt(1,QColor(k))
            p.setPen(QPen(grad,t))
            p.drawLine(QPointF(c+x,110),QPointF(c+x+w,110-w*.64))
        p.end()


def theme(dark):
    bg,text,muted,box,tone,edge,ink=(
        ('#181f35','#f2f5ff','#adb9d2','#10172a','#252d47','#374562','#9db7ff') if dark else
        ('#ffffff','#15213c','#5d6b84','#f7f9ff','#eef2fb','#dfe5f2','#285bd9'))
    return f"""
    QWidget {{ color:{text}; font-size:14px; }}
    QLabel {{background:transparent;}}
    QFrame#card, QFrame#job {{background:{bg}; border:1px solid {edge}; border-radius:18px;}}
    QFrame#job {{border-radius:14px;}}
    QFrame#segment {{background:{tone};border-radius:11px;}}
    QLabel#brand {{font-size:28px; font-weight:900; font-style:italic;}}
    QLabel#heading {{font-size:18px;font-weight:700;}}
    QLabel#title {{font-size:19px;font-weight:700;}}
    QLabel#jobTitle {{font-size:15px;font-weight:600;}}
    QLabel#muted, QLabel#small {{color:{muted};font-size:13px;}}
    QLabel#small {{font-size:12px;}}
    QLabel#hint {{color:{ink};font-size:13px;}}
    QLabel#error {{color:{"#ff8cae" if dark else "#c32b57"}; font-size:13px;}}
    QLabel#count {{color:{ink};font-size:12px;font-weight:700;background:{tone};padding:4px 9px;border-radius:9px;}}
    QLabel#poster {{background:{box};border-radius:12px;color:{muted};font-size:13px;}}
    QPlainTextEdit {{padding:10px;color:{text};font-size:15px;background:{box};border:1px solid {edge};border-radius:12px;selection-background-color:#476bff;}}
    QPlainTextEdit:focus {{border:1px solid #567bff;}}
    QPushButton,QComboBox {{background:{tone};padding:8px 12px;border-radius:9px;border:none;font-weight:500;}}
    QPushButton#choice {{padding:6px 15px; color:{muted};background:transparent; border-radius:8px;}}
    QPushButton#choice:checked {{color:{ink};background:{bg};font-weight:600;}}
    QPushButton#flat {{background:transparent;color:{ink};padding:5px;}}
    QPushButton:hover,QPushButton#flat:hover,QPushButton#choice:hover,QComboBox:hover {{background:{"#34405d" if dark else "#e2eaff"};}}
    QPushButton:focus,QComboBox:focus {{border:1px solid #6982ef;}}
    QPushButton#primary {{padding:10px 20px;border-radius:12px; color:white; font-size:15px; font-weight:700;
       background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #105fea,stop:0.53 #4f43f0,stop:1 #dd1869);}}
    QPushButton#primary:hover {{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #2673ff,stop:1 #f32282);}}
    QPushButton:disabled, QPushButton#primary:disabled,QPushButton#choice:disabled {{color:{muted};background:{tone};}}
    QComboBox {{padding-right:24px;}} QComboBox QAbstractItemView,QDialog,QMessageBox {{background:{bg}; color:{text};}}
    QScrollArea,QWidget#rows {{border:0;background:transparent;}}
    QScrollBar:vertical {{background:transparent;width:9px;}}
    QScrollBar::handle:vertical {{background:{edge};min-height:30px;border-radius:4px;}}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{height:0;}}
    QProgressBar {{background:{tone};border:none;border-radius:3px;max-height:6px;}}
    QProgressBar::chunk {{background:#526dfb;border-radius:3px;}}
    QToolTip {{background:{bg};color:{text};border:1px solid {edge};padding:5px;}}
    """


class Entry(QFrame):
    def __init__(self, app, data):
        super().__init__()
        self.app=app
        self.data=data
        self.path=None
        self.state='waiting'
        self.setObjectName('job')
        box=layout(self,gap=15,pad=14)
        self.mark=label('','poster')
        self.mark.setFixedSize(68,50)
        self.mark.setAlignment(Qt.AlignCenter)
        box.addWidget(self.mark)
        copy=layout(vertical=True,gap=5)
        self.name=label('','jobTitle')
        self.detail=label('','muted')
        for w in [self.name,self.detail]:
            w.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
            copy.addWidget(w)
        self.progress=QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(5)
        self.progress.hide()
        copy.addWidget(self.progress)
        box.addLayout(copy,1)
        self.actions=layout(gap=5)
        box.addLayout(self.actions)
        self.title=data.get('title') or data['site']
        self.status('等待下载')
        self.controls()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        trim(self.name,self.title)
        trim(self.detail,self.message)

    def status(self,msg,frac=None):
        self.message=self.data['site']+'   ·   '+msg
        trim(self.name,self.title)
        trim(self.detail,self.message)
        if frac is not None:
            self.progress.setRange(0,100)
            self.progress.setValue(min(100,max(0,int(frac*100))))
        elif self.state=='active':
            self.progress.setRange(0,0)
        self.progress.setVisible(self.state=='active')

    def controls(self):
        while self.actions.count():
            self.actions.takeAt(0).widget().deleteLater()
        def add(tip,icon,fn):
            self.actions.addWidget(button('',fn,icon,'flat',tip))
        if self.path:
            if self.path.is_dir():
                add('打开图文文件夹','folder',lambda:open_path(self.path))
            else:
                if self.path.suffix.lower()!='.m4a':
                    add('预览、改画质或提取声音','sliders',lambda:self.app.local_preview(self))
                add('播放','play',lambda:open_path(self.path))
                add('打开所在文件夹','folder',lambda:open_path(self.path.parent))
        elif self.state in ('failed','cancelled'):
            self.actions.addWidget(button('重试',lambda:self.app.retry(self),'retry'))
            add('移除这条记录','close',lambda:self.app.remove(self))
        else:
            add('取消任务','close',lambda:self.app.cancel(self))
        self.tint()

    def tint(self):
        self.mark.setPixmap(svg_icon(self.data['site'],'#a9bbff' if self.app.dark else '#354875',24).pixmap(24,24))

    def saved(self,path,message):
        self.path=path
        self.state='saved'
        self.title=path.name if path.is_dir() else re.sub(r' - [a-zA-Z0-9_-]{8,}$','',path.stem)
        desc='图文' if path.is_dir() else path.suffix[1:].upper()
        self.status(desc+'   ·   '+message)
        self.controls()


class Window(Background):
    def __init__(self,settings=None):
        super().__init__()
        self.prefs=settings if settings is not None else QSettings('Shiying','Desktop')
        self.dark=self.prefs.value('dark',False,type=bool)
        self.folder=Path(self.prefs.value('folder',str(Path(QStandardPaths.writableLocation(QStandardPaths.DownloadLocation))/'拾影下载')))
        self.rows=[]
        self.filter='all'
        self.items=[]
        self.idx=0
        self.info={}
        self.inspect=None
        self.running=None
        self.current=None
        self.stopping=False
        self.local=None
        self.poster_request=None
        self.net=QNetworkAccessManager(self)
        self.mode='video'
        self.choice='album'
        self.timer=QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(lambda:self.preview(0))
        self.setWindowTitle('拾影')
        self.setWindowIcon(QIcon(str(ROOT/'app.ico')))
        self.resize(910,730)
        self.setMinimumSize(795,610)
        outer=layout(self,True,gap=16)
        outer.setContentsMargins(28,18,28,20)
        head=layout(gap=10)
        mark=label('')
        mark.setPixmap(QPixmap(str(ROOT/'logo.png')).scaled(60,60,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        head.addWidget(mark)
        brand=layout(vertical=True,gap=0)
        brand.addWidget(label('拾影','brand'))
        brand.addWidget(label('多平台视频 · 图文下载','muted'))
        head.addLayout(brand)
        head.addStretch()
        self.switch=segment({'day':'','night':''},self.change_theme)
        self.switch.setFixedHeight(36)
        for key,b in self.switch.options.items():
            b.setFixedSize(35,30)
            b.setAccessibleName('白天模式' if key=='day' else '夜间模式')
            b.setToolTip(b.accessibleName())
        head.addWidget(self.switch)
        head.addWidget(button(' 打开下载目录',self.open_folder,'folder'))
        head.addWidget(button('',self.help,'help','flat','使用帮助'))
        outer.addLayout(head)
        self.card=QFrame()
        self.card.setObjectName('card')
        card=layout(self.card,True,gap=11,pad=19)
        self.stack=QStackedWidget()
        self.stack.addWidget(self.make_input())
        self.stack.addWidget(self.make_preview())
        self.stack.setFixedHeight(178)
        card.addWidget(self.stack)
        self.alert=label('','error')
        self.alert.hide()
        card.addWidget(self.alert)
        actions=layout(gap=9)
        self.folder_btn=button('选择保存位置',self.pick_folder,'folder','flat')
        self.update_folder()
        actions.addWidget(self.folder_btn)
        actions.addStretch()
        self.quality=QComboBox()
        self.quality.setAccessibleName('分辨率')
        self.quality.setToolTip('分辨率按画面短边标注')
        self.quality.setMinimumWidth(155)
        self.quality.hide()
        actions.addWidget(self.quality)
        self.all_btn=button('全部下载',lambda:self.enqueue(True))
        self.all_btn.hide()
        actions.addWidget(self.all_btn)
        self.action=button(' 粘贴并预览',self.act,'paste','primary')
        self.action.setFixedSize(162,44)
        actions.addWidget(self.action)
        card.addLayout(actions)
        outer.addWidget(self.card)
        bar=layout()
        stripe=label('')
        stripe.setFixedSize(5,18)
        stripe.setStyleSheet('background:#ff327e;border-radius:2px')
        bar.addWidget(stripe)
        bar.addWidget(label('下载列表','heading'))
        self.count=label('0','count')
        bar.addWidget(self.count)
        bar.addStretch()
        self.tabs=segment({'all':'全部','active':'进行中','saved':'已完成'},self.show_filter)
        bar.addWidget(self.tabs)
        outer.addLayout(bar)
        self.listview=QScrollArea()
        self.listview.setWidgetResizable(True)
        self.listview.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        body=QWidget()
        body.setObjectName('rows')
        self.listview.setWidget(body)
        self.jobs=layout(body,True,gap=8)
        self.empty=QFrame()
        self.empty.setObjectName('card')
        inner=layout(self.empty,True,gap=12,pad=12)
        inner.addStretch()
        icon=label('')
        icon.setPixmap(svg_icon('stack','#7895f6',36).pixmap(36,36))
        inner.addWidget(icon,0,Qt.AlignCenter)
        self.empty_text=label('','muted')
        inner.addWidget(self.empty_text,0,Qt.AlignCenter)
        inner.addStretch()
        self.jobs.addWidget(self.empty,1)
        self.jobs.addStretch()
        outer.addWidget(self.listview,1)
        self.change_theme('night' if self.dark else 'day')
        self.restore()
        self.refresh()
        for key,fn in [('Ctrl+Return',self.act),('Ctrl+Shift+V',self.paste),('Ctrl+O',self.open_folder),
                       ('Ctrl+Shift+D',self.pick_folder),('Esc',self.reset),('F1',self.help)]:
            QShortcut(QKeySequence(key),self,activated=fn)
        self.editor.setFocus()

    def make_input(self):
        page=QWidget()
        box=layout(page,True,gap=9)
        top=layout()
        link=label('')
        link.setPixmap(svg_icon('link').pixmap(20,20))
        top.addWidget(link)
        top.addWidget(label('作品链接','heading'))
        self.recognized=label('','hint')
        top.addWidget(self.recognized)
        top.addStretch()
        self.clear=button('清空',self.reset,name='flat')
        self.clear.hide()
        top.addWidget(self.clear)
        top.addWidget(label('Ctrl  V','count'))
        box.addLayout(top)
        self.editor=QPlainTextEdit()
        self.editor.setAccessibleName('作品链接或分享文案')
        self.editor.setPlaceholderText('粘贴链接或整段分享文案，自动预览视频或图文。多条链接请换行')
        self.editor.textChanged.connect(self.changed)
        box.addWidget(self.editor,1)
        foot=layout(gap=7)
        self.site_marks={}
        for name in list(SITES)[:6]:
            mark=label('')
            self.site_marks[name]=mark
            foot.addWidget(mark)
            foot.addWidget(label(name,'muted'))
            foot.addSpacing(7)
        foot.addStretch()
        foot.addWidget(button('更多平台  ›',self.help,name='flat'))
        box.addLayout(foot)
        return page

    def make_preview(self):
        page=QWidget()
        box=layout(page,True,gap=8)
        top=layout(gap=6)
        top.addWidget(button('返回',lambda:self.reset(True),'prev','flat'))
        self.prev=button('',lambda:self.preview(self.idx-1),'prev','flat','上一条')
        self.next=button('',lambda:self.preview(self.idx+1),'next','flat','下一条')
        self.number=label('','muted')
        for item in (self.prev,self.number,self.next):
            top.addWidget(item)
        top.addStretch()
        top.addWidget(button('粘贴新链接',self.paste,'paste','flat'))
        top.addWidget(button('',self.reset,'close','flat','关闭预览'))
        box.addLayout(top)
        row=layout(gap=18)
        self.poster=button('',self.play,name='poster')
        self.poster.setFixedSize(164,128)
        self.poster.setIconSize(QSize(156,120))
        self.poster.setAccessibleName('查看作品')
        row.addWidget(self.poster)
        desc=layout(vertical=True,gap=6)
        meta=layout(gap=6)
        self.byline=label('','muted')
        self.byline.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        meta.addWidget(self.byline,1)
        self.choose=segment({'album':'图文','video':'视频'},self.choose_type)
        meta.addWidget(self.choose)
        self.play_btn=button('播放',self.play,'play','flat')
        meta.addWidget(self.play_btn)
        self.web=button('原网页',self.open_web,'web','flat')
        meta.addWidget(self.web)
        desc.addLayout(meta)
        self.heading=label('','title')
        self.heading.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        desc.addWidget(self.heading)
        self.options=segment(MODES,self.select_mode)
        desc.addWidget(self.options,0,Qt.AlignLeft)
        self.explain=label('','hint')
        self.explain.setWordWrap(True)
        desc.addWidget(self.explain)
        row.addLayout(desc,1)
        box.addLayout(row)
        return page

    def help(self):
        QMessageBox.information(self,'拾影 1.2  ·  使用帮助',
            '粘贴作品链接或分享文案可自动预览，多条链接请换行。\n\n'
            '抖音、小红书、Instagram 和 X 的公开图文按标题建文件夹，按顺序保存图片和文案。同名时自动编号。混合帖可在预览中切换图文或视频。\n\n'
            '视频还支持 YouTube、哔哩哔哩、TikTok、Facebook、Vimeo 等平台。画质按短边标注。可导出 M4A、无声视频，或从已完成列表调整本地视频。\n\n'
            'Ctrl + Shift + V   粘贴并预览\nCtrl + Enter   下载当前作品\nCtrl + O   打开下载目录\n\n'
            '仅下载有权保存的作品。拾影不会读取浏览器登录凭证。网站需要验证、限制访问或仅限 App 查看时可能无法下载。')

    def change_theme(self,key):
        self.dark=key=='night'
        self.prefs.setValue('dark',self.dark)
        self.setStyleSheet(theme(self.dark))
        for k,b in self.switch.options.items():
            b.setChecked(key==k)
            b.setIcon(svg_icon('moon' if k=='night' else 'sun',('#ff579b' if self.dark else BLUE) if k==key else '#8995ae'))
        for name,mark in self.site_marks.items():
            mark.setPixmap(svg_icon(name,'#c1cae2' if self.dark else '#52617e',16).pixmap(16,16))
        for r in self.rows:r.tint()
        self.update()

    def update_folder(self):
        self.folder_btn.setText(' '+self.folder_btn.fontMetrics().elidedText(self.folder.name or str(self.folder),Qt.ElideMiddle,170))
        self.folder_btn.setToolTip('更改保存位置\n'+str(self.folder))

    def pick_folder(self):
        d=QFileDialog.getExistingDirectory(self,'选择保存位置',str(self.folder))
        if d:
            self.folder=Path(d)
            self.prefs.setValue('folder',d)
            self.update_folder()
            self.alert.hide()

    def open_folder(self):
        try:
            self.folder.mkdir(parents=True,exist_ok=True)
            open_path(self.folder)
        except OSError:self.error('保存文件夹不可用，请重新选择。')

    def error(self,text):
        self.alert.setText(text)
        self.alert.show()

    def changed(self):
        self.timer.stop()
        self.alert.hide()
        text=self.editor.toPlainText()
        self.items=links(text)
        self.clear.setVisible(bool(text))
        self.recognized.setText(f'已识别 {len(self.items)} 条' if self.items else '')
        if self.items:self.timer.start(470)

    def reset(self,keep=False):
        self.timer.stop()
        self.stop_inspection()
        if self.local:
            self.items=[]
        self.local=None
        self.info={}
        self.stack.setCurrentIndex(0)
        self.alert.hide()
        if not keep:self.editor.clear()
        self.all_btn.hide()
        self.action.setIcon(svg_icon('paste','#ffffff'))
        self.action.setText(' 查看作品' if self.items else ' 粘贴并预览')
        self.action.setEnabled(True)
        self.quality.hide()
        self.editor.setFocus()

    def paste(self):
        text=QApplication.clipboard().text()
        if not links(text):
            self.error('剪贴板里没有作品链接。')
            return
        self.reset()
        self.editor.setPlainText(text)
        self.preview(0)

    def act(self):
        if not self.action.isEnabled():return
        if self.stack.currentIndex()==0:
            if self.items:self.preview(0)
            elif self.editor.toPlainText().strip():self.error('请粘贴包含 http:// 或 https:// 的链接。')
            else:self.paste()
        elif not self.info:self.preview(self.idx)
        else:self.enqueue()

    def local_preview(self,row):
        if not row.path.is_file():
            self.error('原文件已被移动。')
            return
        self.reset()
        self.local=row.path
        self.local_site=row.data['site']
        self.items=[str(row.path)]
        self.preview(0)

    def stop_inspection(self):
        if self.inspect:
            w,self.inspect=self.inspect,None
            w.cancel()
        if self.poster_request:
            reply,self.poster_request=self.poster_request,None
            reply.abort()

    def preview(self,index):
        if not 0<=index<len(self.items):return
        self.timer.stop()
        self.stop_inspection()
        self.idx=index
        self.info={}
        self.alert.hide()
        self.stack.setCurrentIndex(1)
        self.hero=self.local_site if self.local else site(self.items[index])
        self.number.setText(f'{index+1} / {len(self.items)}')
        for w in (self.prev,self.number,self.next,self.all_btn):
            w.setVisible(len(self.items)>1)
        self.prev.setEnabled(index>0)
        self.next.setEnabled(index+1<len(self.items))
        self.web.setVisible(not self.local)
        self.all_btn.setText(f'全部下载 ({len(self.items)})')
        self.all_btn.setEnabled(False)
        self.action.setEnabled(False)
        self.action.setText(' 正在解析…')
        self.heading.setText('正在读取作品…')
        self.byline.setText(self.hero)
        self.explain.setText('正在获取可用的图片和视频')
        self.explain.show()
        for w in (self.quality,self.choose,self.options,self.play_btn):w.hide()
        self.poster.setIcon(svg_icon(self.hero, '#879dce',46))
        self.poster.setIconSize(QSize(46,46))
        params=dict(folder=str(self.folder),mode='inspect')
        params['source' if self.local else 'url']=self.items[index]
        self.inspect=w=Worker(self,params)
        def update(ev):
            if w!=self.inspect:return
            if ev['event']=='error':
                self.inspect=None
                self.failed_preview(ev['message'])
            elif ev['event']=='info':
                self.inspect=None
                self.info=ev
                self.show_info()
        def ended():
            if w==self.inspect:
                self.inspect=None
                self.failed_preview('读取中断，请检查网络或重新复制链接。')
        w.event.connect(update)
        w.ended.connect(ended)
        w.start()

    def failed_preview(self,text):
        self.explain.setText(text)
        self.heading.setText('暂时无法读取作品')
        self.action.setIcon(svg_icon('retry','#ffffff'))
        self.action.setText(' 重新解析')
        self.action.setEnabled(True)
        self.all_btn.setEnabled(True)

    def show_info(self):
        info=self.info
        self.quality.clear()
        levels=info.get('qualities') or []
        best='原画质' if self.local else '最佳画质'
        self.quality.addItem(best+(f' · {levels[0]}p' if levels else ''),'best')
        for q in levels[1:] if self.local else levels:
            self.quality.addItem(f'{q}p',str(q))
        for key,b in self.options.options.items():
            b.setEnabled(key=='silent' or info.get('audio') is not False)
        self.mode='silent' if info.get('audio') is False else 'video'
        self.options.options[self.mode].setChecked(True)
        self.choose.setVisible(bool(info.get('hasVideo')))
        self.action.setIcon(svg_icon('down','#ffffff'))
        self.all_btn.setEnabled(True)
        self.action.setEnabled(True)
        self.choose_type('album' if info.get('imageCount') else 'video')
        QTimer.singleShot(0,self.update_title)

    def update_title(self):
        if self.info:trim(self.heading,self.info['title'])

    def resizeEvent(self,e):
        super().resizeEvent(e)
        if self.info:self.update_title()

    def choose_type(self,key):
        self.choice=key
        self.choose.options[key].setChecked(True)
        album=key=='album'
        info=self.info
        self.options.setVisible(not album)
        self.explain.setVisible(album)
        fields=[self.hero,info.get('user')]
        if album:
            fields.append(f"图文 · {info['imageCount']} 张")
            self.explain.setText('图片按顺序编号，连同文案放入以作品标题命名的文件夹。')
        elif info.get('duration'):
            secs=int(info['duration'])
            fields.append(f'{secs//60}:{secs%60:02}')
        if not album and info.get('audio') is False:fields.append('原片无声')
        if self.local:fields.append('本地文件')
        self.byline.setText('   ·   '.join(filter(None,fields)))
        self.play_btn.setVisible(not album and bool(self.local or info.get('preview')))
        self.select_mode(self.mode)
        poster=info.get('videoThumbnail') if info.get('hasVideo') and not album else info.get('thumbnail')
        self.load_cover(poster)

    def select_mode(self,mode):
        self.mode=mode
        album=self.choice=='album'
        self.quality.setVisible(not album and mode!='audio')
        self.action.setText(' '+('下载图文' if album else ('导出' if self.local else '下载')+('声音' if mode=='audio' else '视频')))

    def load_cover(self,url):
        if self.poster_request:
            old,self.poster_request=self.poster_request,None
            old.abort()
        self.poster.setIconSize(QSize(46,46))
        self.poster.setIcon(svg_icon(self.hero,'#879dce',46))
        if not url or not url.startswith('https://'):return
        req=QNetworkRequest(QUrl(url))
        req.setTransferTimeout(12000)
        req.setAttribute(QNetworkRequest.CookieLoadControlAttribute,QNetworkRequest.Manual)
        req.setAttribute(QNetworkRequest.CookieSaveControlAttribute,QNetworkRequest.Manual)
        reply=self.net.get(req)
        self.poster_request=reply
        reply.downloadProgress.connect(lambda now,total:reply.abort() if max(now,total)>12_000_000 else None)
        def done():
            if self.poster_request==reply:
                self.poster_request=None
                pix=QPixmap()
                if reply.bytesAvailable()<=12_000_000 and pix.loadFromData(reply.readAll()):
                    self.poster.setIconSize(QSize(152,120))
                    self.poster.setIcon(QIcon(pix))
            reply.deleteLater()
        reply.finished.connect(done)

    def open_web(self):
        if not self.local and self.items:
            QDesktopServices.openUrl(QUrl(self.items[self.idx]))

    def play(self):
        if self.local:
            open_path(self.local)
        elif self.choice=='video' and self.info.get('preview'):
            play_stream(self,self.info['preview'])
        else:self.open_web()

    def restore(self):
        try:
            history=json.loads(self.prefs.value('history','[]'))
            for record in history[:80]:
                path=Path(record['path'])
                if not path.is_absolute() or path.is_symlink() or not path.exists():continue
                if not path.is_dir() and path.suffix.lower() not in MEDIA:continue
                row=Entry(self,{'site':record['site']})
                row.saved(path,'已保存')
                self.jobs.insertWidget(len(self.rows),row)
                self.rows.append(row)
        except (KeyError,TypeError,ValueError,OSError):
            return

    def persist(self):
        recent=[dict(path=str(r.path),site=r.data['site']) for r in self.rows if r.path]
        self.prefs.setValue('history',json.dumps(recent[:80],ensure_ascii=False))

    def show_filter(self,key):
        self.filter=key
        self.tabs.options[key].setChecked(True)
        self.refresh()

    def refresh(self):
        n=0
        for r in self.rows:
            show=(self.filter=='all' or self.filter=='active' and r.state in ('waiting','active') or
                  self.filter=='saved' and r.state=='saved')
            r.setVisible(show)
            if show:n+=1
        self.count.setText(str(len(self.rows)))
        self.empty.setVisible(n==0)
        self.empty_text.setText({'active':'当前没有进行中的任务','saved':'还没有完成的下载','all':'粘贴作品链接，开始第一条下载'}[self.filter])
        self.jobs.setStretch(self.jobs.count()-1,0 if n==0 else 1)

    def enqueue(self,all_items=False):
        selected=self.items if all_items else [self.items[self.idx]]
        added=0
        album=self.choice=='album'
        for u in selected:
            current=u==self.items[self.idx]
            params=dict(folder=str(self.folder),mode='video' if album else self.mode,
                        quality='best' if album or self.mode=='audio' else self.quality.currentData() or 'best',
                        postChoice=self.choice if current and self.info.get('imageCount') else 'auto')
            params['source' if self.local else 'url']=u
            platform=self.local_site if self.local else site(u)
            data=dict(site=platform,title=self.info.get('title') if current else platform,params=params)
            if self.insert_job(data):added+=1
        if added==0:
            self.error('相同任务已在队列中。')
            return
        remaining=[u for u in self.items if u not in selected]
        self.reset()
        if remaining:self.editor.setPlainText('\n'.join(remaining))
        self.show_filter('all')
        self.listview.verticalScrollBar().setValue(0)
        self.start_next()

    def insert_job(self,data):
        if any(r.state in ('active','waiting') and r.data.get('params')==data['params'] for r in self.rows):
            return False
        i=max((i+1 for i,r in enumerate(self.rows) if r.state in ('active','waiting')),default=0)
        row=Entry(self,data)
        self.rows.insert(i,row)
        self.jobs.insertWidget(i,row)
        return True

    def start_next(self):
        if self.running or self.stopping:return
        current=next((r for r in self.rows if r.state=='waiting'),None)
        if not current:return
        self.current=current
        current.state='active'
        current.status('正在启动…')
        self.running=w=Worker(self,current.data['params'])
        w.event.connect(self.receive)
        w.ended.connect(self.ended)
        w.start()

    def receive(self,ev):
        r=self.current
        if not r or (r.state=='cancelled' and ev['event']!='done'):return
        msg=ev['message']
        if ev['event']=='done':
            path=Path(ev['path'])
            if path.parent.resolve()!=Path(r.data['params']['folder']).resolve() or not path.exists():return
            for old in list(self.rows):
                if old.path==path:self.remove(old)
            r.saved(path,msg)
            r.data.pop('params',None)
            self.persist()
        elif ev['event']=='error':
            r.state='failed'
            r.status(msg)
            r.controls()
        else:r.status(msg,ev.get('fraction'))
        self.refresh()

    def ended(self):
        row=self.current
        self.running=self.current=None
        if row.state=='active':
            row.state='failed'
            row.status('下载中断，请检查网络和可用空间后重试。')
            row.controls()
        self.refresh()
        QTimer.singleShot(0,self.start_next)

    def cancel(self,row):
        row.state='cancelled'
        row.status('已取消')
        row.controls()
        if self.current==row and self.running:self.running.cancel()
        self.refresh()

    def remove(self,row):
        self.rows.remove(row)
        self.jobs.removeWidget(row)
        row.deleteLater()
        self.refresh()

    def retry(self,row):
        data=row.data.copy()
        data['params']=dict(data['params'],folder=str(self.folder))
        if self.insert_job(data):
            self.remove(row)
            self.show_filter('all')
            self.start_next()

    def closeEvent(self,event):
        if self.running and QMessageBox.question(self,'退出拾影','退出将取消未完成的任务，已保存文件会保留。确定退出？',
                QMessageBox.Yes | QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:
            event.ignore()
            return
        self.stopping=True
        self.timer.stop()
        for w in self.findChildren(Worker):
            if not w.finished:
                w.cancel()
                w.proc.waitForFinished(3000)
        self.prefs.sync()
        super().closeEvent(event)


def play_stream(owner,url):
    try:
        from PySide6.QtMultimedia import QMediaPlayer,QAudioOutput
        from PySide6.QtMultimediaWidgets import QVideoWidget
    except ImportError:
        owner.open_web()
        return
    if not url.startswith('https://'):return
    win=QDialog(owner)
    win.setWindowTitle(owner.info['title'])
    win.resize(620,570)
    box=layout(win,True,pad=16)
    video=QVideoWidget(win)
    box.addWidget(video,1)
    player=QMediaPlayer(win)
    sound=QAudioOutput(win)
    player.setVideoOutput(video)
    player.setAudioOutput(sound)
    slider=QSlider(Qt.Horizontal)
    slider.setAccessibleName('播放进度')
    row=layout()
    toggle=button('暂停',lambda:player.pause() if player.isPlaying() else player.play())
    player.playingChanged.connect(lambda active:toggle.setText('暂停' if active else '播放'))
    row.addWidget(toggle)
    row.addWidget(slider,1)
    row.addWidget(button('完成',win.accept))
    box.addLayout(row)
    error=label('在线预览不可用，可打开原网页查看。','error')
    box.addWidget(error)
    error.hide()
    player.errorOccurred.connect(lambda *_:error.show())
    player.durationChanged.connect(lambda ms:slider.setRange(0,int(ms)))
    player.positionChanged.connect(lambda ms:slider.setValue(int(ms)) if not slider.isSliderDown() else None)
    slider.sliderMoved.connect(player.setPosition)
    player.setSource(QUrl(url))
    player.play()
    win.exec()
    player.stop()
    win.deleteLater()


def main():
    app=QApplication(sys.argv)
    app.setApplicationName('拾影')
    app.setStyle('Fusion')
    if os.name=='nt':app.setFont(QFont('Microsoft YaHei UI',10))
    win=Window()
    win.show()
    return app.exec()


if __name__=='__main__':
    sys.exit(main())
