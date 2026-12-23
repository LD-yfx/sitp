"""Fetch official calibration, verified Git LFS reference trajectories and ROS1 ranges."""

import hashlib
import re
import threading
import time
import requests

NAMES = ("room_01", "room_dark_01", "hall_02")
SIZES = dict(zip(NAMES, (14035740293, 20157750139, 14958410130)))
ROOT = "https://raw.githubusercontent.com/SJTU-ViSYS/M2DGR/main/"
MB = 1024 * 1024
LOCAL = threading.local()


def get(url):
    for i in range(6):
        try:
            r = requests.get(url, timeout=40)
            r.raise_for_status()
            return r.content
        except requests.RequestException:
            if i == 5:
                raise
            time.sleep(2**i)


def prepare(base):
    official = base / "official"
    inputs = base / "inputs"
    for p in (official, inputs):
        p.mkdir(exist_ok=True, parents=True)
    for path, remote in [
        ("README.md", "README.md"),
        ("calibration_results.txt", "calib/calibration_results.txt"),
    ] + [(n + ".txt", "GT/" + n + ".txt") for n in NAMES]:
        if not (official / path).exists():
            (official / path).write_bytes(get(ROOT + remote))
    for name in NAMES:
        dest = inputs / (name + ".txt")
        if not dest.exists():
            dest.write_bytes(
                get(
                    "https://media.githubusercontent.com/media/SJTU-ViSYS/M2DGR/main/GT/"
                    + dest.name
                )
            )
        if hashlib.sha256(dest.read_bytes()).hexdigest() not in (official / dest.name).read_text():
            raise ValueError("LFS checksum mismatch: " + name)
    links = dict(
        re.findall(
            r"^(room_01|room_dark_01|hall_02)\|.*?\[Rosbag\]\((.*?)\)",
            (official / "README.md").read_text(),
            re.M,
        )
    )
    return {n: links[n] + "?download=1" for n in NAMES}


def read(name, url, a, b):
    if not hasattr(LOCAL, "session"):
        LOCAL.session = requests.Session()
        LOCAL.urls = {}
    for attempt in range(7):
        try:
            with LOCAL.session.get(
                LOCAL.urls.get(name, url),
                headers={"Range": f"bytes={a}-{b-1}", "Accept-Encoding": "identity"},
                stream=True,
                timeout=(12, 40),
            ) as r:
                if (
                    r.status_code != 206
                    or r.headers.get("Content-Range") != f"bytes {a}-{b-1}/{SIZES[name]}"
                ):
                    raise IOError((r.status_code, r.headers.get("Content-Range")))
                LOCAL.urls[name] = r.url
                data = r.content
                if len(data) != b - a or (a == 0 and not data.startswith(b"#ROSBAG V2.0\n")):
                    raise IOError("short or corrupt range")
                return data
        except (requests.RequestException, IOError) as exc:
            LOCAL.urls.pop(name, None)
            print(
                "retry",
                name,
                a,
                attempt,
                type(exc).__name__,
                exc.args[0] if isinstance(exc.args[0], tuple) else "",
                flush=True,
            )
            time.sleep(min(12, 1 + 2 * attempt))
    raise IOError((name, a, b))
