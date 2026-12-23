"""Convert selected official ROS1 messages to a sensor-only ROS2 bag, run lidar odometry."""

import argparse
import csv
import json
import struct
import time
from pathlib import Path
import numpy as np
import rosbag2_py as rb
from rosbags.typesys import get_typestore, Stores
from rclpy.serialization import deserialize_message
from sensor_msgs.msg import PointCloud2
from kiss_icp.kiss_icp import KISSConfig, KissICP
from extract import index, dest, RGB, LIDAR
from fetch import NAMES

TYPES = ["sensor_msgs/msg/CompressedImage", "sensor_msgs/msg/PointCloud2"]
TOPICS = [RGB, LIDAR]


def records(path):
    with path.open("rb") as f:
        while h := f.read(5):
            typ, n = struct.unpack("<BI", h)
            raw = f.read(n)
            if len(raw) != n or typ not in (0, 1):
                raise ValueError(path)
            yield typ, raw


def xyz_time(m):
    fields = {f.name: (f.offset, f.datatype) for f in m.fields}
    if (
        m.is_bigendian
        or m.height != 1
        or any(fields[n] != (off, 7) for n, off in zip(("x", "y", "z", "time"), (0, 4, 8, 18)))
    ):
        raise ValueError(fields)
    xyz = np.ndarray((m.width, 3), "<f4", m.data, strides=(m.point_step, 4))
    tm = np.ndarray((m.width,), "<f4", m.data, offset=18, strides=(m.point_step,))
    valid = np.isfinite(tm) & np.isfinite(xyz).all(1)
    tm = tm[valid].astype(float)
    if len(tm) < 500 or np.ptp(tm) <= 0:
        raise ValueError("invalid scan")
    return xyz[valid].astype(float), (tm - tm.min()) / np.ptp(tm)


def convert(base, seq, out, seconds, wait):
    out.mkdir(exist_ok=True, parents=True)
    jobs = index(base, seq, None)
    if seconds:
        jobs = [j for j in jobs if j[-1] < seconds]
    missing = [j[1] for j in jobs if not dest(base, j).exists()]
    if missing and not wait:
        raise RuntimeError(f"{seq} still missing {len(missing)} chunks, first {missing[:5]}")
    store = get_typestore(Stores.ROS2_HUMBLE)
    config = KISSConfig(
        data={"min_range": 0.5, "max_range": 30.0, "deskew": True},
        mapping={"voxel_size": 0.20},
        registration={"max_num_threads": 1},
    )
    estimator = KissICP(config)
    writer = rb.SequentialWriter()
    writer.open(
        rb.StorageOptions(uri=str(out / "bag"), storage_id="sqlite3"),
        rb.ConverterOptions("cdr", "cdr"),
    )
    for i in range(2):
        writer.create_topic(
            rb.TopicMetadata(name=TOPICS[i], type=TYPES[i], serialization_format="cdr")
        )
    stamps = [[], []]
    samples = []
    for i, job in enumerate(jobs):
        if wait:
            deadline = time.monotonic() + 1800
            while not dest(base, job).exists():
                if time.monotonic() > deadline:
                    raise TimeoutError(dest(base, job))
                time.sleep(2)
        if i % 250 == 0:
            print(seq, i, len(jobs), flush=True)
        expected = {job[5][k]: v for k, v in job[4].items()}
        for typ, raw in records(dest(base, job)):
            expected[TOPICS[typ]] -= 1
            _, sec, ns = struct.unpack_from("<III", raw)
            stamp = sec * 10**9 + ns
            cdr = bytes(store.ros1_to_cdr(raw, TYPES[typ]))
            writer.write(TOPICS[typ], cdr, stamp)
            stamps[typ].append(stamp)
            if typ == 1:
                m = deserialize_message(cdr, PointCloud2)
                assert stamp == m.header.stamp.sec * 10**9 + m.header.stamp.nanosec
                xyz, t = xyz_time(m)
                if samples and stamp <= samples[-1][0]:
                    raise ValueError("out-of-order cloud")
                estimator.register_frame(xyz, t)
                samples.append([stamp, *estimator.last_pose[:3].ravel()])
        if any(expected.values()):
            raise ValueError(job[:2])
    del writer
    with (out / "odometry.csv").open("w") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["stamp_ns"] + [f"t{i}{j}" for i in range(3) for j in range(4)])
        w.writerows(samples)
    meta = dict(
        sequence=seq,
        limit_s=seconds,
        config=config.model_dump(),
        topics={
            topic: dict(
                count=len(ts),
                first_ns=min(ts),
                last_ns=max(ts),
                nonincreasing=int(sum(np.diff(ts) <= 0)),
                max_gap_ms=float(np.max(np.diff(ts)) / 1e6),
            )
            for topic, ts in zip(TOPICS, stamps)
        },
    )
    (out / "conversion.json").write_text(json.dumps(meta, indent=2))
    print(meta, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("base", type=Path)
    p.add_argument("sequence", choices=NAMES)
    p.add_argument("out", type=Path)
    p.add_argument("--seconds", type=float)
    p.add_argument("--wait", action="store_true")
    args = p.parse_args()
    convert(args.base, args.sequence, args.out, args.seconds, args.wait)
