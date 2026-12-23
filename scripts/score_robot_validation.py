#!/usr/bin/python3
"""Offline only. Compare map-frame Odometry with an independent reference in a ROS 2 SQLite bag."""
import argparse
import json
import math
from pathlib import Path
import sqlite3
import numpy as np


ESTIMATE = '/localization/estimated_odom'
REFERENCE = '/reference/odom'


def read_tracks(bag):
    from nav_msgs.msg import Odometry
    from rclpy.serialization import deserialize_message
    tracks = {ESTIMATE: [], REFERENCE: []}
    children = set()
    files = sorted(bag.glob('*.db3')) if bag.is_dir() else [bag]
    if not files:
        raise ValueError('expected uncompressed SQLite .db3 recording')
    for path in files:
        db = sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True)
        try:
            query = """SELECT topics.name,topics.type,messages.data FROM messages
                       JOIN topics ON topics.id=messages.topic_id
                       WHERE topics.name IN (?,?) ORDER BY messages.timestamp"""
            for name, kind, data in db.execute(query, (ESTIMATE, REFERENCE)):
                if kind != 'nav_msgs/msg/Odometry':
                    raise ValueError('expected nav_msgs/msg/Odometry on '+name)
                msg = deserialize_message(data, Odometry)
                if msg.header.frame_id != 'map' or not msg.child_frame_id:
                    raise ValueError('both tracks must use map and the same robot reference point')
                children.add(msg.child_frame_id)
                stamp, p = msg.header.stamp, msg.pose.pose.position
                tracks[name].append((stamp.sec+stamp.nanosec*1e-9, p.x, p.y))
        finally:
            db.close()
    if len(children) != 1:
        raise ValueError('missing or inconsistent robot frames')
    return tracks[ESTIMATE], tracks[REFERENCE]


def measure(estimated, reference, start, end):
    if not (math.isfinite(start) and math.isfinite(end) and 0 < start < end):
        raise ValueError('use the start and end ROS timestamps of one trial')
    est, ref = [np.array(sorted(track), dtype=float) for track in (estimated, reference)]
    for track in (est, ref):
        if len(track) < 2 or not np.isfinite(track).all() or (np.diff(track[:, 0]) <= 0).any():
            raise ValueError('missing, nonfinite or duplicate source samples')
    # A common 20 Hz time grid gives stationary and moving seconds the same weight.
    t = start+np.arange(math.ceil((end-start)*20))/20.
    valid = np.ones(len(t), bool)
    xy = []
    for track in (est, ref):
        stamps = track[:, 0]
        i = np.searchsorted(stamps, t).clip(1, len(stamps)-1)
        valid &= (t >= stamps[0]) & (t <= stamps[-1]) & (stamps[i]-stamps[i-1] <= .150001)
        xy.append(np.column_stack([np.interp(t, stamps, axis) for axis in track[:, 1:].T]))
    out = dict(duration_s=end-start, coverage=float(valid.mean()), valid_samples=int(valid.sum()),
               rmse_m=None, p95_m=None)
    if out['coverage'] >= .95:
        err = np.linalg.norm(xy[0][valid]-xy[1][valid], axis=1)
        out.update(rmse_m=float(np.sqrt(np.mean(err**2))), p95_m=float(np.percentile(err, 95)))
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('bag', type=Path)
    p.add_argument('--start', type=float, required=True)
    p.add_argument('--end', type=float, required=True)
    a = p.parse_args()
    metrics = measure(*read_tracks(a.bag), a.start, a.end)
    print(json.dumps(metrics, allow_nan=False, indent=2))
    if metrics['rmse_m'] is None:
        raise SystemExit('insufficient coverage, exclude from localization error comparison')


if __name__ == '__main__':
    main()
