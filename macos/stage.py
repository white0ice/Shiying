"""准备独立 Python 3.11、FFmpeg 与下载模块，仅写入新应用包。"""
import hashlib
import shutil
import sys
from pathlib import Path
from zipfile import ZipFile

def stage(target, deps, python, ffbin):
    stdlib = 'lib/python3.11'
    runtime = target/'runtime'
    binary = runtime/'bin'
    binary.mkdir(parents=True)
    shutil.copy2(python/'bin/python3.11',binary/'python3.11')
    ignore=shutil.ignore_patterns('site-packages','__pycache__','*.pyc','*.pyo','config-3.11-*',
                                 'ensurepip','idlelib','tkinter','test','tests','.DS_Store')
    shutil.copytree(python/stdlib,runtime/stdlib,ignore=ignore)
    for config in (runtime/stdlib).glob('_sysconfigdata*.py'):
        config.write_text(config.read_text().replace(str(python),'/opt/python'))
    for name in ('ffmpeg','ffprobe'):
        tool=ffbin/name
        dest=binary/name
        # 本地静态编译的 FFmpeg 可能将编译前缀写入版本信息。只替换嵌在副本中的本机路径，保持等长。
        data=tool.read_bytes()
        prefix=str(ffbin.parent).encode()
        if prefix.startswith(b'/Users/') and prefix in data:
            data=data.replace(prefix,b'/opt/ffmpeg'.ljust(len(prefix),b'_'))
        dest.write_bytes(data)
        dest.chmod(0o755)
    vendor=target/'vendor'
    for line in Path(__file__).with_name('requirements.txt').read_text().splitlines():
        ident,digest=line.split(' --hash=sha256:')
        filename=ident.replace('==','-')+'-*.whl'
        wheel,=(deps/'mac').glob(filename)
        if hashlib.sha256(wheel.read_bytes()).hexdigest()!=digest:
            raise SystemExit(f'文件校验失败 {wheel.name}')
        with ZipFile(wheel) as z:
            z.extractall(vendor)
    with ZipFile(deps/'extractors.zip') as z:
        z.extractall(vendor)

if __name__=='__main__':
    stage(*(Path(arg).resolve() for arg in sys.argv[1:]))
