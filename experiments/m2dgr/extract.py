"""Read only the uncompressed chunks containing the selected RGB and LiDAR streams."""

import io
import struct
import time
import sys
from collections import Counter
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from rosbags.rosbag1.reader import Reader, Header, RecordType
from fetch import prepare, read, NAMES, SIZES, MB

RGB = "/camera/color/image_raw/compressed"
LIDAR = "/velodyne_points"


def index(base, name, url):
    def cached(kind, a, b):
        dest = base / (name + "." + kind)
        if not dest.exists():
            dest.write_bytes(read(name, url, a, b))
        return dest.read_bytes()

    start = io.BytesIO(cached("header", 0, 4096))
    assert start.readline() == b"#ROSBAG V2.0\n"
    h = Header.read(start, RecordType.BAGHEADER)
    pos = h.get_uint64("index_pos")
    size = SIZES[name]
    tail = cached("tail", size - 2 * MB, size)
    assert size - pos <= len(tail)
    reader = Reader(base / (name + ".tail"))
    reader.bio = io.BytesIO(tail[-(size - pos) :])
    conn = [reader.read_connection() for _ in range(h.get_uint32("conn_count"))]
    topics = {c.id: c.topic for c in conn if c.topic in (RGB, LIDAR)}
    assert set(topics.values()) == {RGB, LIDAR}
    chunks = [reader.read_chunk_info() for _ in range(h.get_uint32("chunk_count"))]
    jobs = []
    for j, ch in enumerate(chunks):
        want = {cid: n for cid, n in ch.connection_counts.items() if cid in topics}
        if want:
            end = chunks[j + 1].pos if j + 1 < len(chunks) else pos
            jobs.append(
                (name, j, ch.pos, end, want, topics, (ch.start_time - chunks[0].start_time) / 1e9)
            )
    return jobs


def parse(buf, want):
    stream = io.BytesIO(buf)
    head = Header.read(stream, RecordType.CHUNK)
    if head.get_string("compression") != "none":
        raise ValueError("Expected uncompressed M2DGR v2.0 chunk")
    size = struct.unpack("<I", stream.read(4))[0]
    end = stream.tell() + size
    found = Counter()
    messages = []
    while stream.tell() < end:
        start = stream.tell()
        if start + 4 > len(buf):
            return None
        header_size = struct.unpack_from("<I", buf, start)[0]
        if start + header_size + 8 > len(buf):
            return None
        h = Header.read(stream)
        n = struct.unpack("<I", stream.read(4))[0]
        if stream.tell() + n > len(buf):
            return None
        if h.get_uint8("op") == RecordType.MSGDATA and h.get_uint32("conn") in want:
            cid = h.get_uint32("conn")
            messages.append((cid, stream.read(n)))
            found[cid] += 1
            if found == want:
                return messages
        else:
            stream.seek(n, 1)
    raise ValueError("message counts disagree with index")


def dest(base, job):
    n, j, a, b, want, topics, _ = job
    return base / n / f"{j:05d}.bin"


def capture(base, links, job):
    name, j, a, b, want, topics, _ = job
    path = dest(base, job)
    if path.exists():
        return 0
    initial = min(b - a, 950000) if all(topics[x] == RGB for x in want) else b - a
    data = read(name, links[name], a, a + initial)
    msgs = parse(data, want)
    if msgs is None and initial < b - a:
        data += read(name, links[name], a + initial, b)
        msgs = parse(data, want)
    if not msgs:
        raise ValueError((name, j))
    tmp = path.with_suffix(".tmp")
    with tmp.open("wb") as f:
        for cid, raw in msgs:
            f.write(struct.pack("<BI", int(topics[cid] == LIDAR), len(raw)))
            f.write(raw)
    tmp.replace(path)
    return len(data)


def main(base, workers):
    links = prepare(base)
    jobs = []
    for n in NAMES:
        (base / n).mkdir(exist_ok=True)
        seq = index(base, n, links[n])
        counts = Counter()
        for _, _, _, _, want, topics, _ in seq:
            for cid, count in want.items():
                counts[topics[cid]] += count
        print(n, len(seq), counts, seq[-1][-1], flush=True)
        jobs.extend(seq)
    jobs = [j for j in jobs if not dest(base, j).exists()]
    jobs.sort(key=lambda x: (int(x[-1] // 10), NAMES.index(x[0]), x[1]))
    start = time.monotonic()
    total = 0
    failed = []
    with ThreadPoolExecutor(workers) as pool:
        futures = {pool.submit(capture, base, links, j): j for j in jobs}
        for num, f in enumerate(as_completed(futures), 1):
            try:
                total += f.result()
            except Exception as exc:
                failed.append(futures[f][:2])
                print("failed", failed[-1], type(exc).__name__, str(exc)[:80], flush=True)
            if num % 20 == 0 or num < 5 or num == len(jobs):
                print(
                    "downloaded",
                    num,
                    len(jobs),
                    round(total / MB),
                    round(time.monotonic() - start),
                    flush=True,
                )
    if failed:
        raise RuntimeError(failed)


if __name__ == "__main__":
    main(Path(sys.argv[1]), int(sys.argv[2]))
