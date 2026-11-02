#!/usr/bin/python3
"""Render recorded Gazebo camera, robot motion, plans and actual quality samples.

This is an offline replay, not another navigation run. Truth is labelled as an
evaluation trace. Only records available by each source timestamp are displayed.
"""
import argparse
from bisect import bisect_right
import csv
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

import cv2
import numpy as np
from recorded_interval import episode_interval


def jsonl(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.exists() else []


def camera_frames(bag):
    from rclpy.serialization import deserialize_message
    from sensor_msgs.msg import Image
    import rosbag2_py
    frames, times, last = [], [], -1.e30
    with tempfile.TemporaryDirectory(prefix='sitp_camera_replay_') as tmp:
        copy = Path(tmp)/'bag'; shutil.copytree(bag, copy)
        reader = rosbag2_py.SequentialCompressionReader()
        reader.open(rosbag2_py.StorageOptions(uri=str(copy), storage_id='sqlite3'),
                    rosbag2_py.ConverterOptions('', ''))
        reader.set_filter(rosbag2_py.StorageFilter(topics=['/camera/image_raw']))
        while reader.has_next():
            _, data, _ = reader.read_next(); msg = deserialize_message(data, Image)
            t = msg.header.stamp.sec+msg.header.stamp.nanosec*1.e-9
            if t-last < .45:
                continue
            channels = 1 if msg.encoding in ('mono8', '8UC1') else 3
            pixels = np.frombuffer(msg.data, np.uint8).reshape(msg.height, msg.step)[:, :msg.width*channels]
            image = pixels.reshape(msg.height, msg.width, channels)
            if channels == 1:image = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
            elif msg.encoding == 'rgb8':image = cv2.cvtColor(image, cv2.COLOR_RGB2BGR)
            frames.append(image.copy()); times.append(t); last = t
        del reader
    return times, frames


def render(trial, output):
    trial = Path(trial).resolve(); output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    manifest = json.loads((trial/'manifest.json').read_text()); result = json.loads((trial/'result.json').read_text())
    meta = manifest['metadata']; x0, x1, y0, y1 = meta['bounds']
    truth, estimates = jsonl(trial/'truth.jsonl'), jsonl(trial/'estimates.jsonl')
    plans, stats, events = (jsonl(trial/n) for n in ('plans.jsonl', 'quality_stats.jsonl', 'dynamic_events.jsonl'))
    commands = jsonl(trial/'commands.jsonl')
    with (trial/'module_one.csv').open(newline='') as stream:
        quality = [dict(r, t=float(r['timestamp'])) for r in csv.DictReader(stream)]
    for rows in (truth, estimates, plans, stats, events, commands, quality):
        rows.sort(key=lambda r: max(r.get('t', r.get('now', 0)), r.get('received_ros', 0)))
    gt_times = [r['t'] for r in truth]; est_times = [r['t'] for r in estimates]
    ctimes, cameras = camera_frames(trial/'bag')
    start,end,bounds_source=episode_interval(result,trial)
    scale = min(850/(x1-x0), 575/(y1-y0)); left, top = 35., 100.

    def point(x, y):
        return int(left+(x-x0)*scale), int(top+(y1-y)*scale)

    def rectangle(canvas, r, color):
        cv2.rectangle(canvas, point(r[0], r[3]), point(r[1], r[2]), color, -1)

    def available(rows, t):
        chosen = [r for r in rows if max(r.get('t', r.get('now', 0)), r.get('received_ros', 0)) <= t]
        return chosen[-1] if chosen else None

    def text(canvas, value, x, y, color=(35, 35, 35), size=.52):
        cv2.putText(canvas, str(value), (x, y), cv2.FONT_HERSHEY_SIMPLEX, size, color, 1, cv2.LINE_AA)

    writer = cv2.VideoWriter(str(output/'replay.mp4'), cv2.VideoWriter_fourcc(*'avc1'), 15, (1280, 720))
    if not writer.isOpened():
        raise RuntimeError('H264 encoder unavailable')
    for frame_index, t in enumerate(np.arange(start, end, .2)):
        canvas = np.full((720, 1280, 3), 248, np.uint8)
        text(canvas, 'RECORDED GAZEBO / AMCL NAVIGATION - source-time replay (3x)', 28, 28, size=.7)
        enabled = result.get('navigation_parameters', {}).get('quality_layer_enabled')
        text(canvas, f"{manifest['map_id']}  {manifest['condition']}  {manifest['method']}  fusion={result.get('fusion')}  quality_layer={enabled}", 28, 58)
        cv2.rectangle(canvas, point(x0, y1), point(x1, y0), (225, 225, 225), -1)
        grid = available(stats, t)
        if grid:
            resolution = grid['resolution']; ox, oy = grid['origin'][:2]
            for index, q in zip(grid['indices'], grid['mean']):
                x, y = index % grid['width'], index//grid['width']
                rectangle(canvas, [ox+x*resolution, ox+(x+1)*resolution, oy+y*resolution, oy+(y+1)*resolution],
                          (70, int(80+160*q), int(235-160*q)))
        for rect in meta['rectangles']:rectangle(canvas, rect, (65, 65, 65))
        event = available(events, t)
        if event:
            for rect in event.get('active_rectangles', []):rectangle(canvas, rect, (45, 45, 200))
        plan = available(plans, t)
        if plan and len(plan['points']) > 1:
            cv2.polylines(canvas, [np.array([point(*p) for p in plan['points']], np.int32)], False, (160, 140, 180), 1)
        for rows, timestamps, color in ((truth, gt_times, (190, 95, 35)), (estimates, est_times, (35, 125, 235))):
            chosen = rows[:bisect_right(timestamps, t)]
            if len(chosen) > 1:
                cv2.polylines(canvas, [np.array([point(r['x'], r['y']) for r in chosen], np.int32)], False, color, 2)
                r = chosen[-1]; center = point(r['x'], r['y']); cv2.circle(canvas, center, max(3, int(.28*scale)), color, 2)
                tip = point(r['x']+.45*np.cos(r['yaw']), r['y']+.45*np.sin(r['yaw']))
                cv2.line(canvas, center, tip, color, 2)
        image_index = bisect_right(ctimes, t)-1
        if image_index >= 0:
            image = cv2.resize(cameras[image_index], (320, 240)); canvas[105:345, 930:1250] = image
        text(canvas, 'Actual processed Gazebo camera', 930, 93)
        text(canvas, f'Source t={t:.2f}s / mission {t-start:.1f}s', 930, 380)
        q = available(quality, t)
        if q:
            for line, field in enumerate(('q_visual', 'q_laser', 'q_fused')):
                value = float(q[field]); text(canvas, f'{field}: {value:.3f}', 930, 414+line*34)
                cv2.rectangle(canvas, (1085, 400+line*34), (1085+int(155*value), 414+line*34), (80, 160, 70), -1)
            text(canvas, q.get('strategy', ''), 930, 525)
        cmd = available(commands, t)
        if cmd:text(canvas, f"cmd v={cmd['vx']:.2f}m/s  w={cmd['wz']:.2f}rad/s", 930, 559)
        if event:text(canvas, f"{event['scenario']}: active={event['activated'] and not event['released']}", 930, 594, size=.42)
        text(canvas, 'Blue: truth (evaluation only)', 30, 685, (190, 95, 35))
        text(canvas, 'Orange: independent AMCL estimate', 340, 685, (35, 125, 235))
        text(canvas, 'Colored cells: actual module-one quality; gray: unobserved', 30, 707, size=.45)
        writer.write(canvas)
        if frame_index == 0 or abs(t-(start+12)) < .11:cv2.imwrite(str(output/('first_frame.png' if frame_index == 0 else 'event_frame.png')), canvas)
    writer.release()
    (output/'render_manifest.json').write_text(json.dumps(dict(trial=str(trial), source_interval=[start, end],
        scope='offline replay of actual independent simulation records; not an additional experiment',
        source_step_seconds=.2, fps=15, playback_source_speed=3.,
        result_sha256=hashlib.sha256((trial/'result.json').read_bytes()).hexdigest(),
        camera_source='/camera/image_raw from raw rosbag, exact source stamps',
        future_records_hidden=True), indent=2)+'\n')
    return output/'replay.mp4'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--trial', required=True); parser.add_argument('--output', required=True)
    args = parser.parse_args(); print(render(args.trial, args.output))
