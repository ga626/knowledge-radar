"""同进程解码：有界音频块与带真实PTS的候选帧，不调用FFmpeg进程。"""
import base64
from io import BytesIO
from pathlib import Path
from runtime.execution_context import check_execution


def audio_chunks(source, *, seconds=30, rate=16000):
    import av
    import numpy as np
    target = int(seconds * rate)
    if target <= 0:
        raise ValueError("invalid_audio_chunk_size")
    pending = np.empty(0, dtype='float32')
    cursor = 0
    with av.open(str(source)) as container:
        if not container.streams.audio:
            raise ValueError('media_has_no_audio')
        resampler = av.AudioResampler(format='fltp', layout='mono', rate=rate)
        def emit(frame):
            nonlocal pending
            pending = np.concatenate((pending, frame.to_ndarray().reshape(-1)))
        for frame in container.decode(audio=0):
            check_execution()
            for converted in resampler.resample(frame):
                emit(converted)
            while len(pending) >= target:
                yield cursor / rate, pending[:target].copy(), rate
                cursor += target
                pending = pending[target:]
        for converted in resampler.resample(None):
            emit(converted)
        if len(pending):
            yield cursor / rate, pending, rate


def sample_frames(source, *, max_frames=8, frame_times_s=None, image_max_side=640, sampling='scene'):
    import av
    from PIL import ImageStat, ImageChops
    if not Path(source).is_file():
        raise FileNotFoundError(source)
    if frame_times_s and len(frame_times_s) > 32:
        targets = sorted(frame_times_s)
        frames = []
        for i in range(0,len(targets),32):
            check_execution()
            frames.extend(sample_frames(source,max_frames=32,frame_times_s=targets[i:i+32],
                                        image_max_side=image_max_side,sampling=sampling))
        return frames
    limit = len(frame_times_s) if frame_times_s else max(1, min(32, int(max_frames)))
    import math
    if type(image_max_side) is not int or not 640 <= image_max_side <= 1920:
        raise ValueError('invalid_frame_resolution')
    if frame_times_s is not None and (not frame_times_s or len(frame_times_s) > limit or
            any(not isinstance(x,(int,float)) or not math.isfinite(x) or x < 0 for x in frame_times_s)):
        raise ValueError('invalid_frame_workset')
    accepted, previous = [], None
    with av.open(str(source)) as container:
        if not container.streams.video:
            raise ValueError('media_has_no_video')
        stream = container.streams.video[0]
        duration = float(stream.duration * stream.time_base) if stream.duration else float(container.duration or 0) / av.time_base
        # 只解码有界候选点；保留静态课件第一帧，黑底代码不能按平均亮度删除。
        candidates = min(96, limit * 4)
        if frame_times_s is not None and duration and any(x >= duration for x in frame_times_s):
            raise ValueError('frame_time_outside_duration')
        targets = sorted(set(frame_times_s)) if frame_times_s is not None else [duration * i / candidates for i in range(candidates)] if duration else [0]
        for target in targets:
            check_execution()
            container.seek(int(target / stream.time_base), stream=stream, backward=True)
            frame = None
            for index, candidate in enumerate(container.decode(stream)):
                check_execution()
                if candidate.pts is not None and float(candidate.pts * candidate.time_base) >= target:
                    frame = candidate
                    break
                if index >= 240:
                    break
            if frame is None or frame.pts is None:
                continue
            image = frame.to_image().convert('RGB')
            image.thumbnail((image_max_side, image_max_side))
            thumb = image.convert('L').resize((96, 64))
            peak = max(high for _, high in image.getextrema())
            if frame_times_s is None and (peak <= 8 or (peak < 45 and ImageStat.Stat(thumb).stddev[0] < 2)):  # 仅近全黑，含亮字/图形的暗画面保留。
                continue
            change = ImageStat.Stat(ImageChops.difference(thumb, previous)).mean[0] if previous is not None else 256
            if frame_times_s is None and change < 1:
                continue
            previous = thumb
            buffer = BytesIO()
            image.save(buffer, format='JPEG', quality=85)
            accepted.append({'change':change, 'pts_s': float(frame.pts * frame.time_base), 'image_base64': base64.b64encode(buffer.getvalue()).decode()})
        if len(accepted) > limit and sampling == 'scene' and duration:
            # 每段选变化最大的点；没有变化的段不挤占其它段的预算。
            windows = {}
            for row in accepted:
                key = min(limit-1, int(row['pts_s'] * limit / duration))
                if key not in windows or row['change'] > windows[key]['change']:
                    windows[key] = row
            chosen = list(windows.values())
            if len(chosen) < limit:
                rest = [row for row in accepted if row not in chosen]
                chosen.extend(sorted(rest, key=lambda r: -r['change'])[:limit-len(chosen)])
            accepted = sorted(chosen, key=lambda r: r['pts_s'])
        elif len(accepted) > limit:
            accepted = [accepted[round(i * (len(accepted) - 1) / max(1, limit - 1))] for i in range(limit)]
    for row in accepted:
        row.pop('change')
    return accepted
