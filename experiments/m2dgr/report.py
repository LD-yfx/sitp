"""Generate a portable study summary and plots. No original images or point clouds are copied."""

import argparse
import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from metrics import CHANNELS, analyze, column, read_csv, real_report

SEQUENCES = ["room_01", "room_dark_01", "hall_02"]
LABELS = ["明亮房间", "暗室", "大厅"]
COLORS = ["#116875", "#c45b2d", "#4e59a8"]
plt.rcParams.update(
    {
        "font.sans-serif": ["Noto Sans CJK JP", "DejaVu Sans"],
        "axes.unicode_minus": False,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "font.size": 11,
        "axes.labelcolor": "#233449",
        "text.color": "#192b41",
    }
)


def overview(result, out):
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.8), gridspec_kw={"width_ratios": [1, 1.1]})
    ax = axes[0]
    x = np.arange(3)
    for j, (ch, desc) in enumerate(zip(CHANNELS, ["激光", "视觉", "融合"])):
        y = [result[n]["targets"]["displacement_2s"]["rho"][ch] for n in SEQUENCES]
        ax.barh(x + (j - 1) * 0.23, y, height=0.20, label=desc, color=COLORS[j])
    ax.axvline(0, color="#39495f", lw=0.8)
    ax.set_yticks(x, LABELS)
    ax.invert_yaxis()
    ax.set_xlim(-0.5, 0.5)
    ax.set_xlabel("Spearman ρ   ·   负值符合高分低误差的预期")
    ax.legend(ncol=3, loc="lower center", bbox_to_anchor=(0.5, -0.36), frameon=False)
    ax.set_title("各通道评分与未来 2 秒位移误差", loc="left", pad=18)
    ax = axes[1]
    for i, n in enumerate(SEQUENCES):
        v = result[n]["targets"]["displacement_2s"]
        lo, hi = v["rho_fused_block_ci"]
        r = v["rho"]["q_fused"]
        ax.plot([lo, hi], [i, i], lw=3, color=COLORS[2])
        ax.scatter([r], [i], s=55, color=COLORS[2], zorder=3)
        ax.text(
            r,
            i - 0.19,
            f"{r:+.2f}  [{lo:+.2f}, {hi:+.2f}]",
            ha="center",
            fontsize=10,
            bbox=dict(facecolor="white", edgecolor="none", pad=1.0),
        )
    ax.set_xlim(-0.5, 0.5)
    ax.set_ylim(2.5, -0.6)
    ax.set_yticks(x, LABELS)
    ax.axvline(0, color="#39495f", lw=0.8, ls="--")
    ax.set_xlabel("Spearman ρ   ·   5 秒时间块，1,000 次重采样")
    ax.set_title("融合评分的相关系数及 95% 区间", loc="left", pad=18)
    for ax in axes:
        ax.grid(axis="x", alpha=0.16)
        ax.set_axisbelow(True)
    fig.subplots_adjust(wspace=0.28, bottom=0.27, top=0.85)
    fig.savefig(out / "forecast.png", dpi=155, bbox_inches="tight")
    plt.close(fig)


def trajectories(result, out):
    fig, axes = plt.subplots(2, 3, figsize=(14, 7.7), gridspec_kw={"height_ratios": [1.4, 1]})
    for i, name in enumerate(SEQUENCES):
        info = result[name]
        rows = read_csv(out / (name + ".csv"))
        mask = column(rows, "test") == 1
        ax = axes[0, i]
        for keys, label, color, ls in [
            (("gt_x", "gt_y"), "参考位置", "#243049", "-"),
            (("est_x", "est_y"), "KISS-ICP", "#ca612d", "--"),
        ]:
            x, y = [column(rows, k) for k in keys]
            ax.plot(x[~mask], y[~mask], color="#c9d4dd", lw=1.3)
            ax.plot(x[mask], y[mask], color=color, linestyle=ls, lw=1.6, label=label)
        ax.set_title(f"{LABELS[i]}   /   {name}", loc="left", pad=10)
        ax.axis("equal")
        ax.grid(alpha=0.16)
        ax.set_xlabel("x (m)")
        if i == 0:
            ax.set_ylabel("y (m)")
        if i == 1:
            ax.legend(frameon=False, ncol=2, bbox_to_anchor=(0.5, 1.30), loc="upper center")
        ax = axes[1, i]
        t = column(rows, "time_s")
        a = 100 * column(rows, "current_m")
        ax.axvspan(0, info["test_start_s"], color="#edf1f6")
        ax.plot(t, a, color=COLORS[0], lw=1.1)
        ax.set_xlim(0, t[-1])
        ax.set_ylim(bottom=0)
        ax.set_xlabel("时间 (s)")
        if i == 0:
            ax.set_ylabel("水平位置误差 (cm)")
        ax.set_title(f"测试段 RMSE   {info['rmse_m']*100:.1f} cm", loc="left", fontsize=11)
        ax.grid(alpha=0.16)
    fig.subplots_adjust(wspace=0.27, hspace=0.46, top=0.86, bottom=0.12)
    fig.text(
        0.5,
        0.018,
        "浅灰轨迹及底色为前 30% 对齐段。各图独立定标，参考位置缺测区间留空。",
        ha="center",
    )
    fig.savefig(out / "tracks.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def write_reports(base, run, out):
    out.mkdir(exist_ok=True, parents=True)
    result = {"real": real_report(run)}
    for name in SEQUENCES:
        result[name] = analyze(base, name, out)
        print(name, result[name]["targets"]["displacement_2s"], flush=True)
    (out / "summary.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    with (out / "correlation.csv").open("w") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["sequence", "target", "n", "rmse_m", "rho_laser", "rho_visual", "rho_fused"])
        for n in SEQUENCES:
            for key, v in result[n]["targets"].items():
                w.writerow([n, key, v["n"], v["rmse_m"], *[v["rho"][ch] for ch in CHANNELS]])
    overview(result, out)
    trajectories(result, out)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for name in ["base", "run", "out"]:
        p.add_argument(name, type=Path)
    v = p.parse_args()
    write_reports(v.base, v.run, v.out)
