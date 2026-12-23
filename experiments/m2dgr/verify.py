"""Independently check the exported tables, using only NumPy and SciPy."""

import argparse
import csv
import json
from pathlib import Path

import numpy as np
from scipy.stats import spearmanr

EXPECTED = {"room_01": (728, 1081), "room_dark_01": (1112, 1614), "hall_02": (1284, 1875)}


def verify(out):
    summary = json.loads((out / "summary.json").read_text())
    with (out / "correlation.csv").open() as f:
        rows = list(csv.DictReader(f))
    np.testing.assert_equal(len(rows), 7 * len(EXPECTED))
    for name, (n, k) in EXPECTED.items():
        info = summary[name]
        meta = info["inputs"]
        np.testing.assert_equal(meta["limit_s"], None)
        np.testing.assert_equal(meta["topics"]["/velodyne_points"]["count"], n)
        np.testing.assert_equal(meta["topics"]["/camera/color/image_raw/compressed"]["count"], k)
        a = np.genfromtxt(out / f"{name}.csv", delimiter=",", names=True)
        np.testing.assert_equal(len(a), n)
        np.testing.assert_equal(a["test"], a["time_s"] >= 0.3 * a["time_s"][-1])
        residual = np.stack([a["est_x"] - a["gt_x"], a["est_y"] - a["gt_y"]], axis=-1)
        err = {"current": np.linalg.norm(residual, axis=1)}
        for h in (1, 2, 3):
            dt = np.abs(a["time_s"][:, None] + h - a["time_s"][None, :])
            j = dt.argmin(axis=1)
            ok = dt.min(axis=1) <= 0.060001
            err[f"absolute_{h}s"] = np.where(ok, err["current"][j], np.nan)
            err[f"displacement_{h}s"] = np.where(
                ok, np.linalg.norm(residual[j] - residual, axis=1), np.nan
            )
        for target, v in err.items():
            np.testing.assert_allclose(a[target + "_m"], v, atol=1e-10)
            (row,) = [r for r in rows if r["sequence"] == name and r["target"] == target]
            ok = (
                (a["test"] == 1)
                & (a["sensors_valid"] == 1)
                & np.isfinite(v)
                & np.isfinite(err["current"])
            )
            np.testing.assert_equal(int(row["n"]), int(ok.sum()))
            np.testing.assert_allclose(float(row["rmse_m"]), np.sqrt(np.mean(v[ok] ** 2)))
            for ch in ("laser", "visual", "fused"):
                r = spearmanr(a["q_" + ch][ok], v[ok])[0]
                np.testing.assert_allclose(
                    [float(row["rho_" + ch]), info["targets"][target]["rho"]["q_" + ch]],
                    r,
                    atol=1e-10,
                )
        print(name, "OK", n, "scans,", k, "images, 7 targets")
    timing = json.loads((out / "timing.json").read_text())
    real = summary["real"]
    np.testing.assert_equal(real["checked_pairs"], real["offline"]["valid"])
    np.testing.assert_equal(timing["online_invalid"], real["online_states"]["visual_invalid"])
    np.testing.assert_equal(timing["n"] - timing["online_invalid"], real["online"]["valid_pairs"])
    print("real: paired counts OK")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    verify(p.parse_args().out)
