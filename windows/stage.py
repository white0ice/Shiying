"""在空目录组装 64 位 Windows 应用及精确的卸载清单。"""
from pathlib import Path
import hashlib
import shutil
import sys
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
MODULES = ('Core','Gui','Widgets','Network','Svg','Multimedia','MultimediaWidgets')
PLUGINS = ('imageformats','iconengines','multimedia','networkinformation','styles','tls')


def selected(name):
    if not name.startswith('PySide6/'):
        return True
    short = name[8:]
    if short.startswith('plugins/imageformats/'):
        return short.split('/')[-1] in ('qjpeg.dll','qwebp.dll','qsvg.dll','qico.dll','qgif.dll')
    if short.startswith('plugins/'):
        return short.split('/')[1] in PLUGINS or short in ('plugins/platforms/qwindows.dll','plugins/platforms/qoffscreen.dll')
    return (short.endswith('.py') or short.startswith('support/') or
            short in {f'Qt{x}.pyd' for x in MODULES} or short in {f'Qt6{x}.dll' for x in MODULES} or
            short.startswith(('pyside6.abi3.dll','avcodec-','avutil-','avformat-','swscale-','swresample-',
                              'msvcp140','vcruntime140','concrt140')))


def verify(path, sha):
    with path.open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!=sha:
            sys.exit(f'校验未通过 {path.name}')
    return path


def stage(deps, launcher, root):
    python = verify(deps/'python313.zip','97dae5274cc54867065e8d5a3226e48c35017ed332a0fdb0e27d5b5821961297')
    ffmpeg = verify(deps/'ffmpeg-9.1.zip','b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd')
    wheels = []
    for line in (HERE/'wheels.txt').read_text().splitlines():
        name, sha = line.split(' --hash=sha256:')
        filename = name.replace('==','-')+'-*.whl'
        wheel, = [p for d in (deps, deps/'wheels') for p in d.glob(filename) if 'macos' not in p.name]
        wheels.append(verify(wheel,sha))
    root.mkdir(parents=True)
    shutil.copyfile(launcher,root/'Shiying.exe')
    for f in ('app.py','system_io.py','engine.py','local.py','app.ico','logo.png'):
        shutil.copyfile(HERE/f,root/f)
    shared = HERE.parent/'shared'
    shutil.copyfile(shared/'posts.py',root/'posts.py')
    for src in (shared/'Icons', HERE/'licenses'):
        shutil.copytree(src,root/src.name,ignore=shutil.ignore_patterns('.*'))
    with ZipFile(python) as z:
        z.extractall(root)
    (root/'python313._pth').write_bytes(b'python313.zip\r\n.\r\nvendor\r\n')
    with ZipFile(ffmpeg) as z:
        for f in ('bin/ffmpeg.exe','bin/ffprobe.exe','LICENSE','README.txt'):
            target=root/Path(f).name if f.startswith('bin/') else root/'licenses'/('FFmpeg-'+f)
            with z.open('ffmpeg-9.1-essentials_build/'+f) as src, target.open('xb') as out:
                shutil.copyfileobj(src,out)
    for wheel in [deps/'extractors.zip',*wheels]:
        with ZipFile(wheel) as z:
            for name in z.namelist():
                if selected(name) and not name.endswith('/') and not '.data/scripts/' in name:
                    z.extract(name,root/'vendor')
    for dll in (root/'vendor/PySide6').glob('msvcp*.dll'):
        shutil.move(dll,root/dll.name)
    with (root.parent/(root.name+'.nsh')).open('x',encoding='utf8') as out:
        for f in sorted(root.rglob('*'), reverse=True):
            name=str(f.relative_to(root)).replace('/','\\').replace('$','$$')
            command='RMDir' if f.is_dir() else 'Delete'
            print(f'{command} "$INSTDIR\\{name}"',file=out)
    print('已组装',root)


if __name__=='__main__':
    stage(*(Path(x).resolve() for x in sys.argv[1:]))
