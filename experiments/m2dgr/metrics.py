"""Held-out position and displacement errors from timestamped quality and odometry."""

import csv
import hashlib
import sqlite3
import json
from collections import Counter
from pathlib import Path
import numpy as np
from scipy.optimize import least_squares
from scipy.stats import rankdata

CHANNELS = ("q_laser", "q_visual", "q_fused")


def read_csv(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def column(rows, k):
    return np.array([float(r[k]) for r in rows])


def quality_summary(rows):
    valid = (column(rows, "laser_valid") == 1) & (column(rows, "visual_valid") == 1)
    keys = (*CHANNELS, "visual_brightness", "visual_age_sec")
    return dict(
        n=len(rows),
        valid=int(valid.sum()),
        states=dict(Counter(r["fusion_state"] for r in rows)),
        strategies=dict(Counter(r["strategy"] for r in rows)),
        predicted_scene=dict(Counter(r["scene"] for r in rows)),
        percentiles_05_50_95={
            k: np.percentile(column(rows, k)[valid], [5, 50, 95]).tolist() for k in keys
        },
    )


def reference(t, truth, gap):
    """Use recorded horizontal positions only, never extrapolate or bridge long gaps."""
    ts = truth[:, 0]
    if not np.all(np.diff(ts) > 0):
        raise ValueError("GT order")
    j = np.searchsorted(ts, t).clip(1, len(ts) - 1)
    ok = (
        (t >= ts[0])
        & (t <= ts[-1])
        & ((ts[j] - ts[j - 1] <= gap + 1e-6) | (ts[j] == t) | (ts[j - 1] == t))
    )
    xy = np.column_stack([np.interp(t, ts, a) for a in truth[:, 1:3].T])
    xy[~ok] = np.nan
    return xy


def rotation(angle):
    c, s = np.cos(angle), np.sin(angle)
    return np.array([[c, -s], [s, c]])


def align(poses, gt, fit, lever=None):
    """Fit yaw, XY translation and optionally a body-fixed marker offset on fit rows."""
    p = poses[:, :2, 3]
    R = poses[:, :2, :3]
    learn = lever is None

    def target(x):
        arm = np.r_[x[3:5], 0] if learn else lever
        return p + R @ arm

    def predict(x):
        return target(x) @ rotation(x[0]).T + x[1:3]

    q = target(np.zeros(5))[fit]
    ref = gt[fit]
    if len(q) < 12 or np.linalg.norm(np.ptp(q, axis=0)) < 0.2:
        raise ValueError("insufficient alignment motion")
    a = q - q.mean(0)
    b = ref - ref.mean(0)
    theta = np.arctan2((a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]).sum(), (a * b).sum())
    x0 = np.r_[theta, ref.mean(0) - q.mean(0) @ rotation(theta).T]
    if learn:
        x0 = np.r_[x0, 0, 0]
    limits = np.r_[np.full(3, np.inf), [0.5, 0.5] if learn else []]
    r = least_squares(
        lambda x: (predict(x)[fit] - ref).ravel(),
        x0,
        bounds=(-limits, limits),
        loss="soft_l1",
        f_scale=0.05,
    )
    if not r.success or np.linalg.matrix_rank(r.jac) < len(x0):
        raise ValueError("alignment degenerate")
    return predict(r.x), dict(
        yaw_rad=float(r.x[0]),
        translation_xy_m=r.x[1:3].tolist(),
        lever_m=np.r_[r.x[3:], 0].tolist() if learn else list(lever),
        condition=float(np.linalg.cond(r.jac)),
    )


def nearest(t, query):
    j = np.searchsorted(t, query).clip(1, len(t) - 1)
    j -= np.abs(t[j - 1] - query) <= np.abs(t[j] - query)
    return j, np.abs(t[j] - query) <= 0.060001


def future(t, xy, gt, h):
    j, ok = nearest(t, t + h)
    residual = xy - gt
    displacement = np.linalg.norm(residual[j] - residual, axis=1)
    absolute = np.linalg.norm(residual[j], axis=1)
    absolute[~ok] = np.nan
    displacement[~ok] = np.nan
    return absolute, displacement


def rho(x, y, controls=None):
    a, b = rankdata(x), rankdata(y)
    if controls is not None:
        z = np.column_stack([np.ones(len(x))] + [rankdata(c) for c in controls.T])
        a -= z @ np.linalg.lstsq(z, a, rcond=None)[0]
        b -= z @ np.linalg.lstsq(z, b, rcond=None)[0]
    if np.std(a) < 1e-10 or np.std(b) < 1e-10:
        return np.nan
    return float(np.corrcoef(a, b)[0, 1])


def block_ci(t, q, d, draws=1000):
    # Resample time windows on the original axis so dropped frames cannot join distant intervals.
    if np.ptp(t) < 10:
        return None
    rng = np.random.default_rng(20261223)
    vals = []
    ends = np.searchsorted(t, t + 5.0)
    nstart = np.searchsorted(t, t[-1] - 5.0, side="right")
    for _ in range(draws):
        idx = []
        while len(idx) < len(t):
            start = rng.integers(nstart)
            idx.extend(range(start, ends[start]))
        ix = np.array(idx[: len(t)])
        vals.append(rho(q[ix], d[ix]))
    return np.nanpercentile(vals, [2.5, 97.5]).tolist()


def rmse(x):
    return float(np.sqrt(np.mean(x**2)))


def measure(t, xy, gt, score, valid, test, controls, bootstrap=True):
    e = np.linalg.norm(xy - gt, axis=1)
    ok = valid & test & np.isfinite(e) & np.isfinite(score).all(axis=1)
    if ok.sum() < 10:
        raise ValueError("too few test poses")
    q = score[:, 2]
    low, high = np.quantile(q[ok], [1 / 3, 2 / 3])
    groups = {}
    for label, mask in [("low", ok & (q <= low)), ("high", ok & (q >= high))]:
        groups[label] = dict(n=int(mask.sum()), rmse_m=rmse(e[mask]))
    report = dict(
        n=int(ok.sum()),
        rmse_m=rmse(e[ok]),
        p95_m=float(np.percentile(e[ok], 95)),
        tertile_limits=[float(low), float(high)],
        tertiles=groups,
        targets={},
    )
    errors = {"current": e}
    for h in [1, 2, 3]:
        errors[f"absolute_{h}s"], errors[f"displacement_{h}s"] = future(t, xy, gt, h)
    for key, err in errors.items():
        keep = ok & np.isfinite(err)
        if keep.sum() < 10:
            continue
        stats = dict(
            n=int(keep.sum()),
            rmse_m=rmse(err[keep]),
            rho={k: rho(score[keep, j], err[keep]) for j, k in enumerate(CHANNELS)},
        )
        if key == "displacement_2s":
            keep_c = keep & np.isfinite(controls).all(axis=1)
            stats["partial_rho"] = rho(q[keep_c], err[keep_c], controls[keep_c])
            if bootstrap:
                stats["rho_fused_block_ci"] = block_ci(t[keep], q[keep], err[keep])
        report["targets"][key] = stats
    return report, errors


def check_pairing(folder, rows):
    """Cross-check actual paired ages against bag timestamps independent of evaluator."""
    meta = json.loads((folder / "conversion.json").read_text())
    (db,) = (folder / "bag").glob("*.db3")
    con = sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)

    def times(topic):
        ts = np.array(
            [
                r[0]
                for r in con.execute(
                    "SELECT timestamp FROM messages JOIN topics ON messages.topic_id=topics.id "
                    "WHERE topics.name=? ORDER BY timestamp",
                    (topic,),
                )
            ],
            dtype=np.int64,
        )
        info = meta["topics"][topic]
        if (len(ts), int(ts[0]), int(ts[-1])) != (info["count"], info["first_ns"], info["last_ns"]):
            raise ValueError("topic metadata mismatch: " + topic)
        return ts

    try:
        cloud = times("/velodyne_points")
        image = times("/camera/color/image_raw/compressed")
    finally:
        con.close()
    if len(cloud) != len(rows) or np.max(abs(cloud * 1e-9 - column(rows, "timestamp"))) > 2e-6:
        raise ValueError("bag time mismatch")
    j = np.searchsorted(image, cloud, side="right") - 1
    age = (cloud - image[j]) * 1e-9
    ok = (j >= 0) & (age <= 0.25)
    observed = column(rows, "visual_age_sec")
    if not np.allclose(age[ok], observed[ok], atol=2e-6, rtol=0) or np.any(
        column(rows, "visual_valid")[~ok]
    ):
        raise ValueError("inconsistent causal pairing")
    meta["checked_pairs"] = int(ok.sum())
    return meta


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def analyze(base, seq, out, bootstrap=True):
    folder = base / "processed" / seq
    rows = read_csv(folder / "quality.csv")
    odom = np.loadtxt(folder / "odometry.csv", delimiter=",", skiprows=1)
    t = odom[:, 0] * 1e-9
    if (
        len(t) != len(rows)
        or not np.all(np.diff(t) > 0)
        or np.max(abs(t - column(rows, "timestamp"))) > 0.000002
    ):
        raise ValueError("timestamp/order mismatch")
    poses = odom[:, 1:].reshape(-1, 3, 4)
    truth = np.loadtxt(base / "inputs" / (seq + ".txt"))
    hall = seq == "hall_02"
    gt = reference(t, truth, 0.4 if hall else 0.1)
    cut = t[0] + 0.30 * np.ptp(t)
    fit = (t < cut) & np.isfinite(gt).all(axis=1)
    test = t >= cut
    lever = [-0.21374, 0.00146, 0.68356] if hall else None
    # The hall alignment segment has opposite planar turn direction in the
    # reference frame. Convert reference axes before fitting a proper yaw.
    if hall:
        raw, _ = align(poses, gt, fit, lever)
        raw_alignment_rmse = rmse(np.linalg.norm(raw[fit] - gt[fit], axis=1))
        gt[:, 1] *= -1
    xy, params = align(poses, gt, fit, lever)
    params["gt_y_sign"] = -1 if hall else 1
    if hall:
        params["original_axes_fit_rmse_m"] = raw_alignment_rmse
    params.update(n=int(fit.sum()), fit_rmse_m=rmse(np.linalg.norm(xy[fit] - gt[fit], axis=1)))
    score = np.column_stack([column(rows, k) for k in CHANNELS])
    valid = (column(rows, "laser_valid") == 1) & (column(rows, "visual_valid") == 1)
    past, match = nearest(t, t - 0.5)
    dt = np.where(match, t - t[past], np.nan)
    speed = np.linalg.norm(poses[:, :2, 3] - poses[past, :2, 3], axis=1) / dt
    yaw = np.unwrap(np.arctan2(poses[:, 1, 0], poses[:, 0, 0]))
    turn = abs(yaw - yaw[past]) / dt
    controls = np.column_stack((speed, turn, t - t[0]))
    report, errors = measure(t, xy, gt, score, valid, test, controls, bootstrap)
    zero, _ = align(poses, gt, fit, [0.0, 0.0, 0.0])
    sensitivity, _ = measure(t, zero, gt, score, valid, test, controls, False)
    report.update(
        sequence=seq,
        inputs=check_pairing(folder, rows),
        sha256={
            "gt": digest(base / "inputs" / (seq + ".txt")),
            "quality_params": digest(folder / "quality_params.yaml"),
            "odometry": digest(folder / "odometry.csv"),
        },
        quality=quality_summary(rows),
        alignment=params,
        total_s=float(np.ptp(t)),
        test_start_s=float(cut - t[0]),
        n_test_all=int(test.sum()),
        n_test_gt=int((test & np.isfinite(gt).all(axis=1)).sum()),
        zero_lever={
            "rmse_m": sensitivity["rmse_m"],
            "rho_2s": sensitivity["targets"]["displacement_2s"]["rho"]["q_fused"],
        },
    )
    out.mkdir(exist_ok=True, parents=True)
    with (out / (seq + ".csv")).open("w") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(
            [
                "time_s",
                "test",
                "sensors_valid",
                "est_x",
                "est_y",
                "gt_x",
                "gt_y",
                *CHANNELS,
                "speed_m_s",
                "turn_rad_s",
                *[k + "_m" for k in errors],
            ]
        )
        for i in range(len(t)):
            w.writerow(
                [
                    round(t[i] - t[0], 6),
                    int(test[i]),
                    int(valid[i]),
                    *xy[i],
                    *gt[i],
                    *score[i],
                    speed[i],
                    turn[i],
                    *[v[i] for v in errors.values()],
                ]
            )
    return report


def real_report(run):
    rows = read_csv(run / "quality_offline.csv")
    pairs = read_csv(run / "pairs.csv")
    audit = json.loads((run / "audit.json").read_text())
    for p in pairs:
        row = rows[int(p["cloud_index"])]
        assert abs(float(row["timestamp"]) - int(p["cloud_ns"]) / 1e9) < 2e-6
        assert abs(float(row["visual_age_sec"]) - int(p["delta_ns"]) / 1e9) < 2e-6
    return dict(
        offline=quality_summary(rows),
        sensors={k: v for k, v in audit.items() if k.startswith("/")},
        online=audit["evaluation"],
        online_states=audit["states"],
        raw_pairs=audit["raw_pairs"],
        checked_pairs=len(pairs),
    )
