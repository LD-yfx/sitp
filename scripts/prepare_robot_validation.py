#!/usr/bin/python3
"""Prepare an offline real-robot trial. Never connect to ROS or command a robot."""
import argparse
import csv
import hashlib
import itertools
import json
import math
from pathlib import Path
import random
import sys

import cv2
import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT/'ros2_ws/src'
sys.path.insert(0, str(SRC/'quality_aware_navigation'))
from quality_aware_navigation.forecast import predict
from quality_aware_navigation.grid import GridSpec
from quality_aware_navigation.topology import extract


def schedule():
    # Each treatment appears twice at each position per six blocks.
    rng = random.Random(20261217)
    orders = list(itertools.permutations(('geometric', 'online', 'auto_live')))
    for session in range(2):
        rng.shuffle(orders)
        for i, order in enumerate(orders):
            block = session*6+i+1
            for index, mode in enumerate(order, start=1):
                yield f'B{block:02d}_{index}_{mode}', block, index, mode


def prepare(map_path, start, goal, radius, laser_range, output):
    if not all(map(math.isfinite, [*start, *goal, radius, laser_range])) or min(radius, laser_range) <= 0:
        raise ValueError('invalid endpoints, radius or range')
    meta = yaml.safe_load(map_path.read_text())
    x, y, yaw = meta['origin']
    res = float(meta['resolution'])
    image = map_path.parent/meta['image']
    pixels = cv2.imread(str(image), cv2.IMREAD_UNCHANGED)
    if (pixels is None or pixels.ndim != 2 or pixels.dtype != np.uint8 or
            meta.get('mode', 'trinary') != 'trinary' or abs(yaw) > 1e-8 or
            meta['negate'] not in (0, 1) or
            not 0 <= meta['free_thresh'] < meta['occupied_thresh'] <= 1):
        raise ValueError('use an axis-aligned trinary map with an 8-bit grayscale image')
    values = pixels[::-1].astype(float)/255
    prob = values if meta['negate'] else 1-values
    cells = np.where(prob > meta['occupied_thresh'], 100,
                     np.where(prob < meta['free_thresh'], 0, -1))
    h, w = cells.shape
    occ = GridSpec(w, h, res, x, y)
    step = .2
    width, height = math.ceil(w*res/step), math.ceil(h*res/step)
    spec = GridSpec(width, height, step, x, y)
    prediction = predict(spec, occ, cells, max_range=laser_range, radius=radius)
    network = extract(prediction.safe, spec.world_cell(*start), spec.world_cell(*goal))
    if len(network.routes) < 2 or not network.forks or network.truncated:
        raise ValueError('no reliable fork comparison, check map, footprint and endpoints')
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    endpoints = output/'endpoints.json'
    endpoints.write_text(json.dumps(dict(endpoints=[start, goal]))+'\n')
    summary = dict(map_sha256=hashlib.sha256(map_path.read_bytes()).hexdigest(),
                   image_sha256=hashlib.sha256(image.read_bytes()).hexdigest(),
                   radius_m=radius, laser_range_m=laser_range, routes=network.world(spec),
                   forks=[spec.cell_center(*p) for p in network.forks])
    (output/'preview.json').write_text(json.dumps(summary, indent=2)+'\n')
    params = yaml.safe_load((SRC/'localization_quality/config/quality_params.yaml').read_text())
    p = params['/**']['ros__parameters']
    p['frames']['target'] = 'map'
    p['map'].update(width=width, height=height, resolution=step, origin_x=float(x),
                    origin_y=float(y), publish_statistics=True)
    p['fusion'].update(strategy='rule', mlp_enabled=False, model_path='')
    (output/'evaluator.yaml').write_text(yaml.safe_dump(params, sort_keys=False))
    config = yaml.safe_load((SRC/'quality_aware_navigation/config/quality_cost.yaml').read_text())
    params = config['quality_cost_node']['ros__parameters']
    for mode in ('online', 'auto_map', 'auto_live'):
        params.update(forward_mode=mode, robot_radius=float(radius), virtual_range=float(laser_range),
                      branches_path=str(endpoints) if mode != 'online' else '', publish_period=.25)
        (output/(mode+'.yaml')).write_text(yaml.safe_dump(config, sort_keys=False))
    with (output/'trials.csv').open('x', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['run_id','block','order','method','start_s','end_s','success',
                         'manual_stop','collision','recommendation','plan_route','actual_route',
                         'duration_s','distance_m','coverage','rmse_m','p95_m','notes'])
        for row in schedule():
            writer.writerow([*row, *['']*14])
    print(f'{len(network.routes)} routes, {len(network.forks)} forks. Files in {output}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--map', type=Path, required=True)
    parser.add_argument('--start', nargs=2, type=float, required=True)
    parser.add_argument('--goal', nargs=2, type=float, required=True)
    parser.add_argument('--radius', type=float, required=True)
    parser.add_argument('--laser-range', type=float, required=True)
    parser.add_argument('--output', type=Path, required=True)
    a = parser.parse_args()
    prepare(a.map, a.start, a.goal, a.radius, a.laser_range, a.output)
