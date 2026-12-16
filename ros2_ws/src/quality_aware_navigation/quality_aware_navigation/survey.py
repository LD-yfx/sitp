"""Versioned directional survey. A run contributes at most one vote per cell."""
from datetime import datetime, timezone
import json
import math
from pathlib import Path

import numpy as np

from .forecast import DIRECT, NEIGHBOUR, same_geometry
from .grid import GridSpec


def survey_cells(spec, rows, start, end):
    samples = {}
    for row in rows:
        if not (start <= float(row['timestamp']) <= end and row['coordinate_frame'] == spec.frame
                and row['laser_status'] == 'ok' and row['visual_status'] == 'ok'):
            continue
        x, y, q = (float(row[k]) for k in ('x', 'y', 'q_fused'))
        if not (math.isfinite(x) and math.isfinite(y) and 0 <= q <= 1):
            continue
        i, j = spec.world_cell(x, y)
        if 0 <= i < spec.width and 0 <= j < spec.height:
            samples.setdefault(j*spec.width+i, []).append(q)
    return [[idx, float(np.median(values))] for idx, values in sorted(samples.items())]


def load_survey(path, model_id, run_id):
    survey = json.loads(Path(path).read_text())
    if (survey['schema'] != 'directional_survey_v1' or not model_id or not run_id or
            survey['model_id'] != model_id):
        raise ValueError('survey schema or scoring model mismatch')
    if datetime.fromisoformat(survey['expires']) <= datetime.now(timezone.utc):
        raise ValueError('expired survey')
    ids = [r['run_id'] for r in survey['runs']]
    hashes = [r['csv_sha256'] for r in survey['runs']]
    if run_id in ids or len(set(ids)) != len(ids) or len(set(hashes)) != len(ids) or len(ids) < 2:
        raise ValueError('survey needs distinct runs independent of the evaluation')
    return survey


def project(cells, safe):
    """One 4-neighbour step from direct cells only. Never wrap or propagate twice."""
    h, w = safe.shape
    directly = np.full(safe.shape, np.nan)
    for index, q in cells:
        if not isinstance(index, int) or not 0 <= index < h*w or not 0 <= q <= 1:
            raise ValueError('invalid survey index or quality')
        if safe.flat[index]:
            directly.flat[index] = q
    projection = directly.copy()
    for j, i in zip(*np.where(np.isfinite(directly))):
        for y, x in ((j-1, i), (j+1, i), (j, i-1), (j, i+1)):
            if 0 <= x < w and 0 <= y < h and safe[y, x] and np.isnan(directly[y, x]):
                projection[y, x] = np.fmin(projection[y, x], directly[j, i])
    return projection, np.isfinite(directly)


def aggregate(survey, prediction, occupancy_spec, direction, model):
    if (survey['occupancy_digest'] != prediction.fingerprint or
            not same_geometry(GridSpec(**survey['occupancy']), occupancy_spec) or
            not same_geometry(GridSpec(**survey['quality']), prediction.spec)):
        raise ValueError('survey map or grid mismatch')
    p = model.parameters
    layers = [project(run[direction], prediction.safe) for run in survey['runs']]
    values = np.stack([q for q, direct in layers])
    count = np.isfinite(values).sum(axis=0)
    direct_count = np.sum([direct for q, direct in layers], axis=0)
    mean = np.nansum(values, axis=0)/np.maximum(count, 1)
    variance = np.nansum((values-mean)**2, axis=0)/np.maximum(count-1, 1)
    risk = 1-mean
    if model.mode == 'full':
        risk = (1-np.clip(mean-p.beta*np.sqrt(variance), 0, 1))**p.gamma
        risk += np.exp(-count/p.sample_scale)*np.maximum(0, p.unknown_risk-risk)
    risk[count < 2] = np.nan
    source = np.where(direct_count >= 2, DIRECT, NEIGHBOUR).astype(np.uint8)
    source[count < 2] = 0
    return risk, source


def merge_survey(base, addition):
    """Copy-on-write, conservative expiry, no re-counting repeated traversals."""
    for key in ('schema', 'model_id', 'map_id', 'occupancy', 'quality', 'occupancy_digest'):
        if base[key] != addition[key]:
            raise ValueError('incompatible survey '+key)
    runs = base['runs']+addition['runs']
    for field in ('run_id', 'csv_sha256'):
        if len({r[field] for r in runs}) != len(runs):
            raise ValueError('duplicate survey '+field)
    expiry = min(map(datetime.fromisoformat, (base['expires'], addition['expires'])))
    if expiry <= datetime.now(timezone.utc):
        raise ValueError('expired survey')
    return dict(base, runs=runs, expires=expiry.isoformat())


def votes(survey, prediction, occupancy_spec, direction):
    """Per-run quality within 0.6 m walking distance, stopping at unsafe cells."""
    if (survey['occupancy_digest'] != prediction.fingerprint or
            not same_geometry(GridSpec(**survey['occupancy']), occupancy_spec) or
            not same_geometry(GridSpec(**survey['quality']), prediction.spec)):
        raise ValueError('survey map or grid mismatch')
    safe = prediction.safe
    layers, direct = [], []
    for run in survey['runs']:
        q, hit = project(run[direction], safe)
        q[~hit] = np.nan
        for _ in range(int(.600001/prediction.spec.resolution)):
            pad = np.pad(q, 1, constant_values=np.nan)
            near = np.fmin.reduce([pad[2:, 1:-1], pad[:-2, 1:-1], pad[1:-1, 2:], pad[1:-1, :-2]])
            new = safe & np.isnan(q)
            q[new] = near[new]
        layers.append(q)
        direct.append(hit)
    return np.stack(layers), np.sum(direct, axis=0)


def segments(path, resolution, layers, direct):
    """Pool votes in directed 0.5 m bins. Leave each independent run out once."""
    yx = np.asarray(path)[:, ::-1]
    v = layers[:, yx[:, 0], yx[:, 1]]
    arc = np.r_[0., np.cumsum(np.linalg.norm(np.diff(yx, axis=0), axis=1))]*resolution
    bins = np.floor(arc/.5).astype(int)
    n = bins[-1]+1
    total = np.zeros((len(v), n))
    hits = np.zeros_like(total)
    for row, counts, values in zip(total, hits, v):
        ok = np.isfinite(values)
        np.add.at(row, bins[ok], values[ok])
        np.add.at(counts, bins[ok], 1.)
    present = hits > 0
    count = present.sum(0)
    q = total/np.maximum(hits, 1)
    mean = q.sum(0)/np.maximum(count, 1)
    var = ((q-mean)**2*present).sum(0)/np.maximum(count-1, 1)
    loo = (q.sum(0)-q)/np.maximum(count-present, 1)
    shift = np.max(abs(loo-mean), axis=0)
    stable = (count >= 3) & (shift <= .08)
    weight = np.where(stable, np.minimum(count/4., 1.)/(1+40*var), 0.)
    source = np.where(direct[yx[:, 0], yx[:, 1]] >= 2, DIRECT, NEIGHBOUR)
    weight = weight[bins]*np.where(source == DIRECT, 1., .6)
    weight[~np.isfinite(v).any(0)] = 0.
    return dict(risk=1-mean[bins], reliability=weight, source=source, count=count[bins],
                variance=var[bins], loo_shift=shift[bins], bins=bins)
