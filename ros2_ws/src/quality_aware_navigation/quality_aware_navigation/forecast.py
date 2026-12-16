"""Predict spatial localization risk from occupancy, never from simulation truth."""
from dataclasses import dataclass
import hashlib
import math

import numpy as np

from .planning import inflate_obstacles
from .grid import GridSpec

MODES = ('online', 'constant', 'map', 'history', 'fused')
# Bits in the diagnostic source grid. A prediction is never an observation.
MAP, DIRECT, NEIGHBOUR, LIVE, CONSTANT = 1, 2, 4, 8, 16


def same_geometry(a, b):
    return (a.frame == b.frame and a.shape == b.shape and
            np.allclose([a.origin_x, a.origin_y, a.yaw, a.resolution],
                        [b.origin_x, b.origin_y, b.yaw, b.resolution], atol=1e-6, rtol=0))


def occupancy_digest(values):
    return hashlib.sha256(np.asarray(values, dtype=np.int8).tobytes()).hexdigest()


@dataclass
class Prediction:
    spec: GridSpec
    risk: np.ndarray
    # Cells where an independent survey may be projected.
    safe: np.ndarray
    fingerprint: str


def _weak_information(raster, x, y, resolution, max_range, beams):
    """Virtual 360 degree scan. Accumulate point-to-plane information.

    Axis crossings approximate normals on a 2D occupancy raster. Unknown, map
    exits and no-return rays add no information. Eliminate heading as a nuisance
    variable before measuring translation in the least constrained direction.
    """
    angles = (np.arange(beams) + .5) * (2 * np.pi / beams)
    dx, dy = np.cos(angles), np.sin(angles)
    height, width = raster.shape
    ix = np.broadcast_to(x[:, None], (len(x), beams)).copy()
    iy = np.broadcast_to(y[:, None], ix.shape).copy()
    active = np.ones(ix.shape, bool)
    nx = np.zeros(ix.shape)
    ny = np.zeros(ix.shape)
    distance = np.zeros(ix.shape)
    # Grid DDA: step exactly to the next x or y face, including thin walls.
    sx, sy = np.sign(dx).astype(int), np.sign(dy).astype(int)
    tx = 1 / np.maximum(np.abs(dx), 1e-12)
    ty = 1 / np.maximum(np.abs(dy), 1e-12)
    edge_x, edge_y = np.broadcast_to(tx*.5, ix.shape).copy(), np.broadcast_to(ty*.5, ix.shape).copy()
    for _ in range(min(width+height, math.ceil(2*max_range/resolution)+2)):
        step_x = edge_x < edge_y
        r = np.minimum(edge_x, edge_y)*resolution
        ix += step_x*sx
        iy += (~step_x)*sy
        active &= (r <= max_range) & (ix >= 0) & (iy >= 0) & (ix < width) & (iy < height)
        value = raster[iy.clip(0, height-1), ix.clip(0, width-1)]
        hit = active & (value >= 50)
        nx[hit & step_x] = 1.
        ny[hit & ~step_x] = 1.
        distance[hit] = r[hit]
        active &= value == 0
        if not active.any():
            break
        edge_x += step_x*tx
        edge_y += (~step_x)*ty
    # Inverse range weighting limits the leverage of distant surfaces.
    weight = 1 / (1 + (distance/4.)**2)
    rotation = distance*(ny*dx - nx*dy)
    jacobian = np.stack([nx, ny, rotation], axis=-1)
    info = (jacobian.transpose(0, 2, 1) @ (weight[..., None]*jacobian))/beams
    cross = info[:, :2, 2:]
    xy = info[:, :2, :2] - cross @ cross.transpose(0, 2, 1)/(info[:, 2:, 2:]+1e-9)
    return np.linalg.eigvalsh(xy)[:, 0].clip(0, .5)


def predict(spec, occupancy_spec, data, max_range=20., beams=72, radius=.32):
    """Project the occupancy map onto quality-cell centres in a common frame."""
    if spec.frame != occupancy_spec.frame:
        raise ValueError('quality and occupancy frames differ')
    if not (math.isfinite(max_range) and max_range > 0 and 8 <= beams <= 720):
        raise ValueError('invalid virtual scan')
    raster = np.asarray(data)
    if raster.size != occupancy_spec.width*occupancy_spec.height or raster.dtype.kind not in 'iu':
        raise ValueError('invalid occupancy array')
    if np.any((raster < -1) | (raster > 100)):
        raise ValueError('invalid occupancy values')
    raster = raster.reshape(occupancy_spec.shape)
    oy, ox = np.indices(spec.shape, dtype=float)
    u, v = (ox+.5)*spec.resolution, (oy+.5)*spec.resolution
    c, s = math.cos(spec.yaw), math.sin(spec.yaw)
    dx = spec.origin_x-occupancy_spec.origin_x+c*u-s*v
    dy = spec.origin_y-occupancy_spec.origin_y+s*u+c*v
    c, s = math.cos(occupancy_spec.yaw), math.sin(occupancy_spec.yaw)
    x = np.floor((c*dx+s*dy)/occupancy_spec.resolution+1e-7).astype(int)
    y = np.floor((-s*dx+c*dy)/occupancy_spec.resolution+1e-7).astype(int)
    valid = (x >= 0) & (y >= 0) & (x < occupancy_spec.width) & (y < occupancy_spec.height)
    x = x.clip(0, occupancy_spec.width-1)
    y = y.clip(0, occupancy_spec.height-1)
    valid &= raster[y, x] == 0
    blocked = inflate_obstacles(raster != 0, occupancy_spec.resolution, radius)
    safe = valid & ~blocked[y, x]
    risk = np.full(spec.shape, np.nan)
    indices = np.flatnonzero(valid)
    for start in range(0, len(indices), 1024):
        ii = indices[start:start+1024]
        weak = _weak_information(raster, x.flat[ii], y.flat[ii], occupancy_spec.resolution,
                                 max_range, beams)
        # Dimensionless monotone proxy, not a fitted error probability.
        risk.flat[ii] = np.exp(-weak/.16)
    return Prediction(spec, risk, safe, occupancy_digest(raster))


def branch_indices(spec, branches, samples=100):
    """Paired equal-arc-length samples on the two exclusive candidate segments."""
    if len(branches) != 2:
        raise ValueError('two branch polylines required')
    result = []
    for line in branches:
        points = np.asarray(line, dtype=float)
        if points.ndim != 2 or points.shape[1] != 2 or len(points) < 2 or not np.isfinite(points).all():
            raise ValueError('invalid branch polyline')
        lengths = np.linalg.norm(np.diff(points, axis=0), axis=1)
        if (lengths <= 0).any():
            raise ValueError('zero length branch segment')
        arc = np.r_[0., np.cumsum(lengths)]
        at = (np.arange(samples)+.5)*arc[-1]/samples
        cells = [spec.world_cell(x, y) for x, y in zip(*(np.interp(at, arc, axis) for axis in points.T))]
        if any(not (0 <= x < spec.width and 0 <= y < spec.height) for x, y in cells):
            raise ValueError('candidate outside quality grid')
        result.append([y*spec.width+x for x, y in cells])
    return np.array(result)


def comparison(values, probes):
    sampled = values.ravel()[probes]
    common = np.isfinite(sampled).all(axis=0)
    return dict(coverage=np.isfinite(sampled).mean(axis=1).tolist(), common=float(common.mean()),
                means=sampled[:, common].mean(axis=1).tolist() if common.any() else None)


def passage_masks(safe, probes):
    """Flood each passage only between the end planes of its probe.

    If the two probes share a connected passage, abstain from branch pricing.
    """
    y, x = np.indices(safe.shape)
    result = []
    for line in probes:
        a, b = line[0], line[-1]
        vx, vy = x.flat[b]-x.flat[a], y.flat[b]-y.flat[a]
        if not vx and not vy:
            return None
        along = (x-x.flat[a])*vx + (y-y.flat[a])*vy
        region = safe & (along >= 0) & (along <= vx*vx+vy*vy)
        mask = np.zeros_like(safe)
        pending = [(y.flat[a], x.flat[a])]
        while pending:
            j, i = pending.pop()
            if (0 <= i < safe.shape[1] and 0 <= j < safe.shape[0] and
                    region[j, i] and not mask[j, i]):
                mask[j, i] = True
                pending.extend(((j-1, i), (j+1, i), (j, i-1), (j, i+1)))
        if not mask.ravel()[line].all():
            return None
        result.append(mask)
    return None if (result[0] & result[1]).any() else result


def combine(model, grid, now, mode, prediction, survey=None, probes=None, sigma=None,
            passage_gain=10.):
    """Fuse only healthy complete live snapshots. Timeout handling stays downstream."""
    p = model.parameters
    if mode not in MODES[1:] or model.mode not in ('linear', 'full'):
        raise ValueError('forecast requires linear or full cost mapping')
    if not same_geometry(prediction.spec, grid.spec):
        raise ValueError('quality geometry changed')
    risk = np.full(grid.spec.shape, np.nan)
    source = np.zeros(grid.spec.shape, dtype=np.uint8)
    info = {'forward_mode': mode, 'decision': 'active'}
    if mode == 'constant':
        risk[:] = p.unknown_risk
        source[:] = CONSTANT
    if mode in ('map', 'fused'):
        valid = np.isfinite(prediction.risk)
        risk[valid] = prediction.risk[valid]
        source[valid] = MAP
        if mode == 'fused' and sigma is not None and math.isfinite(sigma) and sigma >= 0:
            # Increase weak-area penalties with fresh AMCL dispersion only.
            risk[valid] += min(sigma/.30, 1.)*risk[valid]*(1-risk[valid])
            info['amcl_sigma_xy'] = sigma
    if mode in ('history', 'fused') and survey is not None:
        historical, provenance = survey
        supported = np.isfinite(historical) & prediction.safe
        if probes is not None:
            stats = comparison(np.where(supported, historical, np.nan), probes)
            info['history_common'] = stats['common']
            if stats['common'] < .70:
                supported[:] = False
        mix = supported & np.isfinite(risk)
        risk[mix] = (risk[mix]+historical[mix])/2
        risk[supported & ~mix] = historical[supported & ~mix]
        source[supported] |= provenance[supported]
    if mode == 'fused':
        live = model.risks(grid, now)
        recent = grid.known & (now-grid.last_observed <= 1.) & np.isfinite(prediction.risk)
        use = recent & ((grid.count >= 3) | (live > np.nan_to_num(risk, nan=p.unknown_risk)))
        risk[use] = live[use]
        source[use] = LIVE
    if probes is not None and mode != 'constant':
        stats = comparison(np.where(prediction.safe, risk, np.nan), probes)
        info['candidate_common'] = stats['common']
        info['candidate_risk'] = stats['means']
        if stats['common'] < .70:
            info['decision'] = 'insufficient_common_support'
        elif abs(stats['means'][0]-stats['means'][1]) < .01:
            info['decision'] = 'indistinguishable'
        elif passage_gain:
            masks = passage_masks(prediction.safe, probes)
            if masks is None:
                info['decision'] = 'ambiguous_passage'
            else:
                # A bounded route preference, never an observation or a wall.
                delta = stats['means'][0]-stats['means'][1]
                penalty = min(.5, abs(delta)*passage_gain)
                mask = masks[int(delta < 0)]
                risk[mask] = np.minimum(1., np.nan_to_num(risk[mask], nan=p.unknown_risk)+penalty)
                info['passage_penalty'] = penalty
    risk = np.where(np.isfinite(risk), risk, p.unknown_risk)
    if info['decision'] != 'active':
        risk[:] = 0.  # Healthy abstention. Keep the layer's stale handling intact.
    costs = np.floor(risk*p.max_cost+.5).astype(np.uint8)
    return costs, source, info
