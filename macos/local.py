"""预览和另存本地视频。仅将同一目标磁盘上的临时成品交给 publish。"""
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
from engine import (VIDEO_EXTENSIONS, JobError, cancel, checked_message, make_track,
                    probe_tracks, publish, send, short_edge)


def read_job():
    try:
        job = json.loads(sys.stdin.buffer.readline(65536))
        source, folder = Path(job['source']), Path(job['folder'])
        mode, quality = job['mode'], job.get('quality', 'best')
        for path in (source, folder):
            if (path.anchor != '/' or '..' in path.parts or '\0' in str(path)
                    or path.is_symlink() or any(p.is_symlink() for p in path.parents)):
                raise ValueError
        if mode not in ('inspect', 'video', 'silent', 'audio'):
            raise ValueError
        if quality != 'best' and not re.fullmatch(r'[1-9][0-9]{0,4}', quality):
            raise ValueError
    except (KeyError, ValueError, TypeError, AttributeError):
        raise JobError('请选择本地视频原文件和有效的本地保存文件夹。') from None
    if source.suffix[1:].lower() not in VIDEO_EXTENSIONS or not source.is_file():
        raise JobError('未找到本地视频原文件，请检查文件位置和硬盘连接。')
    return source, folder, mode, quality


def reduce_video(source, output, edge, audio):
    send('status', f'正在导出 {edge}p 视频…')
    # 使用解码器自动转正后的尺寸，保持横屏、竖屏和旋转元数据的比例。
    scale = f"scale='if(lte(iw,ih),{edge},-2)':'if(lte(iw,ih),-2,{edge})'"
    sound = ['-an']
    if audio:
        sound = ['-map', '0:a:0', '-c:a', 'copy'] if audio['codec_name'] == 'aac' else [
            '-map', '0:a:0', '-c:a', 'aac', '-b:a', '192k']
    result = subprocess.run([
        'ffmpeg', '-v', 'error', '-nostdin', '-n', '-protocol_whitelist', 'file',
        '-i', str(source), '-map_metadata', '-1', '-map_chapters', '-1',
        '-map', '0:V:0', '-vf', scale, '-c:v', 'libx264', '-preset', 'veryfast',
        '-crf', '19', '-pix_fmt', 'yuv420p', *sound, '-movflags', '+faststart', str(output),
    ], capture_output=True)
    if result.returncode:
        raise JobError('画质转换失败，请检查磁盘空间或选择原画质。')


def existing(path, mode):
    if path.is_symlink() or not path.is_file():
        raise JobError('保存位置有同名项目，请选择其他文件夹。')
    return path, checked_message(path, mode, '已存在')


def run(source, folder, mode, quality):
    try:
        video, audio, duration = probe_tracks(source)
    except JobError:
        raise JobError('无法读取本地视频，请检查文件是否完整。') from None
    if not video:
        raise JobError('本地文件不包含视频画面，请选择视频原文件。')
    edge = short_edge(video)
    # 保留应用原有的作品编号后缀，避免把编号混入标题。
    stem = re.sub(r' - [A-Za-z0-9_-]{8,}$', '', source.stem)
    identifier = source.stem[len(stem):]
    if mode == 'inspect':
        sizes = [edge] + [s for s in (4320, 2160, 1440, 1080, 720, 540, 480, 360) if s < edge]
        return dict(title=' '.join(stem.split())[:80], user='', duration=duration,
                    qualities=sizes, audio=bool(audio))
    if mode == 'audio' and not audio:
        raise JobError('源视频没有音轨，请选择仅画面。')

    size = edge if quality == 'best' or mode == 'audio' else min(edge, int(quality))
    if size < edge and size % 2:
        raise JobError('请从预览中选择可用画质。')
    tag = {'video': '', 'silent': ' - 仅画面', 'audio': ' - 仅音频'}[mode]
    suffix = '.m4a' if mode == 'audio' else source.suffix
    if identifier and (size < edge or mode == 'audio'):
        stem = re.sub(r' - (?:降至)?[0-9]+p$', '', stem)
    if size < edge:
        tag, suffix = f' - 降至{size}p{tag}', '.mp4'
    name = stem + tag + identifier + suffix
    folder.mkdir(exist_ok=True)
    target = folder / name
    if target.is_symlink() or target.exists():
        return existing(target, mode)

    with TemporaryDirectory(dir=folder, prefix='.拾影-') as scratch:
        temp = Path(scratch)
        if size < edge:
            result = temp / 'video.mp4'
            reduce_video(source, result, size, audio if mode == 'video' else None)
        elif mode == 'video' or (mode == 'silent' and not audio):
            result = temp / ('video' + source.suffix)
            shutil.copyfile(source, result, follow_symlinks=False)
        else:
            result = make_track(source, mode, temp)
        if result.parent != temp or result.is_symlink():
            raise JobError('视频文件发生变化，请重新选择。')
        message = checked_message(result, mode, '已保存')
        try:
            publish(result, target)
        except FileExistsError:
            return existing(target, mode)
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
    except OSError:
        hint = '无法读写本地文件，请检查磁盘空间、文件夹权限和硬盘连接。'
    except Exception:
        hint = '本地视频处理失败，请重新选择文件。'
    else:
        if isinstance(result, dict):
            send('info', '本地已有文件', **result)
        else:
            path, message = result
            send('done', message, path=str(path))
        return 0
    send('error', hint)
    return 1


if __name__ == '__main__':
    sys.exit(main())
