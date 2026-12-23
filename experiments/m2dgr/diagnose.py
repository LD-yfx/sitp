"""Compare recorder timing to evaluator diagnostics without exporting any sensor content."""

import argparse
import json
import sqlite3
import struct
from pathlib import Path

import numpy as np
from diagnostic_msgs.msg import DiagnosticArray
from rclpy.serialization import deserialize_message


def timeline(db, topic):
    stamps = []
    for receipt, header in db.execute(
        "SELECT timestamp, substr(data,1,12) FROM messages JOIN topics ON topic_id=topics.id "
        "WHERE topics.name=? ORDER BY messages.id",
        (topic,),
    ):
        if header[:2] != b"\x00\x01":
            raise ValueError("expected little-endian CDR")
        sec, ns = struct.unpack_from("<iI", header, 4)
        stamps.append((receipt, sec * 10**9 + ns))
    a = np.array(stamps, dtype=np.int64)
    if np.any(np.diff(a, axis=0) <= 0):
        raise ValueError("non-increasing sensor times")
    return a.T


def percentiles(v):
    return np.percentile(v, [50, 95]).tolist() if len(v) else None


def compare(path):
    (bag,) = (path / "bag").glob("*.db3")
    db = sqlite3.connect(bag.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        ir, im = timeline(db, "/camera/image_raw")
        lr, lidar = timeline(db, "/livox/lidar")
        diag = []
        publish = []
        for (b,) in db.execute(
            "SELECT data FROM messages JOIN topics ON topic_id=topics.id "
            "WHERE topics.name='/localization_quality/diagnostics' ORDER BY messages.id"
        ):
            m = deserialize_message(b, DiagnosticArray)
            (s,) = [v for v in m.status if v.name == "localization_quality/fusion"]
            diag.append({x.key: x.value for x in s.values})
            publish.append(m.header.stamp.sec * 10**9 + m.header.stamp.nanosec)
    finally:
        db.close()

    def values(key):
        return np.array([float(row[key]) for row in diag])

    if not np.all(np.diff(values("outputs")) == 1):
        raise ValueError("diagnostics do not cover the full scan timeline")
    latency = values("end_to_end_latency_ms")
    # The diagnostic header is publish time. Use the reported latency to recover
    # the scan time, allowing only a small delay inside publish() and clipped edges.
    target = np.array(publish) - np.rint(latency * 1e6).astype(np.int64)
    ix = np.searchsorted(lidar, target).clip(1, len(lidar) - 1)
    ix -= abs(lidar[ix - 1] - target) <= abs(lidar[ix] - target)
    stamp_error = abs(target - lidar[ix]) * 1e-6
    matched = stamp_error <= 5
    interior = (target >= lidar[0]) & (target <= lidar[-1])
    if (
        not matched.any()
        or np.any(interior & ~matched)
        or np.min(np.diff(lidar)) <= 10000000
        or not np.all(np.diff(ix[matched]) == 1)
    ):
        raise ValueError("diagnostics cannot be assigned to scans unambiguously")
    elapsed = (publish[-1] - publish[0]) * 1e-9
    # Only earlier images that the recorder had received by the scan receipt time.
    j = (
        np.minimum(np.searchsorted(ir, lr, side="right"), np.searchsorted(im, lidar, side="right"))
        - 1
    )
    recent = (j >= 0) & (lidar - im[j] <= 250000000)
    lag = values("image_delta_sec") * 1000
    invalid = np.array([r["fault_state"] == "visual_invalid" for r in diag])
    if not np.all(np.diff(values("image_timeouts")) == invalid[1:]):
        raise ValueError("invalid state and timeout counts disagree")
    changes = {
        k: int(values(k)[-1] - values(k)[0])
        for k in ("image_received", "image_queue_drops", "image_matched", "image_timeouts")
    }
    return dict(
        n=len(diag),
        common_scans=int(matched.sum()),
        first_diag_index=int(np.flatnonzero(matched)[0]),
        first_cloud_index=int(ix[matched][0]),
        max_assignment_residual_ms=float(stamp_error[matched].max()),
        common_online_invalid=int(invalid[matched].sum()),
        common_recorder_pairs=int(recent[ix[matched]].sum()),
        recorder_image_receipt_minus_header_ms_p50_p95=percentiles((ir - im) * 1e-6),
        recorder_cloud_receipt_minus_header_ms_p50_p95=percentiles((lr - lidar) * 1e-6),
        recorder_past_image_available=int(recent.sum()),
        online_invalid=int(invalid.sum()),
        online_invalid_with_recorder_match=int((invalid[matched] & recent[ix[matched]]).sum()),
        invalid_age_above_250ms=int((invalid & (lag > 250)).sum()),
        invalid_age_missing=int((invalid & ~np.isfinite(lag)).sum()),
        invalid_candidate_age_ms_p50_p95=percentiles(lag[invalid & np.isfinite(lag)]),
        online_latency_ms_p50_p95=percentiles(latency),
        between_first_and_last_diagnostic=dict(
            elapsed_s=elapsed,
            increments=changes,
            processed_image_hz=changes["image_received"] / elapsed,
            recorder_image_hz=int(((ir > publish[0]) & (ir <= publish[-1])).sum()) / elapsed,
        ),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    result = compare(args.run)
    args.out.mkdir(exist_ok=True, parents=True)
    (args.out / "timing.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(result)
